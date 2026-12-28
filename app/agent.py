from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

import os

from openai import OpenAI


class AgentState(TypedDict):
    query: str
    intent: Literal["math", "status", "general"]
    result: str


def classify(state: AgentState) -> dict:
    q = state["query"].lower()
    if any(op in q for op in ("+", "-", "*", "/", "add", "sum")):
        return {"intent": "math"}
    if any(word in q for word in ("status", "health", "ping")):
        return {"intent": "status"}
    return {"intent": "general"}


def route_intent(state: AgentState) -> str:
    return state["intent"]


def math_tool(state: AgentState) -> dict:
    # Simple safe demo extractor for "a + b" style queries
    nums = [int(tok) for tok in state["query"].split() if tok.isdigit()]
    if len(nums) >= 2:
        return {"result": f"Computed sum: {sum(nums)}"}
    return {"result": "I detected a math query, please provide two integers like 'add 4 7'."}


def status_tool(state: AgentState) -> dict:
    return {"result": "Agent runtime is healthy and ready on AKS."}

VLLM_BASE_URL = os.getenv(
    "VLLM_BASE_URL",
    "http://vllm-service.agentic-app.svc.cluster.local:8000/v1",
)
MODEL_NAME = os.getenv(
    "MODEL_NAME",
    "gursimran-codes/qwen2.5-0.5b-customer-support",
)

client = OpenAI(base_url=VLLM_BASE_URL, api_key="EMPTY")
# def general_respond(state: AgentState) -> dict:
#     return {"result": f"Received query: '{state['query']}'. Swap this node with your LLM call!"}
def general_respond(state: dict) -> dict:
    query = state["query"]
    completion = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": "You are a helpful customer support assistant."},
            {"role": "user", "content": query},
        ],
        max_tokens=150,
        temperature=0.2,
    )
    return {
        "intent": "support",
        "result": completion.choices[0].message.content,
    }

builder = StateGraph(AgentState)
builder.add_node("classify", classify)
builder.add_node("math", math_tool)
builder.add_node("status", status_tool)
builder.add_node("general", general_respond)

builder.add_edge(START, "classify")
builder.add_conditional_edges(
    "classify",
    route_intent,
    {"math": "math", "status": "status", "general": "general"},
)
builder.add_edge("math", END)
builder.add_edge("status", END)
builder.add_edge("general", END)

agent_graph = builder.compile()