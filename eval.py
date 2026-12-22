"""Skrypt ewaluacyjny projektu BudoPro: metryki LLM, RAG (bge-m3) i cytowań."""

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any

from rag_engine import PDF_DIR, analyze_and_draft, classify_message, retrieve_docs

BASE_DIR = Path(__file__).resolve().parent
CASES_PATH = BASE_DIR / "test_cases.json"
REPORT_PATH = BASE_DIR / "eval_report.json"

CITATION_PDF_PATTERN = re.compile(r"[\w\-]+\.pdf", re.IGNORECASE)
INFORMAL_PATTERN = re.compile(
    r"\b(ty|ciebie|tobie|twój|twoja|twoje|masz|możesz|musisz)\b",
    re.IGNORECASE,
)


def _known_pdf_names() -> set[str]:
    """Zwraca zbiór nazw rzeczywistych plików PDF w katalogu data/pdfs."""
    if not PDF_DIR.exists():
        return set()
    return {path.name.lower() for path in PDF_DIR.glob("*.pdf")}


def _pct(hits: int, total: int) -> str:
    """Formatuje stosunek jako wartość procentową."""
    if total == 0:
        return "brak danych"
    return f"{hits}/{total} ({(hits / total) * 100:.1f}%)"


def _find_first_hit_rank(
    sources: list[dict[str, Any]],
    expected_sources: list[str],
) -> int | None:
    """Zwraca pozycję (1-based) pierwszego trafnego pliku PDF z ChromaDB."""
    expected_lower = {name.lower() for name in expected_sources}
    for idx, item in enumerate(sources, start=1):
        if str(item.get("source", "")).lower() in expected_lower:
            return idx
    return None


def _evaluate_draft_quality(
    draft: str,
    expected_sources: list[str],
    known_pdfs: set[str],
) -> dict[str, Any]:
    """Weryfikuje cytowania PDF oraz formalność stylu w szkicu odpowiedzi."""
    cited_raw = [name.lower() for name in CITATION_PDF_PATTERN.findall(draft)]
    cited_unique = list(dict.fromkeys(cited_raw))
    hallucinated = [name for name in cited_unique if name not in known_pdfs]

    expected_lower = {name.lower() for name in expected_sources}
    has_expected_citation = (
        any(name in expected_lower for name in cited_unique)
        if expected_sources
        else None
    )
    informal_matches = sorted(
        {match.group(0).lower() for match in INFORMAL_PATTERN.finditer(draft)}
    )
    return {
        "cited_pdfs": cited_unique,
        "hallucinated_pdfs": hallucinated,
        "has_expected_citation": has_expected_citation,
        "informal_words": informal_matches,
    }


def _warmup_models() -> None:
    """Rozgrzewa modele w Ollamie przed pomiarem średniego czasu odpowiedzi."""
    print("Rozgrzewanie modeli (llama3.1 + bge-m3)...")
    classify_message("Dzień dobry, proszę o krótką informację.")
    retrieve_docs("klej do płytek", top_k=1)


def _load_cases(limit: int | None) -> list[dict[str, Any]]:
    """Wczytuje przypadki testowe z pliku test_cases.json."""
    if not CASES_PATH.exists():
        raise FileNotFoundError(
            f"Nie znaleziono pliku '{CASES_PATH}'. Utwórz test_cases.json."
        )
    data = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if limit is not None and limit > 0:
        return list(data[:limit])
    return list(data)


def _evaluate_case(
    case: dict[str, Any],
    top_k: int,
    no_draft: bool,
    known_pdfs: set[str],
) -> dict[str, Any]:
    """Uruchamia i ocenia pojedynczy przypadek testowy."""
    message = case["message"]
    t0 = time.perf_counter()

    if no_draft:
        analysis_obj = classify_message(message)
        analysis = analysis_obj.model_dump()
        sources = retrieve_docs(message, top_k=top_k)
        draft_reply = ""
        elapsed = round(time.perf_counter() - t0, 2)
    else:
        result = analyze_and_draft(message, top_k=top_k)
        analysis = result["analysis"]
        sources = result["sources"]
        draft_reply = result["draft_reply"]
        elapsed = float(result["elapsed_sec"])

    expected_skus = sorted(s.upper() for s in case.get("expected_skus", []))
    actual_skus = sorted(s.upper() for s in analysis.get("kody_produktow", []))

    cat_ok = analysis["kategoria"] == case["expected_category"]
    prio_ok = analysis["priorytet"] == case["expected_priority"]
    ids_ok = (
        actual_skus == expected_skus
        and analysis.get("nr_zlecenia") == case.get("expected_order")
        and analysis.get("nr_zgloszenia") == case.get("expected_complaint")
        and analysis.get("ilosc") == case.get("expected_qty")
    )

    expected_sources = list(case.get("expected_sources", []))
    rank = (
        _find_first_hit_rank(sources, expected_sources)
        if expected_sources
        else None
    )

    draft_check = (
        _evaluate_draft_quality(draft_reply, expected_sources, known_pdfs)
        if not no_draft
        else None
    )

    return {
        "id": case["id"],
        "elapsed_sec": elapsed,
        "cat_ok": cat_ok,
        "prio_ok": priorytet_check(prio_ok),
        "ids_ok": ids_ok,
        "expected_category": case["expected_category"],
        "actual_category": analysis["kategoria"],
        "expected_priority": case["expected_priority"],
        "actual_priority": analysis["priorytet"],
        "expected_ids": {
            "skus": expected_skus,
            "order": case.get("expected_order"),
            "complaint": case.get("expected_complaint"),
            "qty": case.get("expected_qty"),
        },
        "actual_ids": {
            "skus": actual_skus,
            "order": analysis.get("nr_zlecenia"),
            "complaint": analysis.get("nr_zgloszenia"),
            "qty": analysis.get("ilosc"),
        },
        "expected_sources": expected_sources,
        "top_sources": [
            f"{s['source']}:s{s['page']}" for s in sources[:3]
        ],
        "rag_hit_rank": rank,
        "draft_check": draft_check,
    }


def priorytet_check(value: bool) -> bool:
    """Jawna konwersja wyniku porównania priorytetu."""
    return bool(value)


def _summarize(
    records: list[dict[str, Any]],
    top_k: int,
    no_draft: bool,
) -> dict[str, Any]:
    """Agreguje metryki końcowe z listy ocenionych przypadków."""
    total = len(records)
    cat_hits = sum(1 for r in records if r["cat_ok"])
    prio_hits = sum(1 for r in records if r["prio_ok"])
    ids_hits = sum(1 for r in records if r["ids_ok"])

    rag_records = [r for r in records if r["expected_sources"]]
    rag_total = len(rag_records)
    hit1 = sum(1 for r in rag_records if r["rag_hit_rank"] == 1)
    hit3 = sum(
        1
        for r in rag_records
        if r["rag_hit_rank"] is not None and r["rag_hit_rank"] <= 3
    )
    hitk = sum(
        1
        for r in rag_records
        if r["rag_hit_rank"] is not None and r["rag_hit_rank"] <= top_k
    )
    mrr = (
        sum(
            1.0 / r["rag_hit_rank"]
            for r in rag_records
            if r["rag_hit_rank"] is not None
        )
        / rag_total
        if rag_total
        else 0.0
    )

    avg_time = (
        sum(r["elapsed_sec"] for r in records) / total if total else 0.0
    )

    summary: dict[str, Any] = {
        "mode": "fast_no_draft" if no_draft else "full_pipeline",
        "top_k": top_k,
        "total_cases": total,
        "category_hits": cat_hits,
        "priority_hits": prio_hits,
        "ids_hits": ids_hits,
        "rag_total": rag_total,
        "rag_hit1": hit1,
        "rag_hit3": hit3,
        "rag_hitk": hitk,
        "rag_mrr": round(mrr, 3),
        "avg_elapsed_sec": round(avg_time, 2),
    }

    if not no_draft:
        no_halluc = sum(
            1
            for r in records
            if not r["draft_check"]["hallucinated_pdfs"]
        )
        cited_ok_cases = [
            r
            for r in rag_records
            if r["draft_check"]["has_expected_citation"] is not None
        ]
        cited_ok = sum(
            1
            for r in cited_ok_cases
            if r["draft_check"]["has_expected_citation"]
        )
        formal_ok = sum(
            1
            for r in records
            if not r["draft_check"]["informal_words"]
        )
        summary.update(
            {
                "no_hallucinated_pdf_hits": no_halluc,
                "expected_citation_hits": cited_ok,
                "expected_citation_total": len(cited_ok_cases),
                "formal_tone_hits": formal_ok,
            }
        )

    return summary


def _print_readme_table(summary: dict[str, Any]) -> None:
    """Wypisuje gotową tabelę Markdown z metrykami do pliku README.md."""
    total = summary["total_cases"]
    rag_total = summary["rag_total"]
    top_k = summary["top_k"]

    print("\n--- Gotowa tabela do README.md ---")
    print("| Metryka | Wynik |")
    print("| --- | --- |")
    print(
        f"| Klasyfikacja kategorii (`llama3.1`) "
        f"| {_pct(summary['category_hits'], total)} |"
    )
    print(
        f"| Klasyfikacja priorytetu "
        f"| {_pct(summary['priority_hits'], total)} |"
    )
    print(
        f"| Ekstrakcja encji (SKU, zlecenie, reklamacja, ilość) "
        f"| {_pct(summary['ids_hits'], total)} |"
    )
    print(
        f"| RAG Hit@1 (`bge-m3` / ChromaDB) "
        f"| {_pct(summary['rag_hit1'], rag_total)} |"
    )
    print(
        f"| RAG Hit@3 "
        f"| {_pct(summary['rag_hit3'], rag_total)} |"
    )
    print(
        f"| RAG Hit@{top_k} "
        f"| {_pct(summary['rag_hitk'], rag_total)} |"
    )
    print(f"| RAG MRR | {summary['rag_mrr']:.3f} |")

    if summary["mode"] == "full_pipeline":
        print(
            "| Szkice bez zmyślonej nazwy PDF | "
            f"{_pct(summary['no_hallucinated_pdf_hits'], total)} |"
        )
        print(
            "| Szkice z trafnym cytowaniem oczekiwanego PDF | "
            f"{_pct(summary['expected_citation_hits'], summary['expected_citation_total'])} |"
        )
        print(
            "| Szkice z poprawną formą grzecznościową | "
            f"{_pct(summary['formal_tone_hits'], total)} |"
        )

    print(
        "| Średni czas lokalny (po warmupie modeli) | "
        f"{summary['avg_elapsed_sec']:.2f} s |"
    )


def main() -> None:
    """Uruchamia ewaluację wszystkich przypadków i zapisuje eval_report.json."""
    parser = argparse.ArgumentParser(
        description="Ewaluacja jakości modelu RAG + LLM dla asystenta BudoPro."
    )
    parser.add_argument(
        "--no-draft",
        action="store_true",
        help="Szybki test (klasyfikacja + RAG bez generowania szkicu e-mail).",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Liczba pobieranych fragmentów PDF z ChromaDB (domyślnie: 5).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Ogranicz liczbę testów (np. --limit 3 do szybkiego sprawdzenia).",
    )
    args = parser.parse_args()

    cases = _load_cases(args.limit)
    known_pdfs = _known_pdf_names()
    _warmup_models()

    records: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    print(
        f"\nStart ewaluacji: {len(cases)} przypadków | "
        f"tryb: {'fast (--no-draft)' if args.no_draft else 'full pipeline'}\n"
    )
    for idx, case in enumerate(cases, start=1):
        try:
            rec = _evaluate_case(case, args.top_k, args.no_draft, known_pdfs)
            records.append(rec)

            flags = [
                f"kat={'OK' if rec['cat_ok'] else 'ERR'}",
                f"prio={'OK' if rec['prio_ok'] else 'ERR'}",
                f"enc={'OK' if rec['ids_ok'] else 'ERR'}",
            ]
            if rec["expected_sources"]:
                rank_str = f"#{rec['rag_hit_rank']}" if rec["rag_hit_rank"] else "MISS"
                flags.append(f"rag={rank_str}")
            if rec["draft_check"] is not None:
                dc = rec["draft_check"]
                if dc["has_expected_citation"] is not None:
                    flags.append(
                        f"cyt={'OK' if dc['has_expected_citation'] else 'ERR'}"
                    )
                if dc["informal_words"]:
                    flags.append("styl=ERR")

            print(
                f"[{idx:02d}/{len(cases):02d}] {case['id']} | "
                f"{', '.join(flags)} | {rec['elapsed_sec']:.2f} s"
            )
            if not rec["cat_ok"]:
                print(
                    f"       kategoria: jest '{rec['actual_category']}', "
                    f"oczekiwano '{rec['expected_category']}'"
                )
            if not rec["prio_ok"]:
                print(
                    f"       priorytet: jest '{rec['actual_priority']}', "
                    f"oczekiwano '{rec['expected_priority']}'"
                )
            if not rec["ids_ok"]:
                print(
                    f"       encje: jest {rec['actual_ids']}, "
                    f"oczekiwano {rec['expected_ids']}"
                )
            if rec["expected_sources"] and rec["rag_hit_rank"] != 1:
                print(
                    f"       RAG top-3: {rec['top_sources']} "
                    f"(oczekiwano {rec['expected_sources']})"
                )
            if rec["draft_check"] and rec["draft_check"]["has_expected_citation"] is False:
                print(
                    f"       cytaty w szkicu: {rec['draft_check']['cited_pdfs']} "
                    f"(oczekiwano {rec['expected_sources']})"
                )
            if rec["draft_check"] and rec["draft_check"]["informal_words"]:
                print(
                    "       nieformalne zwroty: "
                    f"{rec['draft_check']['informal_words']}"
                )
        except (FileNotFoundError, RuntimeError, ValueError) as exc:
            errors.append({"id": case["id"], "error": str(exc)})
            print(f"[{idx:02d}/{len(cases):02d}] {case['id']} | BŁĄD: {exc}")

    summary = _summarize(records, args.top_k, args.no_draft)
    summary["errors"] = errors

    report = {"summary": summary, "cases": records}
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    _print_readme_table(summary)
    print(f"\nPełny raport zapisano w: {REPORT_PATH}")


if __name__ == "__main__":
    main()
