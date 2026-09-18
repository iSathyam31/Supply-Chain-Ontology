"""Embed the ontology corpus with Bedrock and store vectors in Qdrant.

This is the trial-account ingestion path. It does not connect to Snowflake and
does not store embeddings in Snowflake. Documents are read from root
``knowledge/`` and indexed into the ``knowledge`` Qdrant collection.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
load_dotenv(ROOT / ".env")

from backend.config import Settings  # noqa: E402
from backend.knowledge_retrieval import KnowledgeStore  # noqa: E402
from load_knowledge import all_documents  # noqa: E402


def main() -> None:
    settings = Settings.from_env()
    store = KnowledgeStore(settings)
    documents = list(all_documents())
    for index, item in enumerate(documents, start=1):
        store.upsert(
            collection="knowledge",
            document_id=item["DOC_ID"],
            text=item["BODY"],
            metadata={
                "type": item["DOC_TYPE"],
                "title": item["TITLE"],
                "table_name": item["TABLE_NAME"],
                "source_file": item["SOURCE_FILE"],
            },
        )
        print(f"Indexed {index}/{len(documents)}: {item['DOC_ID']}")
    print(f"Indexed {len(documents)} ontology documents into Qdrant.")


if __name__ == "__main__":
    main()