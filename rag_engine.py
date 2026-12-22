"""Rdzeń AI asystenta BudoPro: klasyfikacja JSON, RAG (ChromaDB) i odczyt SQLite."""

import json
import re
import sqlite3
import time
from datetime import date
from pathlib import Path
from typing import Any, Literal, Optional

import chromadb
import ollama
from pydantic import BaseModel, Field, ValidationError

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "inventory.db"
CHROMA_DIR = BASE_DIR / "data" / "chroma_db"
PDF_DIR = BASE_DIR / "data" / "pdfs"
COLLECTION_NAME = "budopro_docs"
EMBED_MODEL = "bge-m3:latest"
LLM_MODEL = "llama3.1:latest"

SKU_PATTERN = re.compile(r"\bBP-[A-Z]{2,4}-\d{2}\b", re.IGNORECASE)
ORDER_PATTERN = re.compile(r"\bZM-\d{4}-\d{3}\b", re.IGNORECASE)
COMPLAINT_PATTERN = re.compile(r"\bREK-\d{4}-\d{3}\b", re.IGNORECASE)
QTY_PATTERN = re.compile(
    r"\b(\d+)\s+(?:[a-ząćęłńóśźż]+\s+)?"
    r"(?:work(?:i|ów|a)?|szt(?:\.|uk[ia]?)?|pusz(?:ek|ki|ka|kę)|"
    r"pacz(?:ek|ki|ka|kę)|palet(?:y|a|ę)?|wiad(?:er|ra|ro)|"
    r"opakowa(?:ń|nie|nia))\b",
    re.IGNORECASE,
)

DEFECT_PATTERN = re.compile(
    r"reklamacj|uszkodz|pęk|mokr|rozerw|wad\w*|niezgodn|brakuj|zalan|zepsut|rozbit",
    re.IGNORECASE,
)
RETURN_PATTERN = re.compile(
    r"zwróc|zwrot|oddać|oddani|odesła",
    re.IGNORECASE,
)
URGENT_PATTERN = re.compile(
    r"piln|natychmiast|dzisiaj|dziś|jutro|wstrzym|awari",
    re.IGNORECASE,
)

FORMAL_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(lub|i|oraz)\s+potrzebujesz\b", re.IGNORECASE), r"\1 potrzebują"),
    (re.compile(r"\bpotrzebujesz\b", re.IGNORECASE), "potrzebują Państwo"),
    (re.compile(r"\bmasz\b", re.IGNORECASE), "mają Państwo"),
    (re.compile(r"\bmożesz\b", re.IGNORECASE), "mogą Państwo"),
    (re.compile(r"\bmusisz\b", re.IGNORECASE), "muszą Państwo"),
    (re.compile(r"\b(od|dla|u|do)\s+ciebie\b", re.IGNORECASE), r"\1 Państwa"),
    (re.compile(r"\bciebie\b", re.IGNORECASE), "Państwa"),
    (re.compile(r"\btobie\b", re.IGNORECASE), "Państwu"),
    (re.compile(r"\b(twój|twoja|twoje)\b", re.IGNORECASE), "Państwa"),
    (re.compile(r"\bty\b", re.IGNORECASE), "Państwo"),
]

VALID_CATEGORIES = {
    "wycena",
    "reklamacja",
    "pytanie_techniczne",
    "status_zlecenia",
    "dostawa_zwroty",
    "inne",
}
VALID_PRIORITIES = {"niski", "normalny", "wysoki"}

CLASSIFY_SYSTEM_PROMPT = (
    "Jesteś klasyfikatorem zgłoszeń mailowych dla Składu Budowlanego BudoPro. "
    "Zwróć wyłącznie poprawny obiekt JSON (bez żadnego tekstu przed ani po) "
    "o dokładnie takich kluczach:\n"
    "{\n"
    '  "kategoria": "wycena" | "reklamacja" | "pytanie_techniczne" | '
    '"status_zlecenia" | "dostawa_zwroty" | "inne",\n'
    '  "priorytet": "niski" | "normalny" | "wysoki",\n'
    '  "ilosc": liczba całkowita lub null,\n'
    '  "temat_skrot": "krótkie podsumowanie sprawy po polsku (maks. 12 słów)"\n'
    "}\n"
    "Zasady wyboru kategorii:\n"
    "- 'reklamacja': WYŁĄCZNIE wada fabryczna, uszkodzenie w transporcie, "
    "pęknięcie, brak towaru lub pytanie o złożoną reklamację.\n"
    "- 'dostawa_zwroty': zwrot towaru BEZ wady (np. nie pasuje kolor, "
    "zostało po remoncie, nieotwarte opakowanie), zwrot palet, koszt dostawy, HDS.\n"
    "- 'status_zlecenia': pytanie kiedy dotrze paczka lub jaki jest status "
    "zamówienia (bez zgłaszania wady ani reklamacji).\n"
    "- 'pytanie_techniczne': zastosowanie, montaż, właściwości, dobór zamiennika.\n"
    "- 'wycena': prośba o ofertę cenową lub wyliczenie kosztu.\n"
    "- 'inne': pytania ogólne niezwiązane z ofertą ani zamówieniem "
    "(np. marketing, godziny pracy działu administracji).\n"
    "Zasady priorytetu:\n"
    "- 'wysoki': reklamacje, szkody transportowe, braki towaru, pilne terminy.\n"
    "- 'normalny': wyceny, pytania techniczne, status zlecenia, zwroty bez wady.\n"
    "- 'niski': sprawy ogólne z kategorii 'inne'."
)

DRAFT_SYSTEM_PROMPT = (
    "Jesteś asystentem działu obsługi klienta Składu Budowlanego BudoPro. "
    "Przygotowujesz ROBOCZY szkic odpowiedzi e-mail po polsku do zatwierdzenia "
    "przez pracownika (nigdy nie pisz, że mail został już wysłany).\n"
    "Ścisłe zasady:\n"
    "1. Korzystaj WYŁĄCZNIE z faktów z sekcji 'DANE Z BAZY SQLITE' oraz "
    "'FRAGMENTY DOKUMENTÓW PDF'. Nie zmyślaj cen, stanów, dat ani zasad.\n"
    "2. Zwracaj się wyłącznie w formie grzecznościowej ('Państwo' lub "
    "'Panie/Pani'). NIGDY nie pisz w 3. osobie i NIGDY nie używaj 'ty', 'masz', "
    "'twój', 'możesz', 'musisz'.\n"
    "3. Przy KAŻDEJ informacji z PDF użyj dokładnie etykiety 'ŹRÓDŁO' z TEGO "
    "konkretnego fragmentu (powtórzonej na początku i końcu bloku). Nie przypisuj "
    "treści jednego fragmentu do nazwy innego pliku PDF.\n"
    "4. Gdy podajesz cenę lub rekomendujesz produkt z SQLite, podaj także jego "
    "stan magazynowy. Przy stanie 0 poinformuj o braku i czasie sprowadzenia.\n"
    "5. Przy wyliczeniu kosztu podaj cenę jednostkową netto oraz łączną kwotę "
    "netto (bez VAT i transportu), bez wzorów w nawiasach kwadratowych.\n"
    "6. Sprawdzaj daty względem DZISIEJSZEJ DATY — nie twierdź, że termin "
    "minął, jeśli data dostawy jest w przyszłości lub w tym samym dniu.\n"
    "7. Jeśli w SQLite reklamacja ma już status zaakceptowany / decyzję o "
    "wymianie, przekaż tę decyzję i NIE proś ponownie o zdjęcia ani protokół "
    "szkody ani nie dopisuj niepowiązanych zasad zwrotu do 30 dni.\n"
    "8. Jeśli regulamin wyklucza zwrot, napisz to jednoznacznie i nie proponuj "
    "składania reklamacji ani kontaktu w sprawie zwrotu.\n"
    "9. Jeśli brakuje informacji w danych, wpisz '[do uzupełnienia]'.\n"
    "10. Zacznij od 'Dzień dobry,' i zakończ dokładnie:\n"
    "Pozdrawiamy,\nZespół Składu Budowlanego BudoPro"
)


class MessageAnalysis(BaseModel):
    """Ustrukturyzowany wynik analizy wiadomości klienta."""

    kategoria: Literal[
        "wycena",
        "reklamacja",
        "pytanie_techniczne",
        "status_zlecenia",
        "dostawa_zwroty",
        "inne",
    ] = "inne"
    priorytet: Literal["niski", "normalny", "wysoki"] = "normalny"
    kody_produktow: list[str] = Field(default_factory=list)
    nr_zlecenia: Optional[str] = None
    nr_zgloszenia: Optional[str] = None
    ilosc: Optional[int] = None
    temat_skrot: str = ""


def _get_message_content(response: Any) -> str:
    """Wyciąga tekst odpowiedzi niezależnie od wersji obiektu ollama."""
    if isinstance(response, dict):
        return str(response["message"]["content"])
    return str(response.message.content)


def _get_embedding_vector(response: Any) -> list[float]:
    """Wyciąga wektor embeddingu niezależnie od wersji obiektu ollama."""
    vectors = (
        response["embeddings"]
        if isinstance(response, dict)
        else response.embeddings
    )
    return list(vectors[0])


def _unique_upper(items: list[str]) -> list[str]:
    """Zwraca unikalne kody wielkimi literami z zachowaniem kolejności."""
    cleaned = [item.strip().upper() for item in items if item and item.strip()]
    return list(dict.fromkeys(cleaned))


def _has_defect_intent(text: str) -> bool:
    """Wykrywa opis wady lub uszkodzenia (pomijając frazy 'bez wad/wady')."""
    normalized = re.sub(r"\bbez\s+wad(?:y)?\b", "", text, flags=re.IGNORECASE)
    return bool(DEFECT_PATTERN.search(normalized))


def _refine_classification(
    message: str,
    kategoria: str,
    priorytet: str,
) -> tuple[str, str]:
    """Hybrydowy bezpiecznik regułowy dla częstej pomyłki zwrot vs reklamacja."""
    if (
        kategoria == "reklamacja"
        and RETURN_PATTERN.search(message)
        and not _has_defect_intent(message)
    ):
        kategoria = "dostawa_zwroty"
        if priorytet == "wysoki" and not URGENT_PATTERN.search(message):
            priorytet = "normalny"
    return kategoria, priorytet


def _enforce_formal_tone(text: str) -> str:
    """Podmienia typowe nieformalne zwroty 2. os. lp. na formę 'Państwo'."""
    cleaned = text
    for pattern, replacement in FORMAL_REPLACEMENTS:

        def _replace(match: re.Match[str], repl: str = replacement) -> str:
            result = match.expand(repl)
            if match.group(0)[0].isupper() and result[0].islower():
                return result[0].upper() + result[1:]
            return result

        cleaned = pattern.sub(_replace, cleaned)
    return cleaned


def extract_ids_with_regex(text: str) -> dict[str, Any]:
    """Deterministycznie wykrywa kody SKU, numery zleceń, reklamacji i ilość."""
    orders = _unique_upper(ORDER_PATTERN.findall(text))
    complaints = _unique_upper(COMPLAINT_PATTERN.findall(text))
    skus = _unique_upper(SKU_PATTERN.findall(text))
    qty_match = QTY_PATTERN.search(text)
    qty = int(qty_match.group(1)) if qty_match else None
    if qty is not None and qty <= 0:
        qty = None
    return {
        "kody_produktow": skus,
        "nr_zlecenia": orders[0] if orders else None,
        "nr_zgloszenia": complaints[0] if complaints else None,
        "ilosc": qty,
    }


def _extract_json_dict(raw_text: str) -> dict[str, Any]:
    """Bezpiecznie parsuje obiekt JSON z odpowiedzi modelu LLM."""
    stripped = raw_text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        parsed = json.loads(stripped)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}


def classify_message(message: str) -> MessageAnalysis:
    """Klasyfikuje treść przez llama3.1; kody bazowe weryfikuje regex."""
    try:
        response = ollama.chat(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": CLASSIFY_SYSTEM_PROMPT},
                {"role": "user", "content": message},
            ],
            format="json",
            options={"temperature": 0.0},
        )
        raw_json = _extract_json_dict(_get_message_content(response))
    except (ollama.ResponseError, ConnectionError, OSError) as exc:
        raise RuntimeError(
            f"Błąd połączenia z modelem '{LLM_MODEL}' w Ollamie: {exc}"
        ) from exc

    kategoria = str(raw_json.get("kategoria", "inne")).strip().lower()
    if kategoria not in VALID_CATEGORIES:
        kategoria = "inne"

    priorytet = str(raw_json.get("priorytet", "normalny")).strip().lower()
    if priorytet not in VALID_PRIORITIES:
        priorytet = "normalny"

    kategoria, priorytet = _refine_classification(
        message, kategoria, priorytet)

    regex_ids = extract_ids_with_regex(message)

    raw_qty = raw_json.get("ilosc")
    qty: Optional[int] = regex_ids["ilosc"]
    if qty is None:
        if isinstance(raw_qty, int) and raw_qty > 0:
            qty = raw_qty
        elif isinstance(raw_qty, str) and raw_qty.strip().isdigit():
            parsed_qty = int(raw_qty.strip())
            qty = parsed_qty if parsed_qty > 0 else None

    temat = str(raw_json.get("temat_skrot") or "").strip()[:120]

    payload = {
        "kategoria": kategoria,
        "priorytet": priorytet,
        "kody_produktow": regex_ids["kody_produktow"],
        "nr_zlecenia": regex_ids["nr_zlecenia"],
        "nr_zgloszenia": regex_ids["nr_zgloszenia"],
        "ilosc": qty,
        "temat_skrot": temat,
    }
    try:
        return MessageAnalysis.model_validate(payload)
    except ValidationError:
        return MessageAnalysis(
            kody_produktow=regex_ids["kody_produktow"],
            nr_zlecenia=regex_ids["nr_zlecenia"],
            nr_zgloszenia=regex_ids["nr_zgloszenia"],
            ilosc=regex_ids["ilosc"],
        )


def retrieve_docs(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """Wyszukuje najlepiej dopasowane fragmenty PDF-ów z lokalnej ChromaDB."""
    if not CHROMA_DIR.exists():
        raise RuntimeError(
            f"Brak bazy wektorowej w '{CHROMA_DIR}'. Uruchom najpierw ingest.py."
        )

    try:
        emb_resp = ollama.embed(model=EMBED_MODEL, input=[query])
        query_vec = _get_embedding_vector(emb_resp)
    except (ollama.ResponseError, ConnectionError, OSError) as exc:
        raise RuntimeError(
            f"Błąd generowania embeddingu modelem '{EMBED_MODEL}': {exc}"
        ) from exc

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_collection(name=COLLECTION_NAME)
    results = collection.query(
        query_embeddings=[query_vec],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )

    docs = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    sources: list[dict[str, Any]] = []
    for doc, meta, dist in zip(docs, metadatas, distances):
        sources.append(
            {
                "source": str(meta["source"]),
                "page": int(meta["page"]),
                "chunk_index": int(meta.get("chunk_index", 0)),
                "score": round(1.0 - float(dist), 3),
                "text": str(doc),
            }
        )
    return sources


def _open_readonly_db() -> sqlite3.Connection:
    """Otwiera bazę SQLite w bezpiecznym trybie tylko do odczytu."""
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Brak bazy magazynowej '{DB_PATH}'. Uruchom najpierw seed_db.py."
        )
    uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _fetch_products(
    conn: sqlite3.Connection,
    skus: list[str],
) -> list[dict[str, Any]]:
    """Pobiera aktualne dane magazynowe dla wskazanej listy kodów SKU."""
    if not skus:
        return []
    placeholders = ",".join("?" for _ in skus)
    sql = (
        "SELECT kod_produktu, nazwa, kategoria, jednostka, cena_netto, "
        "stan_magazynowy, partia_odcien, czas_wysylki_dni "
        f"FROM products WHERE kod_produktu IN ({placeholders})"
    )
    rows = conn.execute(sql, skus).fetchall()
    by_sku = {row["kod_produktu"]: dict(row) for row in rows}
    return [by_sku[sku] for sku in skus if sku in by_sku]


def _fetch_orders(
    conn: sqlite3.Connection,
    order_ids: list[str],
) -> list[dict[str, Any]]:
    """Pobiera zlecenia wraz z nazwą i jednostką produktu."""
    if not order_ids:
        return []
    placeholders = ",".join("?" for _ in order_ids)
    sql = (
        "SELECT o.nr_zlecenia, o.klient, o.kod_produktu, o.ilosc, "
        "o.status_realizacji, o.data_dostawy, o.transport_hds, "
        "p.nazwa AS nazwa_produktu, p.jednostka "
        "FROM orders o "
        "LEFT JOIN products p ON o.kod_produktu = p.kod_produktu "
        f"WHERE o.nr_zlecenia IN ({placeholders})"
    )
    return [dict(row) for row in conn.execute(sql, order_ids).fetchall()]


def _fetch_complaints(
    conn: sqlite3.Connection,
    complaint_ids: list[str],
    order_ids: list[str],
) -> list[dict[str, Any]]:
    """Pobiera reklamacje powiązane z numerem zgłoszenia lub zlecenia."""
    clauses: list[str] = []
    params: list[str] = []
    if complaint_ids:
        ph = ",".join("?" for _ in complaint_ids)
        clauses.append(f"nr_zgloszenia IN ({ph})")
        params.extend(complaint_ids)
    if order_ids:
        ph = ",".join("?" for _ in order_ids)
        clauses.append(f"nr_zlecenia IN ({ph})")
        params.extend(order_ids)
    if not clauses:
        return []

    sql = (
        "SELECT nr_zgloszenia, nr_zlecenia, status, decyzja, data_aktualizacji "
        f"FROM complaints WHERE {' OR '.join(clauses)}"
    )
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def fetch_db_context(
    analysis: MessageAnalysis,
    sources: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Łączy zweryfikowane rekordy SQLite z dopasowanymi fragmentami PDF."""
    order_ids = [analysis.nr_zlecenia] if analysis.nr_zlecenia else []
    complaint_ids = [analysis.nr_zgloszenia] if analysis.nr_zgloszenia else []
    explicit_skus = list(analysis.kody_produktow)

    conn = _open_readonly_db()
    try:
        complaints = _fetch_complaints(conn, complaint_ids, order_ids)
        all_order_ids = _unique_upper(
            order_ids + [row["nr_zlecenia"] for row in complaints]
        )
        orders = _fetch_orders(conn, all_order_ids)
        if orders:
            complaints = _fetch_complaints(conn, complaint_ids, all_order_ids)

        order_skus = [row["kod_produktu"] for row in orders]
        if orders and analysis.kategoria in {"reklamacja", "status_zlecenia"}:
            final_skus = _unique_upper(explicit_skus + order_skus)
        else:
            rag_skus: list[str] = []
            for item in sources[:2]:
                rag_skus.extend(SKU_PATTERN.findall(item["text"]))
            final_skus = _unique_upper(
                explicit_skus + order_skus + rag_skus)[:4]

        products = _fetch_products(conn, final_skus)
    finally:
        conn.close()

    return {
        "products": products,
        "orders": orders,
        "complaints": complaints,
    }


def format_db_context(db_data: dict[str, list[dict[str, Any]]]) -> str:
    """Formatuje rekordy SQLite na czytelny blok tekstowy dla promptu LLM."""
    lines: list[str] = []

    if db_data["products"]:
        lines.append("Produkty (aktualny magazyn):")
        for prod in db_data["products"]:
            lines.append(
                f"- {prod['kod_produktu']} | {prod['nazwa']} | "
                f"cena netto: {prod['cena_netto']:.2f} zł / {prod['jednostka']} | "
                f"stan: {prod['stan_magazynowy']} | "
                f"partia/odcień: {prod['partia_odcien']} | "
                f"wysyłka: {prod['czas_wysylki_dni']} dni rob."
            )

    if db_data["orders"]:
        lines.append("Zlecenia:")
        for ord_row in db_data["orders"]:
            hds = "TAK" if ord_row["transport_hds"] else "NIE"
            lines.append(
                f"- {ord_row['nr_zlecenia']} | klient: {ord_row['klient']} | "
                f"produkt: {ord_row['kod_produktu']} "
                f"({ord_row['nazwa_produktu'] or 'nieznany'}) | "
                f"ilość: {ord_row['ilosc']} ({ord_row['jednostka'] or 'szt.'}) | "
                f"status: {ord_row['status_realizacji']} | "
                f"dostawa: {ord_row['data_dostawy']} | HDS: {hds}"
            )

    if db_data["complaints"]:
        lines.append("Reklamacje:")
        for comp in db_data["complaints"]:
            lines.append(
                f"- {comp['nr_zgloszenia']} (zlecenie {comp['nr_zlecenia']}) | "
                f"status: {comp['status']} | akt.: {comp['data_aktualizacji']} | "
                f"decyzja: {comp['decyzja']}"
            )

    return "\n".join(lines) if lines else "Brak dopasowanych rekordów w SQLite."


def format_rag_context(sources: list[dict[str, Any]]) -> str:
    """Formatuje fragmenty PDF-ów z powtórzonym źródłem na początku i końcu."""
    if not sources:
        return "Brak trafionych fragmentów w dokumentach PDF."
    blocks: list[str] = []
    for idx, src in enumerate(sources, start=1):
        ref = f"{src['source']}, str. {src['page']}"
        blocks.append(
            f"[Fragment {idx} | ŹRÓDŁO: {ref} | trafność: {src['score']:.3f}]\n"
            f"{src['text']}\n"
            f"[Koniec fragmentu {idx} — cytuj wyłącznie jako: ({ref})]"
        )
    return "\n\n".join(blocks)


def generate_draft_reply(
    message: str,
    analysis: MessageAnalysis,
    db_data: dict[str, list[dict[str, Any]]],
    sources: list[dict[str, Any]],
) -> str:
    """Generuje roboczy szkic odpowiedzi e-mail z cytowaniem źródeł PDF."""
    today_str = date.today().isoformat()
    available_refs = ", ".join(
        dict.fromkeys(f"({s['source']}, str. {s['page']})" for s in sources)
    )
    qty_label = analysis.ilosc if analysis.ilosc is not None else "nie podano"

    user_prompt = (
        f"DZISIEJSZA DATA: {today_str}\n\n"
        f"WIADOMOŚĆ KLIENTA:\n{message}\n\n"
        f"WSTĘPNA KLASYFIKACJA:\n"
        f"Kategoria: {analysis.kategoria} | Priorytet: {analysis.priorytet} | "
        f"Ilość z zapytania: {qty_label}\n\n"
        f"DANE Z BAZY SQLITE:\n{format_db_context(db_data)}\n\n"
        f"FRAGMENTY DOKUMENTÓW PDF:\n{format_rag_context(sources)}\n\n"
        f"DOSTĘPNE CYTATY ŹRÓDEŁ: {available_refs or 'brak'}\n\n"
        "Napisz roboczy szkic odpowiedzi e-mail dla pracownika."
    )
    try:
        response = ollama.chat(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": DRAFT_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            options={"temperature": 0.1},
        )
        return _enforce_formal_tone(_get_message_content(response).strip())
    except (ollama.ResponseError, ConnectionError, OSError) as exc:
        raise RuntimeError(
            f"Błąd generowania odpowiedzi modelem '{LLM_MODEL}': {exc}"
        ) from exc


def analyze_and_draft(message: str, top_k: int = 5) -> dict[str, Any]:
    """Pełny potok BudoPro: klasyfikacja -> RAG -> SQLite -> szkic odpowiedzi."""
    clean_msg = message.strip()
    if not clean_msg:
        raise ValueError("Treść wiadomości klienta nie może być pusta.")

    t_start = time.perf_counter()
    analysis = classify_message(clean_msg)
    sources = retrieve_docs(clean_msg, top_k=top_k)
    db_data = fetch_db_context(analysis, sources)
    draft_reply = generate_draft_reply(clean_msg, analysis, db_data, sources)
    elapsed = round(time.perf_counter() - t_start, 2)

    return {
        "analysis": analysis.model_dump(),
        "db_data": db_data,
        "sources": sources,
        "draft_reply": draft_reply,
        "elapsed_sec": elapsed,
    }


def _run_smoke_tests() -> None:
    """Testuje pełny potok AI na 3 realistycznych wiadomościach klientów."""
    samples = [
        (
            "Dzień dobry, czy klej BP-KLJ-02 nadaje się na taras pod ogrzewanie "
            "podłogowe? Jeśli nie, jaki inny polecacie i ile wyjdzie netto za "
            "10 worków?"
        ),
        (
            "Witam, co się dzieje z moim zamówieniem ZM-2026-103 i reklamacją "
            "uszkodzonej palety?"
        ),
        (
            "Czy mogę zwrócić 2 nieotwarte puszki farby BP-FRB-02 z mieszalnika, "
            "bo odcień nie pasuje do salonu?"
        ),
    ]

    for idx, msg in enumerate(samples, start=1):
        print(f"\n{'=' * 72}")
        print(f"TEST {idx}: {msg}")
        result = analyze_and_draft(msg)
        print(f"\n[JSON] {json.dumps(result['analysis'], ensure_ascii=False)}")
        print(
            f"[SQLite] produkty: {len(result['db_data']['products'])}, "
            f"zlecenia: {len(result['db_data']['orders'])}, "
            f"reklamacje: {len(result['db_data']['complaints'])}"
        )
        print("[Źródła PDF]")
        for src in result["sources"][:3]:
            print(
                f"  - {src['source']} | str. {src['page']} "
                f"| trafność: {src['score']:.3f}"
            )
        print(f"\n[SZKIC ODPOWIEDZI | czas: {result['elapsed_sec']} s]\n")
        print(result["draft_reply"])


if __name__ == "__main__":
    _run_smoke_tests()
