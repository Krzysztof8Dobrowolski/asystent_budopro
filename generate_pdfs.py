from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parent
PDF_DIR = BASE_DIR / "data" / "pdfs"

# Paleta barw BudoPro (grafit + budowlany bursztyn)
COLOR_DARK = colors.HexColor("#1E293B")
COLOR_ACCENT = colors.HexColor("#D97706")
COLOR_LIGHT = colors.HexColor("#F1F5F9")
COLOR_WARN_BG = colors.HexColor("#FEF3C7")
COLOR_BORDER = colors.HexColor("#CBD5E1")
COLOR_MUTED = colors.HexColor("#64748B")


def register_polish_fonts() -> tuple[str, str]:
    """Rejestruje czcionkę TrueType obsługującą polskie znaki (Windows / Linux / macOS)."""
    candidates = [
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        (r"C:\Windows\Fonts\calibri.ttf", r"C:\Windows\Fonts\calibrib.ttf"),
        (r"C:\Windows\Fonts\tahoma.ttf", r"C:\Windows\Fonts\tahomabd.ttf"),
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
        (r"C:\Windows\Fonts\verdana.ttf", r"C:\Windows\Fonts\verdanab.ttf"),
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
        (
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ]
    for regular_path, bold_path in candidates:
        if Path(regular_path).exists() and Path(bold_path).exists():
            pdfmetrics.registerFont(TTFont("BPRegular", regular_path))
            pdfmetrics.registerFont(TTFont("BPBold", bold_path))
            registerFontFamily(
                "BPFont",
                normal="BPRegular",
                bold="BPBold",
                italic="BPRegular",
                boldItalic="BPBold",
            )
            return "BPRegular", "BPBold"
    raise RuntimeError(
        "Nie znaleziono czcionki TrueType z polskimi znakami (np. Arial lub DejaVu Sans)."
    )


def build_styles(font_reg: str, font_bold: str) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "kicker": ParagraphStyle(
            "kicker",
            parent=base["Normal"],
            fontName=font_bold,
            fontSize=8.5,
            leading=11,
            textColor=COLOR_ACCENT,
            spaceAfter=2,
        ),
        "title": ParagraphStyle(
            "title",
            parent=base["Heading1"],
            fontName=font_bold,
            fontSize=19,
            leading=23,
            textColor=COLOR_DARK,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "subtitle",
            parent=base["Normal"],
            fontName=font_reg,
            fontSize=9.5,
            leading=13,
            textColor=COLOR_MUTED,
            spaceAfter=12,
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName=font_bold,
            fontSize=12.5,
            leading=16,
            textColor=COLOR_DARK,
            spaceBefore=12,
            spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName=font_reg,
            fontSize=9.3,
            leading=13.5,
            textColor=colors.HexColor("#111827"),
            spaceAfter=5,
        ),
        "cell": ParagraphStyle(
            "cell",
            parent=base["Normal"],
            fontName=font_reg,
            fontSize=8.2,
            leading=10.5,
            textColor=colors.HexColor("#111827"),
        ),
        "cell_bold": ParagraphStyle(
            "cell_bold",
            parent=base["Normal"],
            fontName=font_bold,
            fontSize=8.2,
            leading=10.5,
            textColor=colors.white,
        ),
        "note": ParagraphStyle(
            "note",
            parent=base["Normal"],
            fontName=font_reg,
            fontSize=8.8,
            leading=12.5,
            textColor=COLOR_DARK,
        ),
    }


def make_table(rows: list[list[str]], col_widths: list[float], st: dict) -> Table:
    data = []
    for r_idx, row in enumerate(rows):
        style_use = st["cell_bold"] if r_idx == 0 else st["cell"]
        data.append([Paragraph(cell, style_use) for cell in row])

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), COLOR_DARK),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                 [colors.white, COLOR_LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.5, COLOR_BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tbl


def make_callout(text: str, st: dict) -> Table:
    tbl = Table([[Paragraph(text, st["note"])]], colWidths=[17.6 * cm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COLOR_WARN_BG),
                ("LINEBEFORE", (0, 0), (0, -1), 3, COLOR_ACCENT),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return tbl


def draw_chrome(canvas, doc, doc_filename: str, font_reg: str, font_bold: str) -> None:
    canvas.saveState()
    width, height = A4

    # Górny pasek dekoracyjny
    canvas.setFillColor(COLOR_ACCENT)
    canvas.rect(0, height - 0.35 * cm, width, 0.35 * cm, fill=1, stroke=0)

    # Stopka z nazwą pliku i numerem strony
    canvas.setStrokeColor(COLOR_BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(1.7 * cm, 1.35 * cm, width - 1.7 * cm, 1.35 * cm)

    canvas.setFont(font_bold, 7.8)
    canvas.setFillColor(COLOR_DARK)
    canvas.drawString(1.7 * cm, 0.9 * cm,
                      "Skład Budowlany BudoPro sp. z o.o. (dokument pokazowy)")

    canvas.setFont(font_reg, 7.8)
    canvas.setFillColor(COLOR_MUTED)
    canvas.drawRightString(
        width - 1.7 * cm,
        0.9 * cm,
        f"{doc_filename}  |  Strona {doc.page}",
    )
    canvas.restoreState()


def build_pdf(filename: str, story: list, font_reg: str, font_bold: str) -> None:
    out_path = PDF_DIR / filename
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=1.7 * cm,
        rightMargin=1.7 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.9 * cm,
        title=filename,
    )
    def on_page(c, d): return draw_chrome(c, d, filename, font_reg, font_bold)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"Utworzono: {out_path}")


def generate_catalog(st: dict, font_reg: str, font_bold: str) -> None:
    story = [
        Paragraph("KATALOG PRODUKTÓW 2026 — SKŁAD BUDOWLANY BUDOPRO",
                  st["kicker"]),
        Paragraph(
            "Asortyment farb, chemii budowlanej, płytek i materiałów murarskich", st["title"]),
        Paragraph(
            "Skład Budowlany BudoPro sp. z o.o. | ul. Magazynowa 18, 02-800 Warszawa | "
            "biuro@budopro-sklad.example | tel. +48 22 000 00 00 | Obowiązuje od: 01.01.2026",
            st["subtitle"],
        ),
        Paragraph("1. Farby i grunty", st["h2"]),
        make_table(
            [
                ["Kod SKU", "Nazwa produktu", "Jednostka",
                    "Orientacyjna wydajność", "Uwagi"],
                [
                    "BP-FRB-01",
                    "Farba lateksowa wewnętrzna BudoMat Biała",
                    "wiadro 10 L",
                    "ok. 12–14 m²/L (1 warstwa)",
                    "Matowa, do ścian i sufitów, gotowy kolor biały.",
                ],
                [
                    "BP-FRB-02",
                    "Farba ceramiczna plamoodporna BudoClean Baza C (mieszalnik)",
                    "puszka 2,5 L",
                    "ok. 14 m²/L (1 warstwa)",
                    "Barwiona na zamówienie (paleta NCS/RAL) — brak zwrotu.",
                ],
                [
                    "BP-FRB-03",
                    "Farba elewacyjna silikonowa BudoFasada",
                    "wiadro 10 L",
                    "ok. 6–8 m²/L (1 warstwa)",
                    "Hydrofobowa, paroprzepuszczalna, na zewnątrz.",
                ],
                [
                    "BP-GRN-01",
                    "Grunt głęboko penetrujący BudoGrunt Pro",
                    "kanister 5 L",
                    "ok. 10–12 m²/L (zależnie od chłonności)",
                    "Wzmacnia tynki, wylewki i płyty g-k przed klejeniem lub malowaniem.",
                ],
            ],
            [2.3 * cm, 4.9 * cm, 2.2 * cm, 3.8 * cm, 4.4 * cm],
            st,
        ),
        Paragraph("2. Kleje do płytek, fugi i hydroizolacja", st["h2"]),
        make_table(
            [
                ["Kod SKU", "Nazwa produktu", "Jednostka",
                    "Zużycie orientacyjne", "Przeznaczenie"],
                [
                    "BP-KLJ-01",
                    "Klej cementowy BudoFlex C2TE S1",
                    "worek 25 kg",
                    "ok. 3,0–4,5 kg/m² (paca 8–10 mm)",
                    "Gres, tarasy, balkony, ogrzewanie podłogowe, łazienki.",
                ],
                [
                    "BP-KLJ-02",
                    "Klej standardowy BudoFix C1T",
                    "worek 25 kg",
                    "ok. 2,5–3,5 kg/m² (paca 6–8 mm)",
                    "Wyłącznie glazura i małe płytki ścienne wewnątrz (bez ogrzewania).",
                ],
                [
                    "BP-KLJ-03",
                    "Klej żelowy odkształcalny BudoGel S2",
                    "worek 25 kg",
                    "ok. 3,5–5,0 kg/m²",
                    "Wielki format (powyżej 80x80 cm), płyty OSB, baseny, tarasy słoneczne.",
                ],
                [
                    "BP-FUG-01",
                    "Fuga cementowa elastyczna BudoFuga Szary Antracyt",
                    "wiaderko 2 kg",
                    "ok. 0,3–0,6 kg/m² (zależnie od formatu)",
                    "Spoiny 1–10 mm wewnątrz i na zewnątrz.",
                ],
                [
                    "BP-FUG-02",
                    "Fuga epoksydowa dwuskładnikowa BudoEpoxy",
                    "zestaw 3 kg",
                    "ok. 0,4–0,8 kg/m²",
                    "Strefy mokre, prysznice walk-in, blaty, odporna na chemię.",
                ],
                [
                    "BP-HYD-01",
                    "Folia w płynie hydroizolacyjna BudoSeal",
                    "wiadro 4,5 kg",
                    "ok. 1,2–1,5 kg/m² (łącznie dla 2 warstw)",
                    "Hydroizolacja podpłytkowa łazienek i pralni (wewnątrz).",
                ],
            ],
            [2.3 * cm, 4.9 * cm, 2.2 * cm, 3.8 * cm, 4.4 * cm],
            st,
        ),
        Spacer(1, 0.35 * cm),
        make_callout(
            "<b>Ważne (ceny i stany magazynowe):</b> Katalog nie zawiera sztywnych cen sprzedaży — "
            "aktualna cena hurtowa netto, numer partii/kalibru oraz bieżąca liczba sztuk na magazynie "
            "zawsze sprawdzane są bezpośrednio w lokalnym systemie magazynowym BudoPro (SQLite).",
            st,
        ),
        PageBreak(),
        Paragraph("KATALOG PRODUKTÓW 2026 — CZĘŚĆ 2", st["kicker"]),
        Paragraph(
            "Płytki ceramiczne, sucha zabudowa i materiały murarskie", st["title"]),
        Paragraph(
            "Strona 2 — dane logistyczne, wydajność i zasady rezerwacji towaru.", st["subtitle"]),
        Paragraph("3. Płytki ceramiczne i gres", st["h2"]),
        make_table(
            [
                ["Kod SKU", "Nazwa produktu", "Jednostka",
                    "Parametry i klasa", "Zalecany zapas"],
                [
                    "BP-GRS-01",
                    "Gres szkliwiony Beton Szary 60x60 cm",
                    "paczka 1,44 m² (4 szt.)",
                    "Mrozoodporny, PEI 4, antypoślizgowość R10, podłogi i tarasy.",
                    "+10% prosto / +15% po przekątnej",
                ],
                [
                    "BP-GRS-02",
                    "Gres drewnopodobny Dąb Naturalny 20x120 cm",
                    "paczka 1,20 m² (5 szt.)",
                    "Mrozoodporny, PEI 4, R10, do salonu, kuchni i na ogrzewanie.",
                    "+10% prosto / +15% cegiełka/jodełka",
                ],
                [
                    "BP-GLZ-01",
                    "Glazura ścienna Biel Mat rektyfikowana 30x60 cm",
                    "paczka 1,44 m² (8 szt.)",
                    "Wyłącznie na ściany wewnątrz (NIE jest mrozoodporna!).",
                    "+10% na docinki i otwory",
                ],
            ],
            [2.3 * cm, 4.9 * cm, 2.8 * cm, 4.5 * cm, 3.1 * cm],
            st,
        ),
        Paragraph("4. Sucha zabudowa i murarstwo", st["h2"]),
        make_table(
            [
                ["Kod SKU", "Nazwa produktu", "Jednostka",
                    "Wymiary / paleta", "Zastosowanie"],
                [
                    "BP-GK-01",
                    "Płyta gipsowo-kartonowa standard GKB 12,5 mm",
                    "sztuka (3,12 m²)",
                    "1200 x 2600 mm; 50 szt. na palecie.",
                    "Ścianki działowe, sufity podwieszane w suchych pokojach.",
                ],
                [
                    "BP-GK-02",
                    "Płyta gipsowo-kartonowa wodoodporna GKBI (zielona) 12,5 mm",
                    "sztuka (3,12 m²)",
                    "1200 x 2600 mm; 50 szt. na palecie.",
                    "Łazienki, kuchnie, pomieszczenia o okresowo podwyższonej wilgotności.",
                ],
                [
                    "BP-BLC-01",
                    "Bloczek betonu komórkowego kl. 500",
                    "sztuka",
                    "24 x 24 x 59 cm; 48 szt./paleta; 6,8 szt./m² ściany.",
                    "Ściany nośne i działowe; zalecany rozładunek transportem HDS.",
                ],
            ],
            [2.3 * cm, 4.9 * cm, 2.6 * cm, 3.8 * cm, 4.0 * cm],
            st,
        ),
        Paragraph("5. Godziny pracy składu i rezerwacje towaru", st["h2"]),
        Paragraph(
            "• <b>Odbiór osobisty i magazyn:</b> poniedziałek–piątek 07:00–17:00, sobota 08:00–13:00 "
            "(niedziela nieczynne). Przyjazd samochodem ciężarowym prosimy zgłaszać do godz. 15:00.",
            st["body"],
        ),
        Paragraph(
            "• <b>Rezerwacja telefoniczna lub mailowa:</b> towar dostępny na stanie można bezpłatnie "
            "zarezerwować na <b>48 godzin</b>. Po tym czasie rezerwacja wygasa automatycznie.",
            st["body"],
        ),
        Paragraph(
            "• <b>Zamówienia towarów z brakiem magazynowym:</b> pozycje o stanie 0 (np. czasowy brak "
            "kleju BP-KLJ-03) sprowadzamy z magazynu producenta zazwyczaj w ciągu 5 dni roboczych "
            "po potwierdzeniu zaliczki 30%.",
            st["body"],
        ),
        Paragraph(
            "• <b>Sprzedaż płytek:</b> płytki ceramiczne i gres sprzedajemy wyłącznie na pełne paczki. "
            "Nie rozkompletowujemy kartonów na pojedyncze sztuki.",
            st["body"],
        ),
        Spacer(1, 0.3 * cm),
        make_callout(
            "<b>Jak liczyć liczbę paczek gresu?</b> Powierzchnię pomieszczenia w m² należy pomnożyć "
            "przez 1,10 (układ prosty) lub 1,15 (układ po przekątnej / duży format), podzielić przez "
            "metraż jednej paczki (np. 1,44 m² dla BP-GRS-01) i zawsze <b>zaokrąglić w górę do pełnej paczki</b>.",
            st,
        ),
    ]
    build_pdf("katalog_produktow_2026.pdf", story, font_reg, font_bold)


def generate_technical_sheets(st: dict, font_reg: str, font_bold: str) -> None:
    story = [
        Paragraph("KARTY TECHNICZNE CHEMII I PŁYTEK — BUDOPRO", st["kicker"]),
        Paragraph("Parametry aplikacji: kleje, fugi i hydroizolacja",
                  st["title"]),
        Paragraph(
            "Skrót kart technicznych producentów dla obsługi zapytań ofertowych i technicznych. "
            "Wersja: 2026.1.",
            st["subtitle"],
        ),
        Paragraph(
            "1. Porównanie klejów do płytek (BP-KLJ-01, BP-KLJ-02, BP-KLJ-03)", st["h2"]),
        make_table(
            [
                ["Parametr", "BP-KLJ-01 (BudoFlex C2TE S1)",
                 "BP-KLJ-02 (BudoFix C1T)", "BP-KLJ-03 (BudoGel S2)"],
                ["Klasa wg EN 12004", "C2TE S1 (odkształcalny)",
                 "C1T (normalny)", "C2TE S2 (wysoko odkształcalny)"],
                ["Ogrzewanie podłogowe", "TAK — zalecany",
                    "NIE — zakaz stosowania", "TAK — w tym ogrzewanie elektryczne"],
                ["Tarasy i balkony (zewnątrz)", "TAK — mrozoodporny",
                 "NIE — tylko wewnątrz", "TAK — ekspozycja na słońce i mróz"],
                ["Maks. format płytki", "do 80x80 cm (gres, klinkier)",
                 "do 30x60 cm (glazura ścienna)", "powyżej 80x80 cm i spieki kwarcowe"],
                ["Grubość warstwy", "2–10 mm", "2–6 mm", "2–15 mm"],
                ["Czas otwarty / korygowania", "30 min / 15 min",
                    "20 min / 10 min", "30 min / 20 min"],
                ["Ruch pieszy i fugowanie",
                    "po 24 godzinach (w +20°C)", "po 24 godzinach (w +20°C)", "po 16–24 godzinach (w +20°C)"],
                ["Temperatura aplikacji", "+5°C do +25°C",
                    "+5°C do +25°C", "+5°C do +30°C"],
            ],
            [4.1 * cm, 4.5 * cm, 4.5 * cm, 4.5 * cm],
            st,
        ),
        Spacer(1, 0.25 * cm),
        make_callout(
            "<b>Częste pytanie klientów:</b> Czy klej <b>BP-KLJ-02 (C1T)</b> nadaje się na taras lub "
            "pod ogrzewanie podłogowe? <b>Nie.</b> Jest przeznaczony wyłącznie do małych płytek ściennych "
            "wewnątrz suchych lub standardowych pomieszczeń. Na ogrzewanie podłogowe, na taras i do gresu "
            "należy stosować co najmniej <b>BP-KLJ-01 (C2TE S1)</b>, a dla płyt powyżej 80x80 cm — <b>BP-KLJ-03 (S2)</b>.",
            st,
        ),
        Paragraph("2. Fugi i hydroizolacja podpłytkowa", st["h2"]),
        make_table(
            [
                ["Kod SKU", "Zakres spoiny / warstw",
                    "Czas schnięcia / wiązania", "Wymogi i ograniczenia"],
                [
                    "BP-FUG-01 (BudoFuga)",
                    "Szerokość spoiny 1–10 mm.",
                    "Ruch pieszy po 24 h; pełne obciążenie wodą po 7 dniach.",
                    "Do gresu i glazury wewnątrz i na zewnątrz. Chronić przed deszczem przez 24 h. Temperatura pracy: +5°C do +25°C.",
                ],
                [
                    "BP-FUG-02 (BudoEpoxy)",
                    "Szerokość spoiny 1–10 mm; odporność chemiczna i na plamy.",
                    "Zmywanie gąbką do 45 min; ruch pieszy po 24 h; odporność chemiczna po 7 dniach.",
                    "Wymaga dokładnego wymieszania składnika A i B w stosunku podanym na wiadrze. Temperatura aplikacji: +12°C do +25°C.",
                ],
                [
                    "BP-HYD-01 (BudoSeal)",
                    "Minimum 2 warstwy nakładane krzyżowo (łącznie grubość min. 1 mm).",
                    "1. warstwa: ok. 2 h; 2. warstwa: ok. 3–4 h; klejenie płytek po 4–6 h od 2. warstwy.",
                    "Stosować w łazienkach i pralniach pod płytki (taśmy uszczelniające w narożnikach). NIE stosować na tarasach odkrytych.",
                ],
            ],
            [3.2 * cm, 3.8 * cm, 4.4 * cm, 6.2 * cm],
            st,
        ),
        PageBreak(),
        Paragraph("KARTY TECHNICZNE CHEMII I PŁYTEK — CZĘŚĆ 2", st["kicker"]),
        Paragraph("Parametry farb, gruntów oraz ceramiki", st["title"]),
        Paragraph(
            "Strona 2 — czasy schnięcia, przechowywanie i warunki montażu.", st["subtitle"]),
        Paragraph(
            "3. Farby i grunty (BP-FRB-01, BP-FRB-02, BP-FRB-03, BP-GRN-01)", st["h2"]),
        make_table(
            [
                ["Kod SKU", "Klasa odporności / typ",
                    "Schnięcie (2. warstwa)", "Warunki malowania i uwagi"],
                [
                    "BP-FRB-01 (BudoMat)",
                    "Klasa 2 szorowania na mokro (EN 13300), wykończenie matowe.",
                    "Sucha w dotyku: 1 h; kolejna warstwa: po 2–3 h.",
                    "Temperatura +5°C do +25°C, wilgotność powietrza poniżej 80%. Zalecane 2 warstwy na zagruntowane podłoże.",
                ],
                [
                    "BP-FRB-02 (BudoClean)",
                    "Klasa 1 szorowania na mokro (EN 13300), powłoka ceramiczna plamoodporna.",
                    "Kolejna warstwa: po 2–4 h; pełna odporność na zmywanie po 28 dniach.",
                    "Przeznaczona do kuchni, korytarzy i pokoi dziecięcych. Temperatura +10°C do +25°C.",
                ],
                [
                    "BP-FRB-03 (BudoFasada)",
                    "Farba elewacyjna silikonowa, wysoka paroprzepuszczalność.",
                    "Kolejna warstwa: po 4–6 h (temp. +20°C); odporność na deszcz po 24 h.",
                    "Nie malować w pełnym słońcu, przy silnym wietrze ani poniżej +5°C w nocy (ryzyko wymywania).",
                ],
                [
                    "BP-GRN-01 (BudoGrunt Pro)",
                    "Emulsja akrylowa drobnocząsteczkowa, bezrozpuszczalnikowa.",
                    "Schnięcie ok. 2–4 h przed malowaniem lub klejeniem płytek.",
                    "Gotowy do użycia — nie rozcieńczać wodą! Chronić przed mrozem.",
                ],
            ],
            [3.2 * cm, 4.3 * cm, 3.8 * cm, 6.3 * cm],
            st,
        ),
        Spacer(1, 0.2 * cm),
        Paragraph(
            "<b>Przechowywanie farb i gruntów:</b> Wszystkie wodorozcieńczalne farby, grunty oraz "
            "folię w płynie BP-HYD-01 należy przechowywać wyłącznie w szczelnie zamkniętych "
            "opakowaniach w temperaturze <b>od +5°C do +30°C</b>. Zamarznięcie produktu (nawet "
            "krótkotrwałe poniżej 0°C) nieodwracalnie niszczy dyspersję polimerową — farba nie nadaje "
            "się do użytku i traci gwarancję.",
            st["body"],
        ),
        Paragraph("4. Parametry płytek gresowych i glazury", st["h2"]),
        make_table(
            [
                ["Kod SKU", "Nasiąkliwość (E)", "Klasa PEI / R",
                 "Mrozoodporność", "Zastosowanie"],
                [
                    "BP-GRS-01 (Beton Szary 60x60)",
                    "≤ 0,5% (grupa BIa)",
                    "PEI 4 / R10",
                    "TAK",
                    "Wewnątrz i zewnątrz: salon, korytarz, kuchnia, taras, balkon.",
                ],
                [
                    "BP-GRS-02 (Dąb Naturalny 20x120)",
                    "≤ 0,5% (grupa BIa)",
                    "PEI 4 / R10",
                    "TAK",
                    "Wewnątrz i zewnątrz; przy układaniu w cegiełkę maks. przesunięcie 1/3 długości!",
                ],
                [
                    "BP-GLZ-01 (Biel Mat 30x60)",
                    "powyżej 10% (grupa BIII)",
                    "Nie dotyczy (ściana) / bez R",
                    "NIE",
                    "Wyłącznie ściany wewnętrzne (łazienka, kuchnia). Zakaz układania na podłodze i na zewnątrz.",
                ],
            ],
            [4.0 * cm, 2.8 * cm, 2.6 * cm, 2.4 * cm, 5.8 * cm],
            st,
        ),
        Spacer(1, 0.25 * cm),
        make_callout(
            "<b>Wskazówka montażowa dla gresu drewnopodobnego (BP-GRS-02):</b> Ze względu na wydłużony "
            "format 20x120 cm producent wymaga przesunięcia spoin maksymalnie o <b>1/3 długości płytki</b> "
            "(nie układać na zakładkę 1/2 długości), stosowania systemu poziomowania oraz kleju klasy C2TE S1 (BP-KLJ-01).",
            st,
        ),
    ]
    build_pdf("karty_techniczne_chemii.pdf", story, font_reg, font_bold)


def generate_warranty(st: dict, font_reg: str, font_bold: str) -> None:
    story = [
        Paragraph("WARUNKI GWARANCJI I REKLAMACJI — BUDOPRO", st["kicker"]),
        Paragraph(
            "Procedura zgłaszania uszkodzeń, braków i wad jakościowych", st["title"]),
        Paragraph(
            "Dokument obowiązuje klientów indywidualnych oraz firmy budowlane kupujące w składzie BudoPro. "
            "Dział reklamacji: reklamacje@budopro-sklad.example.",
            st["subtitle"],
        ),
        Paragraph("1. Uszkodzenia transportowe i braki w dostawie", st["h2"]),
        Paragraph(
            "• <b>Kontrola widocznych uszkodzeń (przy odbiorze):</b> W momencie rozładunku klient "
            "zobowiązany jest obejrzeć paletę z zewnątrz (rozerwana folia stretch, zgnieciony narożnik, "
            "mokre worki). Wszelkie zastrzeżenia należy wpisać na <b>protokole szkody</b> lub liście "
            "przewozowym WZ/CMR w obecności kierowcy i uzyskać jego czytelny podpis.",
            st["body"],
        ),
        Paragraph(
            "• <b>Uszkodzenia ukryte (np. pęknięte płytki wewnątrz nienaruszonej paczki):</b> "
            "Zgłoszenie należy wysłać e-mailem w ciągu <b>48 godzin od daty dostawy</b>. Brak zgłoszenia "
            "w tym terminie może utrudnić dochodzenie odszkodowania od przewoźnika.",
            st["body"],
        ),
        Paragraph("2. Dokumenty wymagane do przyjęcia reklamacji", st["h2"]),
        make_table(
            [
                ["Element zgłoszenia", "Co dokładnie należy przesłać",
                    "Dlaczego jest wymagany"],
                [
                    "Numer dokumentu",
                    "Numer zamówienia (np. ZM-2026-103) oraz kopia/zdjęcie faktury lub paragonu.",
                    "Potwierdza datę zakupu i uprawnienia do reklamacji.",
                ],
                [
                    "Zdjęcie całej palety",
                    "Wyraźne zdjęcie przed całkowitym rozpakowaniem folii i taśm.",
                    "Pozwala ocenić, czy towar uległ uszkodzeniu w transporcie.",
                ],
                [
                    "Zdjęcie etykiety partii",
                    "Zbliżenie na nadruk boczny kartonu (kaliber, odcień/ton, data produkcji).",
                    "Niezbędne do weryfikacji różnic odcieni i zidentyfikowania serii u producenta.",
                ],
                [
                    "Zdjęcie uszkodzeń",
                    "Zbliżenie uszkodzonych płytek, worków lub wiader (wszystkie reklamowane sztuki w jednym kadrze).",
                    "Pozwala dokładnie policzyć sztuki do wymiany lub korekty.",
                ],
                [
                    "Protokół szkody",
                    "Skan lub zdjęcie dokumentu WZ/CMR podpisanego przez kierowcę (dla szkód jawnych).",
                    "Warunek priorytetowej wymiany w ciągu 3 dni roboczych.",
                ],
            ],
            [3.5 * cm, 7.6 * cm, 6.5 * cm],
            st,
        ),
        Paragraph("3. Terminy rozpatrzenia zgłoszeń", st["h2"]),
        Paragraph(
            "• <b>Szkody transportowe z kompletem zdjęć i protokołem:</b> priorytetowa decyzja i plan "
            "wymiany w ciągu <b>3 dni roboczych</b>.",
            st["body"],
        ),
        Paragraph(
            "• <b>Pozostałe reklamacje jakościowe (w tym przekazywane do producenta):</b> odpowiedź "
            "w terminie do <b>14 dni kalendarzowych</b> od dnia otrzymania kompletnego zgłoszenia.",
            st["body"],
        ),
        Spacer(1, 0.25 * cm),
        make_callout(
            "<b>Ważne:</b> Jeśli w zgłoszeniu brakuje zdjęcia etykiety z numerem partii/kalibru lub "
            "protokołu szkody, reklamacja otrzymuje status <b>„W weryfikacji”</b> do czasu uzupełnienia "
            "braków przez klienta. BudoPro nie wymaga odsyłania potłuczonych płytek kurierem przed "
            "wydaniem decyzji.",
            st,
        ),
        PageBreak(),
        Paragraph("WARUNKI GWARANCJI I REKLAMACJI — CZĘŚĆ 2", st["kicker"]),
        Paragraph(
            "Różnice odcieni, terminy ważności i wyłączenia gwarancji", st["title"]),
        Paragraph(
            "Strona 2 — najczęstsze przyczyny odrzucenia reklamacji i jak ich uniknąć.", st["subtitle"]),
        Paragraph("4. Różnice odcieni (tonacji) i kalibrów płytek", st["h2"]),
        Paragraph(
            "• Płytki ceramiczne i gres są wypalane w piecach w wysokich temperaturach, dlatego "
            "poszczególne partie produkcyjne mogą się nieznacznie różnić odcieniem (tonem) oraz "
            "wymiarem produkcyjnym (kalibrem — różnica rzędu 1–2 mm).",
            st["body"],
        ),
        Paragraph(
            "• Przy domawianiu dodatkowych paczek z innej partii niż pierwotne zamówienie "
            "<b>różnice odcieni lub kalibru nie stanowią wady towaru</b> i nie podlegają reklamacji.",
            st["body"],
        ),
        Paragraph(
            "• <b>Obowiązek sprawdzenia przed montażem:</b> Wykonawca lub klient musi przed klejeniem "
            "sprawdzić zgodność nadruków partii na wszystkich paczkach oraz obejrzeć rozłożone płytki "
            "w dobrym oświetleniu. <b>Płytki już przyklejone, zafugowane lub docięte nie podlegają "
            "reklamacji z tytułu widocznych różnic odcieni, rys, odprysków ani krzywizny.</b>",
            st["body"],
        ),
        Paragraph("5. Okresy przydatności i wyłączenia gwarancji", st["h2"]),
        make_table(
            [
                ["Grupa produktów",
                    "Okres przydatności (zamknięte opakowanie)", "Typowe wyłączenia gwarancji"],
                [
                    "Kleje i fugi cementowe (BP-KLJ-*, BP-FUG-01)",
                    "12 miesięcy od daty produkcji nadrukowanej na worku/wiadrze.",
                    "Przechowywanie w wilgoci (zbrylenie), przekroczenie daty ważności, dodanie za dużej ilości wody, użycie BP-KLJ-02 na tarasie lub ogrzewaniu.",
                ],
                [
                    "Fuga epoksydowa (BP-FUG-02)",
                    "24 miesiące od daty produkcji.",
                    "Złe proporcje mieszania składników A i B, zbyt późne zmywanie (zaschnięcie żywicy na gresie).",
                ],
                [
                    "Farby, grunty i hydroizolacja (BP-FRB-*, BP-GRN-01, BP-HYD-01)",
                    "24 miesiące od daty produkcji (temp. składowania od +5°C do +30°C).",
                    "<b>Przemrożenie poniżej +5°C</b> (np. w nieogrzewanym garażu lub aucie w nocy), malowanie bez gruntu lub na mokrym tynku, mieszanie niejednolitych partii bez wcześniejszego wymieszania.",
                ],
                [
                    "Płyty g-k i bloczki (BP-GK-*, BP-BLC-01)",
                    "Bez ograniczenia przy suchym składowaniu na płasko.",
                    "Zawilgocenie na niezadaszonej budowie, składowanie płyt g-k pionowo (odkształcenia), uszkodzenia mechaniczne po wydaniu z magazynu.",
                ],
            ],
            [4.2 * cm, 4.4 * cm, 9.0 * cm],
            st,
        ),
        Paragraph("6. Rękojmia a uszkodzenia po stronie klienta", st["h2"]),
        Paragraph(
            "Reklamacje wynikające z błędów wykonawczych, niezastosowania się do kart technicznych "
            "lub przechowywania materiałów w temperaturze ujemnej zostają rozpatrzone odmownie. "
            "W przypadku wątpliwości technologicznych klient może bezpłatnie skonsultować dobór "
            "chemii z naszym działem technicznym przed rozpoczęciem prac.",
            st["body"],
        ),
        Spacer(1, 0.25 * cm),
        make_callout(
            "<b>Wskazówka zimowa:</b> W sezonie jesienno-zimowym farby, grunty i fugi w płynie "
            "należy wnieść bezpośrednio do ogrzewanego pomieszczenia (+15°C do +22°C). Zostawienie "
            "wiader w nieogrzewanym garażu lub bagażniku na noc przy przymrozku skutkuje utratą gwarancji.",
            st,
        ),
    ]
    build_pdf("warunki_gwarancji_i_reklamacji.pdf", story, font_reg, font_bold)


def generate_delivery_returns(st: dict, font_reg: str, font_bold: str) -> None:
    story = [
        Paragraph("DOSTAWY, PALETY I ZWROTY — BUDOPRO", st["kicker"]),
        Paragraph(
            "Zasady transportu, rozładunku HDS i kaucji za palety", st["title"]),
        Paragraph(
            "Warunki logistyczne i handlowe dla zamówień ze Składu Budowlanego BudoPro. Obowiązuje od: 01.01.2026.",
            st["subtitle"],
        ),
        Paragraph("1. Strefy dostaw i cennik transportu (netto)", st["h2"]),
        make_table(
            [
                ["Rodzaj transportu",
                    "Strefa 1 (do 15 km)", "Strefa 2 (15–40 km)", "Uwagi i ładowność"],
                [
                    "Dostawa standardowa (bus do 3,5 t, bez HDS)",
                    "120 zł netto",
                    "220 zł netto",
                    "Rozładunek po stronie odbiorcy (lub do krawędzi paki). Powyżej 40 km wycena indywidualna.",
                ],
                [
                    "Transport z dźwigiem HDS (palety powyżej 800 kg / bloczki BP-BLC-01)",
                    "dopłata +180 zł netto (razem 300 zł netto)",
                    "dopłata +290 zł netto (razem 510 zł netto)",
                    "Wymagany utwardzony dojazd dla ciężarówki 18 t i brak niskich linii energetycznych nad miejscem zrzutu.",
                ],
                [
                    "Próg darmowej dostawy",
                    "<b>od 4 500 zł netto</b> (dostawa standardowa gratis)",
                    "indywidualnie (powyżej 9 000 zł netto)",
                    "Promocja <b>nie obejmuje usługi HDS</b>, chyba że wartość zamówienia przekroczy 12 000 zł netto.",
                ],
            ],
            [4.5 * cm, 3.6 * cm, 3.7 * cm, 5.8 * cm],
            st,
        ),
        Paragraph("2. Czas realizacji i okna dostawy", st["h2"]),
        Paragraph(
            "• <b>Towary dostępne na magazynie (stan większy od 0):</b> wysyłka standardowa "
            "w <b>1–2 dni robocze</b> od potwierdzenia zamówienia; transport HDS w <b>2–3 dni robocze</b>.",
            st["body"],
        ),
        Paragraph(
            "• <b>Okna czasowe:</b> dostarczamy w dwóch przedziałach: porannym (07:30–12:00) oraz "
            "popołudniowym (12:00–16:30). Kierowca kontaktuje się telefonicznie ok. 30 minut przed przyjazdem.",
            st["body"],
        ),
        Paragraph(
            "• <b>Nieobecność na budowie:</b> ponowny kurs spowodowany nieobecnością osoby uprawnionej "
            "do odbioru lub brakiem przejazdu dla auta HDS jest płatny według stawki podstawowej danej strefy.",
            st["body"],
        ),
        Paragraph("3. Palety zwrotne EUR i kaucja", st["h2"]),
        Paragraph(
            "• Wszystkie palety zwrotne EUR wydawane z towarem podlegają kaucji w wysokości "
            "<b>70 zł brutto za sztukę</b> (wykazanej jako osobna pozycja na dokumencie WZ / fakturze).",
            st["body"],
        ),
        Paragraph(
            "• <b>Zwrot kaucji:</b> pełny zwrot 70 zł brutto/szt. przysługuje w ciągu <b>30 dni "
            "kalendarzowych</b> od zakupu po dostarczeniu palety nieuszkodzonej (bez pękniętych desek "
            "i klocków, sucha) razem z oryginałem dokumentu zakupu lub WZ.",
            st["body"],
        ),
        Spacer(1, 0.2 * cm),
        make_callout(
            "<b>Kiedy wybrać transport HDS?</b> Transport z dźwigiem HDS jest zalecany zawsze dla "
            "zamówień bloczków <b>BP-BLC-01</b> (powyżej 1 palety / 48 szt.), dużych partii płyt g-k "
            "oraz dostaw gresu lub klejów przekraczających łączną wagę <b>800 kg</b>.",
            st,
        ),
        PageBreak(),
        Paragraph("DOSTAWY, PALETY I ZWROTY — CZĘŚĆ 2", st["kicker"]),
        Paragraph(
            "Zasady zwrotu towarów i pozycje wyłączone ze zwrotu", st["title"]),
        Paragraph(
            "Strona 2 — terminy, opłaty manipulacyjne oraz zasada dotycząca mieszalnika farb.", st["subtitle"]),
        Paragraph("4. Warunki zwrotu pełnowartościowych materiałów", st["h2"]),
        make_table(
            [
                ["Termin od daty zakupu", "Czy zwrot jest możliwy?",
                    "Opłata manipulacyjna", "Wymagany stan towaru"],
                [
                    "Do 14 dni kalendarzowych",
                    "TAK (z wyjątkiem towarów z sekcji 5)",
                    "<b>0 zł (bez opłaty)</b>",
                    "Oryginalne, nieotwarte i czyste opakowanie, pełne paczki płytek z bieżącej partii, paragon lub faktura.",
                ],
                [
                    "Od 15. do 30. dnia kalendarzowego",
                    "Warunkowo — wymagana zgoda kierownika magazynu",
                    "10% wartości zwracanego towaru",
                    "Wyłącznie bieżące partie magazynowe w fabrycznym stanie, bez śladów wilgoci i uszkodzeń.",
                ],
                [
                    "Powyżej 30 dni kalendarzowych",
                    "NIE",
                    "Nie dotyczy",
                    "Skład nie przyjmuje zwrotów starszych niż 30 dni od daty zakupu.",
                ],
            ],
            [3.6 * cm, 4.0 * cm, 3.2 * cm, 6.8 * cm],
            st,
        ),
        Paragraph(
            "5. Towary WYŁĄCZONE ze zwrotu (brak możliwości oddania)", st["h2"]),
        Paragraph(
            "<b>1. Farby i tynki barwione na zamówienie z mieszalnika (np. BP-FRB-02):</b> "
            "Produkty przygotowane pod indywidualny kod koloru (np. z palety NCS lub RAL) są "
            "towarem nieprefabrykowanym — <b>nie podlegają zwrotowi ani wymianie</b>, nawet jeśli "
            "puszka lub wiadro pozostaje fabrycznie zamknięte i nieotwarte.",
            st["body"],
        ),
        Paragraph(
            "<b>2. Otwarte opakowania i pojedyncze sztuki:</b> nie przyjmujemy zwrotów otwartych "
            "worków kleju/fugi, napoczętych wiader farb bazowych ani rozkompletowanych paczek płytek.",
            st["body"],
        ),
        Paragraph(
            "<b>3. Towary sprowadzane na specjalne zamówienie:</b> pozycje niestandardowe spoza "
            "katalogu (np. dedykowane formaty płytek, duże zamówienia BP-KLJ-03 ściągane pod klienta).",
            st["body"],
        ),
        Paragraph(
            "<b>4. Produkty o krótkim terminie ważności:</b> chemia budowlana, której do końca "
            "terminu przydatności pozostało mniej niż 30 dni.",
            st["body"],
        ),
        Paragraph(
            "<b>5. Płyty g-k przycięte na wymiar lub zawilgocone:</b> dotyczy to także materiałów "
            "noszących ślady składowania na zewnątrz bez przykrycia.",
            st["body"],
        ),
        Paragraph("6. Forma zwrotu środków", st["h2"]),
        Paragraph(
            "Zwrot pieniędzy realizujemy w takiej samej formie, w jakiej dokonano płatności "
            "(gotówka lub przelew na rachunek z faktury korygującej) w terminie do <b>5 dni roboczych</b> "
            "od pozytywnej weryfikacji towaru na magazynie. Koszt transportu powrotnego pokrywa klient.",
            st["body"],
        ),
        Spacer(1, 0.25 * cm),
        make_callout(
            "<b>Przypomnienie przed mieszalnikiem:</b> Przed zabarwieniem farby <b>BP-FRB-02</b> "
            "zalecamy zakup małego testera lub weryfikację wzornika NCS w świetle dziennym w docelowym "
            "pomieszczeniu, ponieważ po wymieszaniu produktu zwrot nie jest możliwy.",
            st,
        ),
    ]
    build_pdf("dostawy_palety_i_zwroty.pdf", story, font_reg, font_bold)


def main() -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    font_reg, font_bold = register_polish_fonts()
    st = build_styles(font_reg, font_bold)

    generate_catalog(st, font_reg, font_bold)
    generate_technical_sheets(st, font_reg, font_bold)
    generate_warranty(st, font_reg, font_bold)
    generate_delivery_returns(st, font_reg, font_bold)
    print("Gotowe — wygenerowano 4 pliki PDF (po 2 strony każdy).")


if __name__ == "__main__":
    main()
