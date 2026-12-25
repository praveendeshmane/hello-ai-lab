"""Validate app settings before importing FastAPI. Only local runs load a dotenv file."""
import os
from pathlib import Path
from urllib.parse import urlsplit
DEFAULTS=dict(OLLAMA_BASE_URL='http://127.0.0.1:11434',OLLAMA_MODEL='qwen3:1.7b',
 OLLAMA_AGENT_MODEL='qwen3:1.7b',OLLAMA_NUM_THREAD='2',OLLAMA_NUM_CTX='4096',
 RAG_SHARED_GENERATION='1',ENABLE_OPENAI='false',LANGSMITH_TRACING='false',LANGCHAIN_TRACING_V2='false')
def configure(env=None):
    env=os.environ if env is None else env
    for k,v in DEFAULTS.items():env.setdefault(k,v)
    for k,lo,hi in [('OLLAMA_NUM_THREAD',1,128),('OLLAMA_NUM_CTX',512,40960)]:
        if not env[k].isdigit() or not lo<=int(env[k])<=hi:raise ValueError('Invalid '+k)
    if env['RAG_SHARED_GENERATION'] not in ('0','1'):raise ValueError('Use 0/1 for RAG_SHARED_GENERATION')
    if env['ENABLE_OPENAI'] not in ('true','false'):raise ValueError('Use true/false for ENABLE_OPENAI')
    if env['ENABLE_OPENAI']=='true' and not all(env.get(k,'').strip() for k in ['OPENAI_API_KEY','OPENAI_MODEL']):
        raise ValueError('Set OPENAI_MODEL and OPENAI_API_KEY or disable OpenAI')
    url=urlsplit(env['OLLAMA_BASE_URL'])
    if url.scheme not in ('http','https') or not url.hostname or url.username:raise ValueError('Invalid OLLAMA_BASE_URL')
    for name in ('OLLAMA_MODEL','OLLAMA_AGENT_MODEL'):
        if not env[name].strip():raise ValueError('Missing '+name)
    if env.get('KUBERNETES_SERVICE_HOST'):
        for k in ['POSTGRES_DSN','MONGO_URI']:
            if not env.get(k):raise ValueError('Missing '+k)
    return {k:env[k] for k in DEFAULTS}
def local():
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1]/'.env',override=False,interpolate=False)
    return configure()
