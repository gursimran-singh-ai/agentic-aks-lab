from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.agent import agent_graph

app = FastAPI(title="Agentic AKS Lab API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    query: str
    customer_id: str | None = None
    thread_id: str | None = None


class AskResponse(BaseModel):
    intent: str
    customer_found: bool = False
    result: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(payload: AskRequest) -> AskResponse:
    output = agent_graph.invoke(
        {
            "query": payload.query,
            "customer_id": payload.customer_id,
            "thread_id": payload.thread_id,
            "intent": "general",
            "customer_found": False,
            "result": "",
        }
    )
    return AskResponse(
        intent=output["intent"],
        customer_found=output.get("customer_found", False),
        result=output["result"],
    )