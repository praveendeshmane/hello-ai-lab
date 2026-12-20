"""Relational/vector document storage and flexible MongoDB query history."""
import hashlib
import json
import math
import os
from typing import Any

import psycopg
from psycopg.rows import dict_row
from pymongo import MongoClient

EMBEDDING_DIMENSIONS = 768

# These are deliberately non-secret credentials for the isolated loopback lab.
# An actual deployment must supply protected connection settings.
LOCAL_POSTGRES = "postgresql://hello_ai:hello_ai_local_only@127.0.0.1:5433/hello_ai"
LOCAL_MONGO = "mongodb://hello_ai:hello_ai_local_only@127.0.0.1:27018/?authSource=admin"


def pg_connect():
    return psycopg.connect(
        os.getenv("POSTGRES_DSN", LOCAL_POSTGRES),
        connect_timeout=5,
        row_factory=dict_row,
    )


def mongo_connect():
    return MongoClient(
        os.getenv("MONGO_URI", LOCAL_MONGO),
        serverSelectionTimeoutMS=3000,
        connectTimeoutMS=3000,
        socketTimeoutMS=5000,
        tz_aware=True,
    )


def vector_parameter(vector: list[float]) -> str:
    """Validate dimensions, then build a pgvector literal bound as a SQL parameter."""
    if len(vector) != EMBEDDING_DIMENSIONS:
        raise ValueError("Unexpected embedding dimensions; recheck the embedding model")
    numbers = [float(value) for value in vector]
    if not all(math.isfinite(value) for value in numbers) or not any(numbers):
        raise ValueError("Invalid or zero embedding vector")
    return json.dumps(numbers, separators=(",", ":"), allow_nan=False)


def upsert_document(title: str, content: str, chunks: list[str], vectors: list[list[float]]) -> dict[str, Any]:
    """Replace the chunks of a document atomically, keyed by a unique title."""
    if not chunks or len(chunks) != len(vectors):
        raise ValueError("Chunks and embeddings must match")
    parameters = [vector_parameter(vector) for vector in vectors]
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    # The connection context commits on success and rolls back on exception.
    with pg_connect() as conn:
        row = conn.execute(
            """
            INSERT INTO documents (title, content, content_sha256)
            VALUES (%s, %s, %s)
            ON CONFLICT (title) DO UPDATE SET
                content = EXCLUDED.content,
                content_sha256 = EXCLUDED.content_sha256,
                updated_at = now()
            RETURNING id
            """,
            (title, content, digest),
        ).fetchone()
        document_id = row["id"]
        conn.execute("DELETE FROM document_chunks WHERE document_id = %s", (document_id,))
        with conn.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO document_chunks (document_id, chunk_index, content, embedding)
                VALUES (%s, %s, %s, %s::vector)
                """,
                [(document_id, i, chunk, vector) for i, (chunk, vector) in enumerate(zip(chunks, parameters))],
            )
    return {"document_id": document_id, "title": title, "chunk_count": len(chunks)}


def list_documents() -> list[dict[str, Any]]:
    with pg_connect() as conn:
        return conn.execute(
            """
            SELECT d.id AS document_id, d.title, COUNT(c.id)::INTEGER AS chunk_count
            FROM documents d LEFT JOIN document_chunks c ON d.id = c.document_id
            GROUP BY d.id, d.title ORDER BY d.id LIMIT 100
            """
        ).fetchall()


def search_chunks(vector: list[float], top_k: int) -> list[dict[str, Any]]:
    parameter = vector_parameter(vector)
    with pg_connect() as conn:
        return conn.execute(
            """
            SELECT c.id AS chunk_id, d.id AS document_id, d.title,
                   c.chunk_index, c.content,
                   1 - (c.embedding <=> %s::vector) AS score
            FROM document_chunks c JOIN documents d ON d.id = c.document_id
            ORDER BY c.embedding <=> %s::vector, c.id
            LIMIT %s
            """,
            (parameter, parameter, top_k),
        ).fetchall()


def save_history(event: dict[str, Any]) -> None:
    with mongo_connect() as client:
        client.hello_ai.query_history.insert_one(dict(event))


def list_history(limit: int) -> list[dict[str, Any]]:
    with mongo_connect() as client:
        return list(
            client.hello_ai.query_history.find({}, {"_id": 0})
            .sort([("created_at", -1), ("history_id", 1)])
            .limit(limit)
        )


def database_status() -> dict[str, bool]:
    status = {"postgres": False, "mongo": False}
    try:
        with pg_connect() as conn:
            # Checking the tables also verifies schema initialization.
            conn.execute("SELECT 1 FROM documents LIMIT 1")
            conn.execute("SELECT embedding FROM document_chunks LIMIT 1")
        status["postgres"] = True
    except Exception:
        pass
    try:
        with mongo_connect() as client:
            client.admin.command("ping")
        status["mongo"] = True
    except Exception:
        pass
    return status


def snapshot_chunks(max_rows: int = 500) -> list[dict[str, Any]]:
    """Read a small, bounded snapshot of the same chunks and vectors for LlamaIndex."""
    with pg_connect() as conn:
        rows = conn.execute(
            """
            SELECT c.id AS chunk_id, d.id AS document_id, d.title,
                   c.chunk_index, c.content, c.embedding::text AS embedding
            FROM document_chunks c JOIN documents d ON d.id = c.document_id
            ORDER BY c.id LIMIT %s
            """,
            (max_rows + 1,),
        ).fetchall()
    if len(rows) > max_rows:
        raise ValueError("LlamaIndex lab snapshot is limited to 500 chunks")
    return rows
