"""
FastAPI application entry point.                                 Owner: Team Lead

Start from the project root with:
    uvicorn backend.app.main:app --reload

Interactive API docs: http://localhost:8000/docs
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.database import init_db
from backend.app.routers import alerts, cards, feedback, graph, lab, live, predict, replay


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once when the server starts: make sure the SQLite tables exist.
    init_db()
    yield


app = FastAPI(
    title="AI-Based Financial Fraud Detection System",
    version="0.1.0",
    lifespan=lifespan,
)

# Allow the React dev server (Vite runs on port 5173) to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(predict.router, prefix=API_PREFIX, tags=["predict"])
app.include_router(alerts.router, prefix=API_PREFIX, tags=["alerts"])
app.include_router(feedback.router, prefix=API_PREFIX, tags=["feedback"])
app.include_router(graph.router, prefix=API_PREFIX, tags=["graph"])
app.include_router(replay.router, prefix=API_PREFIX, tags=["replay"])
app.include_router(lab.router, prefix=API_PREFIX, tags=["lab"])
app.include_router(live.router, prefix=API_PREFIX, tags=["live payments"])
app.include_router(cards.router, prefix=API_PREFIX, tags=["real cards"])


@app.get("/")
def health_check():
    """Simple check that the server is running."""
    return {"status": "ok", "docs": "/docs"}
