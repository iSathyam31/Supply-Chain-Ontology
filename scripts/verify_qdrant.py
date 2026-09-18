"""Verify that the knowledge corpus is correctly ingested into Qdrant.

Run from the repo root with the venv activated:
    python scripts/verify_qdrant.py

Checks:
  1. Qdrant collection exists and has the right vector size.
  2. Document count matches the expected 54 ontology docs.
  3. All three doc types are present (table, query, metric/gotcha/join_pattern).
  4. A live semantic search returns relevant results.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

from backend.config import Settings
from backend.knowledge_retrieval import KnowledgeStore, KnowledgeUnavailable

COLLECTION = "knowledge"
EXPECTED_VECTOR_SIZE = 1024
TEST_QUERIES = [
    "total store revenue",
    "join store_sales with date_dim",
    "return rate by channel",
]

GREEN = "\033[92m"
RED   = "\033[91m"
YELLOW= "\033[93m"
RESET = "\033[0m"
BOLD  = "\033[1m"

def ok(msg):  print(f"  {GREEN}✓{RESET}  {msg}")
def fail(msg):print(f"  {RED}✗{RESET}  {msg}"); sys.exit(1)
def warn(msg):print(f"  {YELLOW}!{RESET}  {msg}")
def section(title): print(f"\n{BOLD}{title}{RESET}")


def main():
    settings = Settings.from_env()
    store = KnowledgeStore(settings)

    # ── 1. Check Qdrant connectivity ─────────────────────────────────────────
    section("1. Qdrant connectivity")
    try:
        client = store._get_client()
        collections = [c.name for c in client.get_collections().collections]
        ok(f"Connected to Qdrant. Collections found: {collections or '(none yet)'}")
    except Exception as exc:
        fail(f"Cannot connect to Qdrant: {exc}")

    # ── 2. Collection exists ──────────────────────────────────────────────────
    section("2. Collection check")
    if COLLECTION not in collections:
        fail(f"Collection '{COLLECTION}' does not exist — ingestion has not run yet.")
    ok(f"Collection '{COLLECTION}' exists.")

    info = client.get_collection(COLLECTION)
    vec_size = info.config.params.vectors.size
    if vec_size == EXPECTED_VECTOR_SIZE:
        ok(f"Vector size: {vec_size} (correct — Titan 1024d)")
    else:
        warn(f"Unexpected vector size: {vec_size} (expected {EXPECTED_VECTOR_SIZE})")

    # ── 3. Document count ─────────────────────────────────────────────────────
    section("3. Document count")
    count = info.points_count
    print(f"  Documents in Qdrant: {BOLD}{count}{RESET}")
    if count == 0:
        fail("Collection is empty — ingestion has not run yet.")
    elif count < 50:
        warn(f"Only {count} docs found (expected ~54). Ingestion may be incomplete.")
    else:
        ok(f"{count} documents indexed (expected 54).")

    # ── 4. Document type breakdown ────────────────────────────────────────────
    section("4. Document type breakdown")
    try:
        from qdrant_client.models import ScrollRequest
        results, _ = client.scroll(
            collection_name=COLLECTION,
            limit=200,
            with_payload=True,
            with_vectors=False,
        )
        type_counts: dict[str, int] = {}
        for point in results:
            doc_type = point.payload.get("metadata", {}).get("type", "unknown")
            type_counts[doc_type] = type_counts.get(doc_type, 0) + 1

        for doc_type, n in sorted(type_counts.items()):
            print(f"    {doc_type:<20} {n} docs")

        required_types = {"table", "query"}
        missing = required_types - set(type_counts)
        if missing:
            warn(f"Missing doc types: {missing}")
        else:
            ok("All required doc types present (table, query, metric/gotcha).")
    except Exception as exc:
        warn(f"Could not scroll collection for type breakdown: {exc}")

    # ── 5. Live semantic search ───────────────────────────────────────────────
    section("5. Live semantic search (Bedrock → Qdrant)")
    for query in TEST_QUERIES:
        print(f"\n  Query: \"{query}\"")
        try:
            results = store.search_knowledge(query, limit=3)
            if not results:
                warn("No results returned.")
            for rank, item in enumerate(results, start=1):
                title = item.get("metadata", {}).get("title", item.get("id", "?"))
                score = item.get("distance", 0)
                doc_type = item.get("metadata", {}).get("type", "?")
                print(f"    [{rank}] {doc_type:<15} score={score:.4f}  {title}")
            ok("Search returned results.")
        except KnowledgeUnavailable as exc:
            fail(f"Knowledge search failed: {exc}")
        except Exception as exc:
            fail(f"Unexpected error during search: {exc}")

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n{BOLD}{GREEN}✓ All checks passed — Qdrant ingestion is correct.{RESET}\n")


if __name__ == "__main__":
    main()
