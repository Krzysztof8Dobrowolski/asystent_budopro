# BudoPro — Lokalny Asystent AI dla Składu Budowlanego (RAG + SQLite + Ollama)

Projekt pokazowy (case study) w pełni **lokalnego systemu wsparcia obsługi klienta** dla małego lub średniego składu materiałów budowlanych. Cały potok — embeddingi, baza wektorowa, model językowy i baza magazynowa — działa **on-premise bez wysyłania korespondencji klientów poza komputer firmy** (zgodność z RODO, brak opłat per zapytanie do zewnętrznego API).

> **Model pracy: Human-in-the-loop.** System nie wysyła wiadomości samodzielnie — klasyfikuje zgłoszenie, sprawdza aktualne dane w bazie SQLite oraz cytuje dokumenty PDF, a następnie przygotowuje roboczy szkic e-mail do zatwierdzenia przez pracownika.

## Problem biznesowy

Pracownicy hurtowni i składów budowlanych codziennie odpowiadają na powtarzalne zapytania o dobór chemii budowlanej, ceny netto, dostępność na magazynie, status zleceń, reklamacje i warunki zwrotów. Ręczne przełączanie się między skrzynką e-mail, systemem magazynowym i wielostronicowymi kartami PDF wydłuża czas reakcji i zwiększa ryzyko pomyłek w wycenach lub regulaminie.

## Architektura i stos technologiczny

```text
Wiadomość klienta (panel WWW)
   │
   ├─► Klasyfikacja JSON (llama3.1) + regex encji (SKU, ZM, REK, ilość)
   │      └─► hybrydowy bezpiecznik regułowy (zwrot bez wady ≠ reklamacja)
   │
   ├─► Wyszukiwanie semantyczne RAG (bge-m3 + ChromaDB, top_k=5)
   │      └─► fragmenty z 4 firmowych PDF-ów z zakotwiczoną nazwą źródła i stroną
   │
   ├─► Odczyt bazy magazynowej SQLite (tryb tylko do odczytu: ?mode=ro)
   │      └─► ceny netto, stany magazynowe, zlecenia i statusy reklamacji
   │
   └─► Szkic odpowiedzi (llama3.1) + normalizacja stylu grzecznościowego
          └─► FastAPI + Tailwind CSS (podgląd SQLite + klikalne źródła PDF)
```

* **Backend:** Python, FastAPI, Pydantic, Uvicorn
* **AI lokalne:** Ollama (`llama3.1:latest`, `bge-m3:latest`)
* **Wyszukiwanie wiedzy:** ChromaDB (indeksowane dokumenty PDF)
* **Dane operacyjne:** SQLite (`data/inventory.db`, dostęp read-only z silnika RAG)
* **Frontend:** HTML + Tailwind CSS (`static/index.html`)
* **Ewaluacja:** `test_cases.json` (18 scenariuszy) + `eval.py` → `eval_report.json`

## Kluczowe funkcje

* Klasyfikacja zgłoszeń do 6 kategorii (`wycena`, `reklamacja`, `pytanie_techniczne`, `status_zlecenia`, `dostawa_zwroty`, `inne`) i 3 poziomów priorytetu.
* Deterministyczna ekstrakcja kodów produktów (`BP-...`), numerów zleceń (`ZM-...`), reklamacji (`REK-...`) i ilości z treści maila.
* Hybrydowa kontrola `reklamacja` vs `dostawa_zwroty` (zwrot nieotwartego towaru bez wady kierowany jest do zasad zwrotów, nie do reklamacji).
* Baza wiedzy oparta na 4 przykładowych dokumentach PDF (`katalog_produktow_2026.pdf`, `karty_techniczne_chemii.pdf`, `dostawy_palety_i_zwroty.pdf`, `warunki_gwarancji_i_reklamacji.pdf`) z klikalnymi odnośnikami w panelu WWW.
* Podgląd aktualnych stanów magazynowych w modalu SQLite oraz wymuszona forma grzecznościowa („Państwo”) poprzez post-processing `_enforce_formal_tone`.

## Wyniki ewaluacji (`eval.py`)

Pomiar wykonany lokalnie w trybie pełnego potoku (`full pipeline`, `top_k=5`) po rozgrzaniu modeli (`llama3.1:latest` + `bge-m3:latest`) na 18 przypadkach z `test_cases.json`:

| Metryka | Wynik |
| --- | --- |
| Klasyfikacja kategorii (`llama3.1`) | 18/18 (100.0%) |
| Klasyfikacja priorytetu | 18/18 (100.0%) |
| Ekstrakcja encji (SKU, zlecenie, reklamacja, ilość) | 18/18 (100.0%) |
| RAG Hit@1 (`bge-m3` / ChromaDB) | 14/16 (87.5%) |
| RAG Hit@3 | 14/16 (87.5%) |
| RAG Hit@5 | 15/16 (93.8%) |
| RAG MRR | 0.887 |
| Szkice bez zmyślonej nazwy PDF | 18/18 (100.0%) |
| Szkice z trafnym cytowaniem oczekiwanego PDF | 14/16 (87.5%) |
| Szkice z poprawną formą grzecznościową | 18/18 (100.0%) |
| Średni czas lokalny (po warmupie modeli) | 4.07 s |

*Metryki RAG oraz trafnego cytowania liczone są dla 16 przypadków wymagających konkretnego pliku PDF (`TC16` — status zlecenia oraz `TC18` — zapytanie marketingowe nie wymagają źródła PDF). Pełne dane znajdują się w pliku `eval_report.json`.*

## Wnioski i znane ograniczenia

* **`TC07` (pytanie o cenę i dostępność `BP-FRB-02`):** wyszukiwanie wektorowe zwróciło na pozycjach 1–3 dokumenty o zwrotach i chemii (oba wymieniają ten kod SKU), zamiast katalogu produktów — stąd brak cytatu z `katalog_produktow_2026.pdf`. Mimo to aktualna cena i stan magazynowy trafiają do modelu bezpośrednio z bazy SQLite dzięki ekstrakcji kodu regexem.
* **`TC17` (zwrot 3 nieotwartych worków `BP-KLJ-01` bez wad):** właściwy plik (`dostawy_palety_i_zwroty.pdf`) znalazł się dopiero na 5. pozycji za warunkami gwarancji i katalogiem. Przy `temperature: 0.1` model potrafi raz zacytować fragment z pozycji #5, a w innym przebiegu oprzeć odpowiedź wyłącznie na fragmentach z top-3.
* **Kierunki dalszego rozwoju:**
  * wyszukiwanie hybrydowe (BM25 + embeddingi) lub reranker dla zapytań zawierających kody SKU,
  * dodanie limitów czasu (`timeout`) i długości generowania (`num_predict`) w wywołaniach klienta Ollamy,
  * rozszerzenie zestawu ewaluacyjnego o przypadki wielowątkowe i niejednoznaczne literówki.

## Uruchomienie lokalne (Windows / PowerShell)

### 1. Wymagania wstępne
* Zainstalowany Python (projekt rozwijany na wersji 3.14) oraz [Ollama](https://ollama.com/).
* Pobrane lokalne modele:
```powershell
ollama pull llama3.1:latest
ollama pull bge-m3:latest
```

### 2. Instalacja i przygotowanie danych
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python seed_db.py
python ingest.py
```

### 3. Start aplikacji i panelu WWW
```powershell
uvicorn app:app --reload
```
Otwórz w przeglądarce: `http://127.0.0.1:8000` (dokumentacja API FastAPI: `http://127.0.0.1:8000/docs`).

### 4. Uruchomienie ewaluacji
```powershell
python eval.py
# lub szybki test bez generowania szkiców e-mail:
python eval.py --no-draft
```

## Struktura głównych plików

```text
asystent_budopro/
├── app.py                  # Backend FastAPI + serwowanie panelu WWW i PDF-ów
├── rag_engine.py           # Klasyfikacja, regex encji, RAG, SQLite RO, szkice
├── seed_db.py              # Tworzenie i zasilenie bazy SQLite (dane przykładowe)
├── ingest.py               # Indeksowanie PDF-ów do lokalnej ChromaDB
├── static/
│   └── index.html          # Interfejs WWW (Tailwind CSS)
├── data/
│   └── pdfs/               # 4 przykładowe dokumenty firmowe BudoPro
├── test_cases.json         # Zestaw 18 przypadków ewaluacyjnych
├── eval.py                 # Skrypt pomiarowy jakości i czasu odpowiedzi
├── eval_report.json        # Raport z ostatniego przebiegu ewaluacji
├── requirements.txt        # Zależności Pythona
└── README.md
```

## Zastrzeżenie

Wszystkie nazwy firm, produkty, stany magazynowe, numery zleceń oraz dokumenty PDF w projekcie są **fikcyjne** i służą wyłącznie celom demonstracyjnym.