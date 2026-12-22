"""Backend FastAPI dla lokalnego asystenta BudoPro (RAG + SQLite + Ollama)."""

import sqlite3
from pathlib import Path
from typing import Any

import ollama
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from rag_engine import (
    CHROMA_DIR,
    DB_PATH,
    EMBED_MODEL,
    LLM_MODEL,
    analyze_and_draft,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
PDF_DIR = BASE_DIR / "data" / "pdfs"

SAMPLE_MESSAGES: list[dict[str, str]] = [
    {
        "label": "Klej na taras + wycena",
        "text": (
            "Dzień dobry, czy klej BP-KLJ-02 nadaje się na taras pod ogrzewanie "
            "podłogowe? Jeśli nie, jaki inny polecacie i ile wyjdzie netto za "
            "10 worków?"
        ),
    },
    {
        "label": "Status zlecenia i reklamacja",
        "text": (
            "Witam, co się dzieje z moim zamówieniem ZM-2026-103 i reklamacją "
            "uszkodzonej palety?"
        ),
    },
    {
        "label": "Zwrot farby z mieszalnika",
        "text": (
            "Czy mogę zwrócić 2 nieotwarte puszki farby BP-FRB-02 z mieszalnika, "
            "bo odcień nie pasuje do salonu?"
        ),
    },
    {
        "label": "Brak na magazynie (BP-KLJ-03)",
        "text": (
            "Dzień dobry, potrzebuję 15 worków kleju BP-KLJ-03 pod duży gres. "
            "Czy macie go od ręki i jaki byłby koszt netto?"
        ),
    },
    {
        "label": "Dostawy, HDS i palety",
        "text": (
            "Witam, na jakich zasadach odbywa się zwrot palet i kiedy można "
            "oddać pełnowartościowy towar bez wady?"
        ),
    },
]

app = FastAPI(
    title="BudoPro — Lokalny Asystent Ofertowo-Serwisowy",
    description=(
        "Lokalny system RAG + SQLite + Ollama (100% on-premise) "
        "do klasyfikacji zgłoszeń i przygotowywania szkiców odpowiedzi."
    ),
    version="1.0.0",
)


class AnalyzeRequest(BaseModel):
    """Dane wejściowe dla endpointu analizy zgłoszenia klienta."""

    message: str = Field(..., min_length=3, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=8)


def _open_readonly_db() -> sqlite3.Connection:
    """Otwiera bazę inventory.db w trybie tylko do odczytu."""
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Brak bazy '{DB_PATH}'. Uruchom najpierw seed_db.py."
        )
    uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _get_ollama_models() -> tuple[bool, list[str], str]:
    """Sprawdza połączenie z lokalną Ollamą i listę dostępnych modeli."""
    try:
        response = ollama.list()
    except (ollama.ResponseError, ConnectionError, OSError) as exc:
        return False, [], str(exc)

    raw_models = (
        response.get("models", [])
        if isinstance(response, dict)
        else getattr(response, "models", [])
    )
    names: list[str] = []
    for item in raw_models:
        if isinstance(item, dict):
            name = item.get("model") or item.get("name") or ""
        else:
            name = getattr(item, "model", "") or getattr(item, "name", "")
        if name:
            names.append(str(name))
    return True, names, ""


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    """Udostępnia główny interfejs WWW asystenta."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(
            status_code=500,
            detail="Brak pliku static/index.html.",
        )
    return FileResponse(index_path)


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    """Zwraca status bazy SQLite, ChromaDB, plików PDF oraz modeli Ollamy."""
    ollama_ok, models, ollama_err = _get_ollama_models()
    pdf_count = len(list(PDF_DIR.glob("*.pdf"))) if PDF_DIR.exists() else 0
    llm_ready = LLM_MODEL in models
    embed_ready = EMBED_MODEL in models
    all_ok = (
        DB_PATH.exists()
        and CHROMA_DIR.exists()
        and pdf_count > 0
        and ollama_ok
        and llm_ready
        and embed_ready
    )
    return {
        "ok": all_ok,
        "sqlite_ready": DB_PATH.exists(),
        "chroma_ready": CHROMA_DIR.exists(),
        "pdf_count": pdf_count,
        "ollama_online": ollama_ok,
        "llm_model": LLM_MODEL,
        "llm_ready": llm_ready,
        "embed_model": EMBED_MODEL,
        "embed_ready": embed_ready,
        "ollama_error": ollama_err,
    }


@app.get("/api/samples")
def get_sample_messages() -> dict[str, list[dict[str, str]]]:
    """Zwraca gotowe przykłady maili klientów do szybkiego testowania."""
    return {"samples": SAMPLE_MESSAGES}


@app.get("/api/inventory")
def get_inventory_snapshot() -> dict[str, list[dict[str, Any]]]:
    """Zwraca podgląd wszystkich tabel SQLite (produkty, zlecenia, reklamacje)."""
    try:
        conn = _open_readonly_db()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        products = [
            dict(row)
            for row in conn.execute(
                "SELECT kod_produktu, nazwa, kategoria, jednostka, cena_netto, "
                "stan_magazynowy, partia_odcien, czas_wysylki_dni "
                "FROM products ORDER BY kod_produktu"
            ).fetchall()
        ]
        orders = [
            dict(row)
            for row in conn.execute(
                "SELECT nr_zlecenia, klient, kod_produktu, ilosc, "
                "status_realizacji, data_dostawy, transport_hds "
                "FROM orders ORDER BY nr_zlecenia"
            ).fetchall()
        ]
        complaints = [
            dict(row)
            for row in conn.execute(
                "SELECT nr_zgloszenia, nr_zlecenia, status, decyzja, "
                "data_aktualizacji FROM complaints ORDER BY nr_zgloszenia"
            ).fetchall()
        ]
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Błąd odczytu bazy SQLite: {exc}",
        ) from exc
    finally:
        conn.close()

    return {
        "products": products,
        "orders": orders,
        "complaints": complaints,
    }


@app.post("/api/analyze")
def analyze_endpoint(payload: AnalyzeRequest) -> dict[str, Any]:
    """Uruchamia klasyfikację JSON, RAG (ChromaDB), SQLite i szkic odpowiedzi."""
    try:
        result = analyze_and_draft(payload.message, top_k=payload.top_k)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    result["human_review_required"] = True
    return result


@app.get("/pdfs/{filename}", include_in_schema=False)
def serve_pdf(filename: str) -> FileResponse:
    """Bezpiecznie udostępnia firmowe pliki PDF (do podglądu na danej stronie)."""
    if "/" in filename or "\\" in filename:
        raise HTTPException(
            status_code=400, detail="Nieprawidłowa nazwa pliku.")
    allowed_files = (
        {path.name: path for path in PDF_DIR.glob("*.pdf")}
        if PDF_DIR.exists()
        else {}
    )
    pdf_path = allowed_files.get(filename)
    if not pdf_path:
        raise HTTPException(
            status_code=404, detail="Nie znaleziono pliku PDF.")
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )
