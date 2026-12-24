# Phase A architecture
The Windows client forwarded localhost:18080 via SSM to EC2 loopback:18080. The tunnel targeted the hello-ai service on port 8000. PostgreSQL, MongoDB and Ollama remained ClusterIP services in hello-ai-a on one K3s node.
FastAPI decomposed compound questions. Nomic embedded each query. PostgreSQL returned pgvector matches and Qwen3 used the merged context in one call. MongoDB stored history. Reader and administrator keys came from phase-keys. Never expose this lab over a public listener without a separate security review.
GitHub Actions tested and published a digest. The Windows operator verified the digest before interactive deployment. The node was a single point of failure.
