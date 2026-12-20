"""Compare retrieval with an in-memory LlamaIndex snapshot of PostgreSQL."""
import asyncio
import json
from time import perf_counter

from app import rag, rag_store


def retrieve_llamaindex(request: rag.SearchRequest) -> rag.SearchResult:
    """Reuse stored embeddings and the same embedding model, without cloud defaults."""
    from llama_index.core import VectorStoreIndex
    from llama_index.core.embeddings import BaseEmbedding
    from llama_index.core.schema import TextNode

    class LocalNomicEmbedding(BaseEmbedding):
        def _get_query_embedding(self, query: str) -> list[float]:
            return rag.build_embedder().embed_query("search_query: " + query)

        async def _aget_query_embedding(self, query: str) -> list[float]:
            return await asyncio.to_thread(self._get_query_embedding, query)

        def _get_text_embedding(self, text: str) -> list[float]:
            return rag.build_embedder().embed_documents(["search_document: " + text])[0]

    start = perf_counter()
    rows = rag_store.snapshot_chunks()
    if not rows:
        return rag.SearchResult(sources=[], retrieval_latency_ms=round((perf_counter() - start) * 1000, 2))
    nodes = []
    for row in rows:
        vector = json.loads(row["embedding"])
        rag_store.vector_parameter(vector)
        nodes.append(TextNode(
            id_=str(row["chunk_id"]),
            text=row["content"],
            embedding=vector,
            metadata={key: row[key] for key in ("chunk_id", "document_id", "title", "chunk_index")},
        ))
    # Explicit adapter avoids LlamaIndex's default remote model resolution.
    index = VectorStoreIndex(nodes=nodes, embed_model=LocalNomicEmbedding(model_name=rag.EMBEDDING_MODEL))
    retriever = index.as_retriever(similarity_top_k=request.top_k)
    matches = retriever.retrieve(request.question)
    sources = [
        rag.Source(**hit.node.metadata, content=hit.node.text, score=float(hit.score))
        for hit in matches if hit.score is not None and hit.score >= request.min_score
    ]
    return rag.SearchResult(
        sources=sources,
        retrieval_latency_ms=round((perf_counter() - start) * 1000, 2),
    )
