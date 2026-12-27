# Asystent BudoPro — lokalny asystent ofertowo-serwisowy (RAG + SQLite + Ollama)

**Uwaga:** to projekt pokazowy (*case study / demo*). **Skład Budowlany BudoPro**, katalogi w `data/pdfs/` oraz dane w bazie SQLite są fikcyjne. Projekt pokazuje, jak lokalne AI może wspierać obsługę mailową w składzie budowlanym bez wysyłania danych firmy do chmury.

## Jaki problem rozwiązuje
W składach budowlanych i hurtowniach duża część zgłoszeń to powtarzalne pytania o:
- dobór produktu, zastosowanie i parametry chemii budowlanej,
- cenę netto i aktualny stan magazynowy,
- status zamówienia albo reklamacji,
- zasady dostaw, palet i zwrotów.

System przyjmuje treść wiadomości klienta, wyciąga kluczowe dane, sprawdza lokalną bazę magazynu oraz poindeksowane PDF-y i przygotowuje **roboczy szkic odpowiedzi** z odniesieniem do konkretnych plików i stron. **Nie wysyła maili samodzielnie** — każdą odpowiedź zatwierdza pracownik (`human_review_required: true`).

## Demo wideo

Kliknij miniaturkę poniżej, aby obejrzeć krótkie demo działania Asystenta BudoPro:

[![Obejrzyj demo Asystenta BudoPro](https://img.youtube.com/vi/6bR94U8DmHU/hqdefault.jpg)](https://youtu.be/6bR94U8DmHU)


## Jak to działa (podejście hybrydowe: LLM + regex + SQLite)

### 1. Indeksowanie dokumentów (`ingest.py`)
- Odczyt plików PDF z `data/pdfs/` przez bibliotekę `pypdf` (`PdfReader`).
- Czyszczenie tekstu z zachowaniem podziałów linii i podział każdej strony na nakładające się fragmenty: **`CHUNK_SIZE = 850` znaków**, **`CHUNK_OVERLAP = 150` znaków** (cięcie na znaku nowej linii lub spacji w drugiej połowie fragmentu).
- Przed wektoryzacją do treści każdego fragmentu doklejany jest nagłówek z nazwą pliku i numerem strony (`Dokument: <plik>, strona <nr>`), żeby poprawić trafność wyszukiwania.
- Embeddingi generowane są lokalnie przez Ollamę modelem **`bge-m3:latest`** (paczki po `BATCH_SIZE = 8`) i zapisywane w kolekcji ChromaDB **`budopro_docs`** z metryką **`cosine`**. Każde uruchomienie `ingest.py` odtwarza kolekcję od zera, żeby uniknąć duplikatów.

### 2. Potok analizy (`rag_engine.py` → `analyze_and_draft`)
1. **Klasyfikacja i identyfikatory (`classify_message`):**
   - Lokalny model **`llama3.1:latest`** (`format="json"`, `temperature=0.0`) zwraca `kategoria` (`wycena`, `reklamacja`, `pytanie_techniczne`, `status_zlecenia`, `dostawa_zwroty`, `inne`), `priorytet` (`niski`, `normalny`, `wysoki`), `temat_skrot` (w prompcie maks. 12 słów, w kodzie ucinane do 120 znaków) oraz zapasową `ilosc`.
   - **Deterministyczny regex** wyciąga kody produktów (`BP-XX-00` / `BP-XXXX-00`), numery zleceń (`ZM-0000-000`), zgłoszeń reklamacyjnych (`REK-0000-000`) i ilość z jednostkami (worki, szt., puszki, paczki, palety, wiadra, opakowania).
   - **Bezpiecznik regułowy (`_refine_classification`):** jeśli model uzna zwrot towaru bez wady za `reklamacja`, reguła poprawia kategorię na `dostawa_zwroty`, a priorytet z `wysoki` na `normalny` (o ile brak pilnych słów kluczowych).
2. **Wyszukiwanie w PDF (`retrieve_docs`):** pobieranych jest domyślnie `top_k = 5` fragmentów z ChromaDB (`score = 1.0 - distance`) wraz z nazwą pliku i numerem strony.
3. **Odczyt SQLite (`fetch_db_context`):** baza `data/inventory.db` jest otwierana wyłącznie w trybie **tylko do odczytu** (`?mode=ro`). Backend pobiera dopasowane rekordy z tabel `products`, `orders` i `complaints`. Poza reklamacjami i pytaniami o status zlecenia dodatkowo szuka kodów SKU w 2 pierwszych trafionych fragmentach PDF (limit 4 produktów na zapytanie).
4. **Szkic odpowiedzi (`generate_draft_reply`):** model **`llama3.1:latest`** (`temperature=0.1`) dostaje dzisiejszą datę, rekordy z SQLite oraz fragmenty PDF z etykietą `ŹRÓDŁO` powtórzoną na początku i końcu każdego bloku. Po wygenerowaniu odpowiedzi filtr `_enforce_formal_tone()` podmienia typowe nieformalne zwroty (np. „masz”, „możesz”, „twój”) na formę „Państwo”.

## API (`app.py`, FastAPI)
Interfejs WWW działa pod `/`, a automatyczna dokumentacja OpenAPI pod `/docs`.

- `GET /api/health` — sprawdza gotowość SQLite, ChromaDB, plików PDF, połączenia z Ollamą i obecność obu modeli (`llama3.1:latest`, `bge-m3:latest`).
- `GET /api/samples` — zwraca 5 gotowych wiadomości testowych do szybkiego sprawdzenia panelu.
- `GET /api/inventory` — podgląd tabel `products`, `orders` i `complaints` z SQLite (read-only).
- `POST /api/analyze` — uruchamia pełny potok AI (`message`: 3–4000 znaków, `top_k`: 1–8, domyślnie 5) i zwraca klasyfikację, dane z SQLite, źródła PDF, szkic odpowiedzi, czas oraz flagę `human_review_required: true`.
- `GET /pdfs/{filename}` — podgląd wyłącznie plików PDF istniejących w `data/pdfs/` (z blokadą `/` i `\` w nazwie pliku).

## Wyniki testów (`eval.py` / `eval_report.json`)
Testy uruchomione w trybie `full_pipeline` (`top_k = 5`) na zestawie **18 fikcyjnych wiadomości** (`test_cases.json`).

**Sprzęt testowy:** AMD Ryzen 9 7900X (12 rdzeni), NVIDIA GeForce RTX 5070 (12 GB VRAM), 32 GB RAM.

| Metryka | Wynik | Uwagi |
| :--- | :--- | :--- |
| Poprawność kategorii | **18 / 18** (100%) | zestaw 18 przypadków (`test_cases.json`) |
| Poprawność priorytetu | **18 / 18** (100%) | |
| Ekstrakcja kodów SKU, zleceń i ilości | **18 / 18** (100%) | głównie dzięki deterministycznym regexom |
| Trafność RAG Hit@1 / Hit@3 | **14 / 16** (87,5%) | 16 spraw wymaga PDF (TC16 i TC18 go nie oczekują) |
| Trafność RAG Hit@5 | **15 / 16** (93,75%) | |
| RAG MRR | **0,887** | |
| Brak zmyślonych nazw PDF w szkicu | **18 / 18** (100%) | sprawdzana zgodność nazw cytowanych plików |
| Obecność oczekiwanego źródła w cytatach szkicu | **14 / 16** (87,5%) | |
| Brak wykrytych nieformalnych zwrotów | **18 / 18** (100%) | na liście słów sprawdzanych przez `eval.py` |
| Błędy wykonania (`errors`) | **0** | |
| Średni czas pełnego potoku | **4,07 s** | zakres: 2,39–5,84 s (zależnie od długości szkicu) |

**Gdzie system się potknął (konkrety z `test_cases.json` i `eval_report.json`):**
- **TC07** (`wycena`, SKU `BP-FRB-02`, ilość `4`) — pytanie: *„Ile wyniesie koszt netto za 4 puszki farby ceramicznej BP-FRB-02 i czy macie ją od ręki?”*
  - Wyszukiwanie wektorowe nie trafiło pliku `katalog_produktow_2026.pdf` w top-5 (`rag_hit_rank: null`; na miejscach 1–3 znalazły się `dostawy_palety_i_zwroty.pdf:s2` oraz dwa razy `karty_techniczne_chemii.pdf:s2`). W szkicu nie pojawił się żaden cytat z PDF (`cited_pdfs: []`).
  - Deterministyczny regex poprawnie wykrył jednak `BP-FRB-02` i ilość `4`, więc backend i tak pobrał rekord produktu bezpośrednio z SQLite.
- **TC17** (`dostawa_zwroty`, SKU `BP-KLJ-01`, ilość `3`) — pytanie: *„Zostały mi po remoncie 3 nieotwarte worki kleju BP-KLJ-01 bez wad. Czy mogę je oddać i na jakich warunkach?”*
  - Klasyfikacja i identyfikatory wyszły poprawnie (`dostawa_zwroty`, `normalny`, `BP-KLJ-01`, `3`), ale oczekiwany plik `dostawy_palety_i_zwroty.pdf` trafił dopiero na **5. miejsce** (wyprzedziły go m.in. dwa fragmenty `warunki_gwarancji_i_reklamacji.pdf:s2` i `katalog_produktow_2026.pdf:s2`). W rezultacie model w szkicu zacytował tylko `warunki_gwarancji_i_reklamacji.pdf` oraz `katalog_produktow_2026.pdf`, pomijając właściwy regulamin zwrotów z 5. pozycji.
- **Nadmiarowe cytaty w części spraw:** przykładowo w **TC09** (zwrot farby z mieszalnika) model poprawnie zacytował `dostawy_palety_i_zwroty.pdf`, ale dorzucił też cytaty z `warunki_gwarancji_i_reklamacji.pdf` oraz `karty_techniczne_chemii.pdf` (a w **TC12** dodatkowo z `katalog_produktow_2026.pdf`) — dlatego odpowiedź wymaga weryfikacji przez pracownika.

**Ważny kontekst do wyników:**
- Wyniki 18/18 w klasyfikacji, identyfikatorach i tonie pochodzą z małej, testowej próby dopasowanej do reguł BudoPro — nie oznaczają 100% skuteczności na chaotycznych, prawdziwych mailach od klientów.
- Automatyczna ewaluacja w `eval_report.json` sprawdza m.in. nazwy cytowanych plików i listę nieformalnych słów, **nie weryfikuje jednak automatycznie merytorycznej poprawności każdego obliczenia ceny ani logicznego sensu całej odpowiedzi**.
- Czas **~4 s** został zmierzony na **RTX 5070 (12 GB VRAM) + Ryzen 9 7900X**; na komputerze biurowym bez dedykowanej karty graficznej (tryb CPU) odpowiedź będzie zauważalnie wolniejsza.

## Technologie
- **Backend / API:** Python, FastAPI, Uvicorn, Pydantic
- **Lokalne modele (Ollama):** `llama3.1:latest` (klasyfikacja JSON + szkic maila), `bge-m3:latest` (embeddingi)
- **RAG i PDF:** ChromaDB (lokalnie w `data/chroma_db/`, `cosine`), `pypdf`, ReportLab (`generate_pdfs.py`)
- **Baza operacyjna:** SQLite (`data/inventory.db`, tryb read-only w aplikacji)
- **Interfejs:** `static/index.html`

## Struktura projektu
```text
asystent_budopro/
├── app.py                  # serwer FastAPI i endpointy REST / PDF
├── rag_engine.py           # potok AI: klasyfikacja JSON, RAG, SQLite (RO), szkic maila
├── ingest.py               # podział PDF-ów (pypdf) i indeksowanie w ChromaDB
├── seed_db.py              # utworzenie i zasilenie bazy SQLite (data/inventory.db)
├── generate_pdfs.py        # generator fikcyjnych PDF-ów (ReportLab)
├── eval.py                 # skrypt ewaluacyjny
├── test_cases.json         # 18 testowych wiadomości klientów
├── eval_report.json        # zapisany raport z ostatniego uruchomienia eval.py
├── requirements.txt        # zależności Pythona