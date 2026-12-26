# agentic-aks-lab
Developing a FastAPI application and deploying it on AKS
agentic-aks-lab/
├── app/
│   ├── main.py          # FastAPI server exposing your agent endpoint
│   └── agent.py         # Agentic workflow (e.g., LangGraph / tool-calling)
├── tests/
│   └── test_api.py      # pytest unit tests
├── k8s/
│   ├── deployment.yaml  # AKS pod deployment
│   └── service.yaml     # Expose the app
├── Dockerfile
├── requirements.txt
└── .github/
    └── workflows/
        └── deploy-aks.yml