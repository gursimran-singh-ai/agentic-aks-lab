import json
import os
from typing import Literal, TypedDict

import redis
from langgraph.graph import END, START, StateGraph
from openai import OpenAI


class AgentState(TypedDict, total=False):
    query: str
    customer_id: str | None
    thread_id: str | None
    intent: Literal["math", "status", "general", "support"]
    customer_found: bool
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

# # 1. Connect to internal cluster services via Kubernetes DNS
# REDIS_HOST = os.getenv("REDIS_HOST", "redis-service.agentic-app.svc.cluster.local")
# REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
# VLLM_BASE_URL = os.getenv(
#     "VLLM_BASE_URL",
#     "http://vllm-service.agentic-app.svc.cluster.local:8000/v1",
# )
# MODEL_NAME = os.getenv(
#     "MODEL_NAME",
#     "gursimran-codes/qwen2.5-0.5b-customer-support",
# )

# rdb = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
# llm = OpenAI(base_url=VLLM_BASE_URL, api_key="EMPTY")
# 1. Connect to Redis (Azure Managed Redis via TLS or internal cluster service)
REDIS_HOST = os.getenv("REDIS_HOST", "redis-service.agentic-app.svc.cluster.local")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
REDIS_SSL = os.getenv("REDIS_SSL", "false").lower() == "true"

VLLM_BASE_URL = os.getenv(
    "VLLM_BASE_URL",
    "http://vllm-service.agentic-app.svc.cluster.local:8000/v1",
)
MODEL_NAME = os.getenv(
    "MODEL_NAME",
    "gursimran-codes/qwen2.5-0.5b-customer-support",
)

rdb = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    ssl=REDIS_SSL,
    decode_responses=True,
)
llm = OpenAI(base_url=VLLM_BASE_URL, api_key="EMPTY")

# 2. Helper: Look up a customer record (stored as a Redis Hash)
def lookup_customer(customer_id: str) -> dict | None:
    if not customer_id:
        return None
    data = rdb.hgetall(f"customer:{customer_id}")
    return data if data else None


# 3. Helper: Load & save short-term chat memory (stored as a JSON list with TTL)
def get_chat_history(thread_id: str) -> list[dict]:
    if not thread_id:
        return []
    raw = rdb.get(f"chat:{thread_id}")
    return json.loads(raw) if raw else []


def save_chat_history(thread_id: str, messages: list[dict], ttl_seconds: int = 3600):
    if not thread_id:
        return
    # Keep only the last 6 messages (3 turns) so we stay within max_model_len=1024
    trimmed = messages[-6:]
    rdb.setex(f"chat:{thread_id}", ttl_seconds, json.dumps(trimmed))


# 4. Updated support node that combines DB lookup + chat memory + vLLM
def general_respond(state: AgentState) -> dict:
    query = state["query"]
    customer_id = state.get("customer_id")
    thread_id = state.get("thread_id")

    # Step A: Check the "database"
    customer = lookup_customer(customer_id)
    if customer:
        customer_context = (
            f"Customer found: {customer.get('name')}, "
            f"Tier: {customer.get('tier')}, "
            f"Last Order: {customer.get('last_order')} ({customer.get('order_status')})."
        )
    else:
        customer_context = "No matching customer record found."

    # Step B: Load past conversation for this thread
    history = get_chat_history(thread_id)

    # Step C: Build the full prompt sent to Qwen2.5-0.5B
    system_prompt = (
        "You are a helpful customer support assistant. "
        f"Use this customer record when answering: {customer_context}"
    )
    messages = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": query}]

    # Step D: Call vLLM
    completion = llm.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        max_tokens=150,
        temperature=0.2,
    )
    reply = completion.choices[0].message.content

    # Step E: Save the new turn back into Redis memory
    save_chat_history(
        thread_id,
        [*history, {"role": "user", "content": query}, {"role": "assistant", "content": reply}],
    )

    return {
        "intent": "support",
        "customer_found": bool(customer),
        "result": reply,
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