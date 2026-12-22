"""Indeksowanie firmowych PDF-ów BudoPro do lokalnej bazy wektorowej ChromaDB."""

import re
from pathlib import Path
from typing import Any

import chromadb
import ollama
from pypdf import PdfReader

BASE_DIR = Path(__file__).resolve().parent
PDF_DIR = BASE_DIR / "data" / "pdfs"
CHROMA_DIR = BASE_DIR / "data" / "chroma_db"
COLLECTION_NAME = "budopro_docs"
EMBED_MODEL = "bge-m3:latest"

CHUNK_SIZE = 850
CHUNK_OVERLAP = 150
BATCH_SIZE = 8

TEST_QUERIES = [
    "Czy klej BP-KLJ-02 nadaje się na taras lub ogrzewanie podłogowe?",
    "Czy można zwrócić nieotwartą farbę z mieszalnika BP-FRB-02?",
]


def clean_text(text: str) -> str:
    """Normalizuje spacje z PDF-a przy zachowaniu podziałów linii."""
    lines = [re.sub(r"[ \t]+", " ", line).strip()
             for line in text.splitlines()]
    non_empty = [line for line in lines if line]
    return "\n".join(non_empty)


def split_text_into_chunks(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    """Dzieli tekst strony na nakładające się fragmenty bez ucinania słów."""
    cleaned = clean_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    text_len = len(cleaned)

    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            min_break = start + chunk_size // 2
            break_at = cleaned.rfind("\n", min_break, end)
            if break_at == -1:
                break_at = cleaned.rfind(" ", min_break, end)
            if break_at > start:
                end = break_at

        fragment = cleaned[start:end].strip()
        if fragment:
            chunks.append(fragment)

        if end >= text_len:
            break
        start = max(end - overlap, start + 1)

    return chunks


def load_pdf_chunks(pdf_dir: Path) -> list[dict[str, Any]]:
    """Odczytuje wszystkie PDF-y i zwraca listę fragmentów z metadanymi."""
    pdf_files = sorted(pdf_dir.glob("*.pdf"))
    if not pdf_files:
        raise FileNotFoundError(
            f"Nie znaleziono plików PDF w katalogu: {pdf_dir}. "
            "Uruchom najpierw generate_pdfs.py."
        )

    records: list[dict[str, Any]] = []
    for pdf_path in pdf_files:
        reader = PdfReader(str(pdf_path))
        for page_num, page in enumerate(reader.pages, start=1):
            raw_text = page.extract_text() or ""
            fragments = split_text_into_chunks(raw_text)
            for chunk_idx, fragment in enumerate(fragments, start=1):
                doc_id = f"{pdf_path.stem}_p{page_num}_c{chunk_idx}"
                embed_input = (
                    f"Dokument: {pdf_path.name}, strona {page_num}\n{fragment}"
                )
                records.append(
                    {
                        "id": doc_id,
                        "document": fragment,
                        "embed_input": embed_input,
                        "metadata": {
                            "source": pdf_path.name,
                            "page": page_num,
                            "chunk_index": chunk_idx,
                        },
                    }
                )
    return records


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Tworzy embeddingi lokalnie przez Ollamę i model bge-m3."""
    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start: start + BATCH_SIZE]
        try:
            response = ollama.embed(model=EMBED_MODEL, input=batch)
        except (ollama.ResponseError, ConnectionError, OSError) as exc:
            raise RuntimeError(
                f"Brak połączenia z Ollamą lub modelem '{EMBED_MODEL}'. "
                "Upewnij się, że Ollama działa w tle. "
                f"Szczegóły: {exc}"
            ) from exc

        batch_vectors = (
            response["embeddings"]
            if isinstance(response, dict)
            else response.embeddings
        )
        vectors.extend(batch_vectors)
    return vectors


def reset_collection(client: Any) -> Any:
    """Tworzy świeżą kolekcję ChromaDB, unikając duplikatów przy reindeksacji."""
    existing_names = {
        col if isinstance(col, str) else col.name
        for col in client.list_collections()
    }
    if COLLECTION_NAME in existing_names:
        client.delete_collection(name=COLLECTION_NAME)
    return client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def run_smoke_test(collection: Any) -> None:
    """Sprawdza jakość wyszukiwania RAG na dwóch pytaniach kontrolnych."""
    print("\n--- Test wyszukiwania RAG ---")
    query_vectors = embed_texts(TEST_QUERIES)

    for query, vector in zip(TEST_QUERIES, query_vectors):
        print(f"\nPytanie: {query}")
        results = collection.query(
            query_embeddings=[vector],
            n_results=2,
            include=["documents", "metadatas", "distances"],
        )
        metadatas = results["metadatas"][0]
        distances = results["distances"][0]
        documents = results["documents"][0]

        for rank, (meta, dist, doc) in enumerate(
            zip(metadatas, distances, documents),
            start=1,
        ):
            score = 1.0 - float(dist)
            preview = doc.replace("\n", " ")[:110]
            print(
                f"  [{rank}] {meta['source']} | strona {meta['page']} "
                f"| trafność: {score:.3f}"
            )
            print(f"      {preview}...")


def main() -> None:
    """Uruchamia pełny proces indeksowania PDF-ów do ChromaDB."""
    print(f"1. Odczyt plików PDF z: {PDF_DIR}")
    records = load_pdf_chunks(PDF_DIR)
    print(f"   Wyodrębniono {len(records)} fragmentów tekstu.")

    print(f"2. Generowanie wektorów modelem {EMBED_MODEL} (Ollama)...")
    embed_inputs = [item["embed_input"] for item in records]
    embeddings = embed_texts(embed_inputs)

    print(f"3. Zapisywanie bazy wektorowej w: {CHROMA_DIR}")
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = reset_collection(client)

    collection.add(
        ids=[item["id"] for item in records],
        documents=[item["document"] for item in records],
        embeddings=embeddings,
        metadatas=[item["metadata"] for item in records],
    )
    print(
        f"Gotowe — zapisano {collection.count()} fragmentów "
        f"w kolekcji '{COLLECTION_NAME}'."
    )

    run_smoke_test(collection)


if __name__ == "__main__":
    main()
