# Agentic Customer Support API on AKS

A production-style, stateful AI agent blueprint deployed on **Azure Kubernetes Service (AKS)**. It combines **FastAPI**, **LangGraph**, a fine-tuned **Qwen2.5-0.5B** model served via **vLLM (CPU)**, and **Azure Managed Redis** for persistent customer lookup and multi-turn conversation memory.

---

## Architecture

```text
Browser (static/index.html)
        │  HTTP POST /ask
        ▼
┌──────────────────────────────────────────────────────────┐
│  AKS Namespace: agentic-app                              │
│                                                          │
│  ┌─────────────────────┐      ┌───────────────────────┐  │
│  │  agentic-api        │─────▶│  vllm-server          │  │
│  │  FastAPI+LangGraph  │      │  Qwen2.5-0.5B (CPU)   │  │
│  │  (LoadBalancer)     │      │  (ClusterIP :8000)    │  │
│  └──────────┬──────────┘      └───────────────────────┘  │
└─────────────┼────────────────────────────────────────────┘
              │  TLS (port 10000) + Access Key
              ▼
   ┌─────────────────────────┐
   │  Azure Managed Redis    │
   │  (Memory Optimized M10) │
   │  • Customer Hashes      │
   │  • Chat History (TTL)   │
   └─────────────────────────┘
