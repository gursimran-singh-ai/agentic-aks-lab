from fastapi import FastAPI
from pydantic import BaseModel

from app.agent import agent_graph

app = FastAPI(title="Agentic AKS Lab API", version="1.0.0")


class AskRequest(BaseModel):
    query: str


class AskResponse(BaseModel):
    intent: str
    result: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(payload: AskRequest) -> AskResponse:
    output = agent_graph.invoke({"query": payload.query, "intent": "general", "result": ""})
    return AskResponse(intent=output["intent"], result=output["result"])