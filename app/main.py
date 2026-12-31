import logging
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.agent import agent_graph

logger = logging.getLogger("agentic_api")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Agentic Customer Support API")

# CORS (needed if opening static/index.html from localhost:5500 or file://)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Lock this down to your real domain in production
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Simple in-memory rate limiter (per client IP, per pod)
RATE_LIMIT_REQUESTS = 20
RATE_LIMIT_WINDOW_SECONDS = 60
_request_log: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    # Apply rate limiting only to /ask
    if request.url.path == "/ask":
        client_ip = (
            request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else "unknown")
        )
        now = time.time()
        window = _request_log[client_ip]
        while window and now - window[0] > RATE_LIMIT_WINDOW_SECONDS:
            window.popleft()

        if len(window) >= RATE_LIMIT_REQUESTS:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please wait a minute and try again."},
            )
        window.append(now)

    response = await call_next(request)

    # Security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


# Strict input validation
class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    customer_id: Optional[str] = Field(
        default=None,
        max_length=32,
        pattern=r"^[A-Za-z0-9_-]+$",
    )
    thread_id: Optional[str] = Field(
        default=None,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
    )


class AskResponse(BaseModel):
    intent: str
    customer_found: bool = False
    result: str


@app.get("/")
def serve_ui():
    return FileResponse("static/index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    try:
        output = agent_graph.invoke(
            {
                "query": req.query.strip(),
                "customer_id": req.customer_id,
                "thread_id": req.thread_id,
            }
        )
        return AskResponse(
            intent=output.get("intent", "general"),
            customer_found=bool(output.get("customer_found", False)),
            result=output.get("result", ""),
        )
    except Exception:
        # Log real error internally; never leak tracebacks/secrets to the client
        logger.exception("Unhandled error while processing /ask")
        raise HTTPException(
            status_code=500,
            detail="An internal error occurred while processing your request.",
        )