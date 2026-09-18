"""Load ontology source files into the root Snowflake metadata store.

The JSON and SQL files remain the source of truth in the root knowledge
directory. This script only writes document text into
SUPPLY_CHAIN_ONTOLOGY_METADATA.KNOWLEDGE.DOCS.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import os

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
SOURCE = Path(os.getenv("KNOWLEDGE_SOURCE_DIR", str(ROOT / "knowledge"))).resolve()
TARGET = "SUPPLY_CHAIN_ONTOLOGY_METADATA.KNOWLEDGE.DOCS"


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(
            f"Missing {name} from the process environment. Add it to the "
            "Codespaces secrets or .env, restart the Codespace, and rerun "
            "from the repository root. Cortex tokens are not Snowflake passwords."
        )
    return value


def connection():
    import snowflake.connector

    try:
        return snowflake.connector.connect(
            account=_required_env("SNOWFLAKE_ACCOUNT"),
            user=_required_env("SNOWFLAKE_USER"),
            password=_required_env("SNOWFLAKE_PASSWORD"),
            warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "SUPPLY_CHAIN_ONTOLOGY_WH"),
            database="SUPPLY_CHAIN_ONTOLOGY_METADATA",
            schema="KNOWLEDGE",
            role=os.getenv("SNOWFLAKE_ROLE", "SUPPLY_CHAIN_ONTOLOGY_APP"),
            session_parameters={"QUERY_TAG": "supply-chain-ontology-loader"},
        )
    except Exception as exc:
        if "certificate verify failed" in str(exc).lower() or "ssl" in str(exc).lower():
            raise RuntimeError(
                "Snowflake TLS verification failed. Update the Snowflake connector, "
                "allow the Snowflake SYSTEM$ALLOWLIST hosts through the firewall, "
                "or install your organization's trusted proxy CA certificate. "
                "Do not use insecure_mode=True."
            ) from exc
        raise


def document(doc_id: str, doc_type: str, title: str, body: str, source_file: str, table_name: str | None = None):
    return {
        "DOC_ID": doc_id,
        "DOC_TYPE": doc_type,
        "TITLE": title,
        "TABLE_NAME": table_name,
        "BODY": body[:12000],
        "SOURCE_FILE": source_file,
    }


def table_documents():
    for path in sorted((SOURCE / "tables").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        table = data.get("table_name", path.stem).upper()
        parts = [f"Table: {table}", f"Description: {data.get('table_description', '')}"]
        if data.get("use_cases"):
            parts.append("Use cases: " + "; ".join(data["use_cases"]))
        if data.get("data_quality_notes"):
            parts.append("Data quality: " + "; ".join(data["data_quality_notes"]))
        for column in data.get("key_columns", []):
            parts.append(f"Column {column.get('name')}: {column.get('type')} - {column.get('description', '')}")
        yield document(f"table-{table.lower()}", "table", table, "\n".join(parts), str(path.relative_to(ROOT)), table)


def query_documents():
    for path in sorted((SOURCE / "queries").glob("*.sql")):
        body = path.read_text(encoding="utf-8")
        description = ""
        marker = "<description>"
        if marker in body:
            description = body.split(marker, 1)[1].split("</description>", 1)[0].strip()
        yield document(f"query-{path.stem}", "query", path.stem, f"Validated Query: {path.stem}\nDescription: {description}\n\n{body}", str(path.relative_to(ROOT)))


def business_documents():
    for path in sorted((SOURCE / "business").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        prefix = f"Business domain: {data.get('domain', 'Retail')}\nDescription: {data.get('description', '')}"
        for item in data.get("metrics", []):
            body = f"{prefix}\nMetric: {item['name']}\nDefinition: {item.get('definition', '')}\nCalculation: {item.get('calculation', '')}\nNotes: {item.get('notes', '')}"
            yield document(f"metric-{path.stem}-{item['name'].lower().replace(' ', '-')}", "metric", item["name"], body, str(path.relative_to(ROOT)))
        for index, item in enumerate(data.get("common_gotchas", [])):
            body = f"{prefix}\nGotcha: {item['issue']}\nSolution: {item['solution']}"
            yield document(f"gotcha-{path.stem}-{index}", "gotcha", item["issue"], body, str(path.relative_to(ROOT)))
        for name, pattern in data.get("join_patterns", {}).items():
            body = f"{prefix}\nJoin pattern: {name}\n{pattern}"
            yield document(f"join-{path.stem}-{name}", "join_pattern", name, body, str(path.relative_to(ROOT)))


def all_documents():
    """Yield the complete ontology corpus for either ingestion backend."""
    yield from table_documents()
    yield from query_documents()
    yield from business_documents()


def load() -> int:
    if not SOURCE.exists():
        raise RuntimeError(f"Knowledge source directory does not exist: {SOURCE}")
    docs = list(all_documents())
    conn = connection()
    try:
        with conn.cursor() as cursor:
            sql = f"""MERGE INTO {TARGET} AS target
USING (SELECT %s AS DOC_ID, %s AS DOC_TYPE, %s AS TITLE, %s AS TABLE_NAME,
              %s AS BODY, %s AS SOURCE_FILE) AS source
ON target.DOC_ID = source.DOC_ID
WHEN MATCHED THEN UPDATE SET DOC_TYPE = source.DOC_TYPE, TITLE = source.TITLE,
  TABLE_NAME = source.TABLE_NAME, BODY = source.BODY, SOURCE_FILE = source.SOURCE_FILE,
  UPDATED_AT = CURRENT_TIMESTAMP()
WHEN NOT MATCHED THEN INSERT (DOC_ID, DOC_TYPE, TITLE, TABLE_NAME, BODY, SOURCE_FILE)
  VALUES (source.DOC_ID, source.DOC_TYPE, source.TITLE, source.TABLE_NAME, source.BODY, source.SOURCE_FILE)"""
            for item in docs:
                cursor.execute(sql, tuple(item.values()))
        conn.commit()
    finally:
        conn.close()
    return len(docs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.parse_args()
    print(f"Loaded {load()} ontology documents into {TARGET}.")
