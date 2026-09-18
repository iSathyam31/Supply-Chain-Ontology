"""Environment-backed configuration for the new root-level application."""

from dataclasses import dataclass
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # Optional until the root dependency set is installed.
    def load_dotenv() -> None:
        return None

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@dataclass(frozen=True)
class Settings:
    """Configuration shared by backend services."""

    snowflake_account: str
    cortex_token: str
    cortex_analyst_url: str
    semantic_view: str
    max_result_rows: int
    snowflake_user: str
    snowflake_password: str
    snowflake_warehouse: str
    snowflake_role: str
    cost_bytes_threshold: int
    aws_region: str
    bedrock_embedding_model: str
    bedrock_embedding_dimensions: int
    qdrant_url: str
    qdrant_api_key: str
    qdrant_local_path: Path
    knowledge_top_k: int
    learnings_top_k: int

    @classmethod
    def from_env(cls) -> "Settings":
        account = os.getenv("SNOWFLAKE_ACCOUNT", "").strip()
        analyst_url = os.getenv("CORTEX_ANALYST_URL", "").strip()
        if not analyst_url and account:
            analyst_url = (
                f"https://{account}.snowflakecomputing.com"
                "/api/v2/cortex/analyst/message"
            )

        return cls(
            snowflake_account=account,
            cortex_token=os.getenv("CORTEX_TOKEN", "").strip(),
            cortex_analyst_url=analyst_url,
            semantic_view=os.getenv(
                "CORTEX_SEMANTIC_VIEW",
                "SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH.RETAIL_SALES_SPIKE",
            ).strip(),
            max_result_rows=int(os.getenv("MAX_RESULT_ROWS", "1000")),
            snowflake_user=os.getenv("SNOWFLAKE_USER", "").strip(),
            snowflake_password=os.getenv("SNOWFLAKE_PASSWORD", "").strip(),
            snowflake_warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH").strip(),
            snowflake_role=os.getenv("SNOWFLAKE_ROLE", "SUPPLY_CHAIN_ONTOLOGY_APP").strip(),
            cost_bytes_threshold=int(os.getenv("COST_BYTES_THRESHOLD", str(10 * 1024 ** 3))),
            aws_region=os.getenv("AWS_REGION", "us-east-1").strip(),
            bedrock_embedding_model=os.getenv(
                "BEDROCK_EMBEDDING_MODEL", "amazon.titan-embed-text-v2:0"
            ).strip(),
            bedrock_embedding_dimensions=int(os.getenv("BEDROCK_EMBEDDING_DIMENSIONS", "1024")),
            qdrant_url=os.getenv("QDRANT_URL", "").strip(),
            qdrant_api_key=os.getenv("QDRANT_API_KEY", "").strip(),
            qdrant_local_path=Path(os.getenv("QDRANT_LOCAL_PATH", ".qdrant")),
            knowledge_top_k=int(os.getenv("KNOWLEDGE_TOP_K", "5")),
            learnings_top_k=int(os.getenv("LEARNINGS_TOP_K", "3")),
        )
