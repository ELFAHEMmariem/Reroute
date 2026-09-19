"""Cold ingestion phase: embed playbooks from data/kb into ChromaDB."""
import kb

if __name__ == "__main__":
    print(f"Ingested {kb.ingest()} chunks into '{kb.COLLECTION}' at {kb.CHROMA_PATH}")
