import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "inventory.db"


PRODUCTS = [
    # (kod_produktu, nazwa, kategoria, jednostka, cena_netto, stan_magazynowy, partia_odcien, czas_wysylki_dni)
    ("BP-FRB-01", "Farba lateksowa wewnętrzna BudoMat Biała 10 L",
     "Farby", "wiadro 10 L", 149.00, 42, "FM-2026-04A", 1),
    ("BP-FRB-02", "Farba ceramiczna plamoodporna BudoClean Baza C 2,5 L (mieszalnik)",
     "Farby", "puszka 2,5 L", 98.00, 18, "NA ZAMÓWIENIE (mieszalnik)", 1),
    ("BP-FRB-03", "Farba elewacyjna silikonowa BudoFasada 10 L",
     "Farby", "wiadro 10 L", 269.00, 25, "FE-2026-09B", 2),
    ("BP-GRN-01", "Grunt głęboko penetrujący BudoGrunt Pro 5 L",
     "Grunty", "kanister 5 L", 46.00, 64, "GR-2026-11", 1),
    ("BP-KLJ-01", "Klej cementowy BudoFlex C2TE S1 25 kg",
     "Kleje", "worek 25 kg", 59.00, 120, "KL-2026-21", 1),
    ("BP-KLJ-02", "Klej standardowy BudoFix C1T 25 kg",
     "Kleje", "worek 25 kg", 29.50, 85, "KL-2026-18", 1),
    ("BP-KLJ-03", "Klej żelowy odkształcalny BudoGel S2 25 kg",
     "Kleje", "worek 25 kg", 89.00, 0, "Oczekiwana dostawa", 5),
    ("BP-FUG-01", "Fuga cementowa elastyczna BudoFuga Szary Antracyt 2 kg",
     "Fugi", "wiaderko 2 kg", 24.00, 55, "FG-A14", 1),
    ("BP-FUG-02", "Fuga epoksydowa dwuskładnikowa BudoEpoxy 3 kg",
     "Fugi", "zestaw 3 kg", 165.00, 12, "FE-E07", 2),
    ("BP-HYD-01", "Folia w płynie hydroizolacyjna BudoSeal 4,5 kg",
     "Hydroizolacja", "wiadro 4,5 kg", 74.00, 28, "HY-2026-03", 1),
    ("BP-GRS-01", "Gres szkliwiony Beton Szary 60x60 cm",
     "Płytki", "paczka 1,44 m²", 93.60, 90, "K04 / Odcień B2", 2),
    ("BP-GRS-02", "Gres drewnopodobny Dąb Naturalny 20x120 cm",
     "Płytki", "paczka 1,20 m²", 118.80, 36, "K02 / Odcień D1", 2),
    ("BP-GLZ-01", "Glazura ścienna Biel Mat rektyfikowana 30x60 cm",
     "Płytki", "paczka 1,44 m²", 79.20, 48, "K01 / Odcień W1", 1),
    ("BP-GK-01", "Płyta gipsowo-kartonowa standard GKB 12,5 mm (1200x2600)",
     "Sucha zabudowa", "sztuka (3,12 m²)", 34.00, 210, "GK-2026-08", 2),
    ("BP-GK-02", "Płyta gipsowo-kartonowa wodoodporna GKBI 12,5 mm (1200x2600)",
     "Sucha zabudowa", "sztuka (3,12 m²)", 47.00, 74, "GK-2026-08W", 2),
    ("BP-BLC-01", "Bloczek betonu komórkowego kl. 500 (24x24x59 cm)",
     "Murarstwo", "sztuka", 14.20, 960, "BK-2026-12", 3),
]

ORDERS = [
    # (nr_zlecenia, klient, kod_produktu, ilosc, status_realizacji, data_dostawy, transport_hds)
    ("ZM-2026-101", "Firma Remontowa Krawczyk sp. j.",
     "BP-KLJ-01", 40, "Gotowe do wydania", "2026-12-22", 0),
    ("ZM-2026-102", "EcoBudowa Kowalski", "BP-BLC-01",
     240, "W drodze (HDS)", "2026-12-21", 1),
    ("ZM-2026-103", "Jan Nowak", "BP-GRS-01", 32,
     "Oczekuje na rozładunek", "2026-12-23", 1),
    ("ZM-2026-104", "Studio Wnętrz Forma", "BP-FRB-02", 4,
     "W mieszalniku (NCS S 2005-Y20R)", "2026-12-22", 0),
    ("ZM-2026-105", "Glazurnik Marek Wiśniewski",
     "BP-GRS-02", 18, "Dostarczone", "2026-12-18", 0),
    ("ZM-2026-106", "TechDom Installations",
     "BP-GK-02", 30, "W kompletacji", "2026-12-23", 1),
    ("ZM-2026-107", "Anna Zielińska", "BP-FRB-01",
     3, "Dostarczone", "2026-12-15", 0),
    ("ZM-2026-108", "BudMax s.c.", "BP-KLJ-03", 20,
     "Oczekuje na dostawę z fabryki", "2026-12-28", 0),
]

COMPLAINTS = [
    # (nr_zgloszenia, nr_zlecenia, status, decyzja, data_aktualizacji)
    (
        "REK-2026-011",
        "ZM-2026-105",
        "W weryfikacji",
        "Zgłoszono 3 pęknięte płytki wewnątrz paczki BP-GRS-02. Brakuje zdjęcia etykiety z numerem partii — oczekujemy na dosłanie przez klienta.",
        "2026-12-19",
    ),
    (
        "REK-2026-012",
        "ZM-2026-107",
        "Odrzucona",
        "Farba BP-FRB-01 uległa przemrożeniu w nieogrzewanym garażu klienta (temp. -4°C). Zgodnie z warunkami gwarancji wyłączenie odpowiedzialności.",
        "2026-12-17",
    ),
    (
        "REK-2026-013",
        "ZM-2026-103",
        "Zaakceptowana",
        "Uznano uszkodzenie palety w transporcie (protokół szkody podpisany z kierowcą). Wymiana 2 paczek gresu BP-GRS-01 zaplanowana na 2026-12-23.",
        "2026-12-20",
    ),
    (
        "REK-2026-014",
        "ZM-2026-104",
        "Odrzucona",
        "Prośba o zwrot nieotwartych puszek farby BP-FRB-02 barwionej z mieszalnika na kolor NCS S 2005-Y20R. Brak możliwości zwrotu towaru mieszanego na zamówienie.",
        "2026-12-20",
    ),
]


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS complaints")
    cur.execute("DROP TABLE IF EXISTS orders")
    cur.execute("DROP TABLE IF EXISTS products")

    cur.execute(
        """
        CREATE TABLE products (
            kod_produktu TEXT PRIMARY KEY,
            nazwa TEXT NOT NULL,
            kategoria TEXT NOT NULL,
            jednostka TEXT NOT NULL,
            cena_netto REAL NOT NULL,
            stan_magazynowy INTEGER NOT NULL,
            partia_odcien TEXT NOT NULL,
            czas_wysylki_dni INTEGER NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE orders (
            nr_zlecenia TEXT PRIMARY KEY,
            klient TEXT NOT NULL,
            kod_produktu TEXT NOT NULL,
            ilosc INTEGER NOT NULL,
            status_realizacji TEXT NOT NULL,
            data_dostawy TEXT NOT NULL,
            transport_hds INTEGER NOT NULL,
            FOREIGN KEY (kod_produktu) REFERENCES products (kod_produktu)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE complaints (
            nr_zgloszenia TEXT PRIMARY KEY,
            nr_zlecenia TEXT NOT NULL,
            status TEXT NOT NULL,
            decyzja TEXT NOT NULL,
            data_aktualizacji TEXT NOT NULL,
            FOREIGN KEY (nr_zlecenia) REFERENCES orders (nr_zlecenia)
        )
        """
    )

    cur.executemany(
        """
        INSERT INTO products (
            kod_produktu, nazwa, kategoria, jednostka,
            cena_netto, stan_magazynowy, partia_odcien, czas_wysylki_dni
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        PRODUCTS,
    )

    cur.executemany(
        """
        INSERT INTO orders (
            nr_zlecenia, klient, kod_produktu, ilosc,
            status_realizacji, data_dostawy, transport_hds
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ORDERS,
    )

    cur.executemany(
        """
        INSERT INTO complaints (
            nr_zgloszenia, nr_zlecenia, status, decyzja, data_aktualizacji
        ) VALUES (?, ?, ?, ?, ?)
        """,
        COMPLAINTS,
    )

    conn.commit()
    conn.close()

    print(f"Gotowe — baza zapisana w: {DB_PATH}")
    print(f"  products:   {len(PRODUCTS)} rekordów")
    print(f"  orders:     {len(ORDERS)} rekordów")
    print(f"  complaints: {len(COMPLAINTS)} rekordów")


if __name__ == "__main__":
    main()
