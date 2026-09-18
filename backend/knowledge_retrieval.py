"""Bedrock embeddings plus Qdrant retrieval for the trial-account path."""

from __future__ import annotations

import json
import logging
import uuid

from backend.config import Settings

logger = logging.getLogger("supply_chain_ontology.knowledge")
_NAMESPACE = uuid.UUID("12345678-1234-5678-1234-567812345678")


class KnowledgeUnavailable(RuntimeError):
    """Raised when Bedrock or Qdrant retrieval is unavailable."""


class KnowledgeStore:
    """Persistent Qdrant store using Amazon Bedrock Titan embeddings."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._client = None
        self._bedrock = None

    def _get_bedrock(self):
        if self._bedrock is None:
            try:
                import boto3
            except ImportError as exc:
                raise KnowledgeUnavailable("boto3 is required for Bedrock embeddings") from exc
            if not self.settings.aws_region:
                raise KnowledgeUnavailable("AWS_REGION is required for Bedrock embeddings")
            self._bedrock = boto3.client("bedrock-runtime", region_name=self.settings.aws_region)
        return self._bedrock

    def _embed(self, text: str) -> list[float]:
        response = self._get_bedrock().invoke_model(
            modelId=self.settings.bedrock_embedding_model,
            body=json.dumps({
                "inputText": text,
                "dimensions": self.settings.bedrock_embedding_dimensions,
                "normalize": True,
            }),
            contentType="application/json",
            accept="application/json",
        )
        payload = json.loads(response["body"].read())
        return payload["embedding"]

    def _get_client(self):
        if self._client is None:
            try:
                from qdrant_client import QdrantClient
            except ImportError as exc:
                raise KnowledgeUnavailable("qdrant-client is required for knowledge retrieval") from exc
            if self.settings.qdrant_url and self.settings.qdrant_api_key:
                self._client = QdrantClient(
                    url=self.settings.qdrant_url,
                    api_key=self.settings.qdrant_api_key,
                    timeout=30,
                )
            else:
                self.settings.qdrant_local_path.mkdir(parents=True, exist_ok=True)
                self._client = QdrantClient(path=str(self.settings.qdrant_local_path))
        return self._client

    def _ensure_collection(self, name: str):
        from qdrant_client.models import Distance, VectorParams

        client = self._get_client()
        if not client.collection_exists(name):
            client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(
                    size=self.settings.bedrock_embedding_dimensions,
                    distance=Distance.COSINE,
                ),
            )

    def upsert(self, collection: str, document_id: str, text: str, metadata: dict | None = None):
        from qdrant_client.models import PointStruct

        self._ensure_collection(collection)
        self._get_client().upsert(
            collection_name=collection,
            points=[PointStruct(
                id=str(uuid.uuid5(_NAMESPACE, document_id)),
                vector=self._embed(text),
                payload={"document": text, "metadata": metadata or {}, "original_id": document_id},
            )],
        )

    def search(self, collection: str, query: str, limit: int) -> list[dict]:
        try:
            self._ensure_collection(collection)
            points = self._get_client().query_points(
                collection_name=collection,
                query=self._embed(query),
                limit=limit,
            ).points
        except KnowledgeUnavailable:
            raise
        except Exception as exc:
            raise KnowledgeUnavailable(f"Knowledge search failed: {exc}") from exc
        return [
            {"id": point.payload.get("original_id", point.id),
             "document": point.payload.get("document", ""),
             "metadata": point.payload.get("metadata", {}),
             "distance": point.score}
            for point in points
        ]

    def search_knowledge(self, query: str, limit: int | None = None) -> list[dict]:
        return self.search("knowledge", query, limit or self.settings.knowledge_top_k)

    def search_learnings(self, query: str, limit: int | None = None) -> list[dict]:
        return self.search("learnings", query, limit or self.settings.learnings_top_k)