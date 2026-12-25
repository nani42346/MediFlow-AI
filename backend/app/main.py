"""FastAPI application. Start it from the project root:

    uvicorn app.main:app --reload --app-dir backend
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import approvals, dashboard, hospitals, inbox, investigations, policies, reports, system
from app.config import get_settings, setup_logging, setup_tracing
from app.services.dashboard_service import ToolFailed
from app.services.database import DataNotLoaded
from app.services.investigation_service import close_interrupted
from app.services.policy_service import PolicyRuleUnavailable
from app.services.startup import prepare_database, warm_index_in_background
from app.tools.base import ToolInputError

setup_logging()
setup_tracing()
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    prepare_database()
    close_interrupted()
    warm_index_in_background()
    if not get_settings().llm_configured:
        log.warning("GEMINI_API_KEY is not set in .env. Investigations will use the built-in rules.")
    yield


app = FastAPI(title="MediFlow AI: Multi-Agent Hospital Capacity and Patient Flow Planner", version="1.0.0", description="Demonstration only. All data is synthetic.", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[get_settings().frontend_url, "http://127.0.0.1:5173"], allow_methods=["GET", "POST"], allow_headers=["*"], expose_headers=["Content-Disposition"])

for module in (system, dashboard, hospitals, policies, investigations, approvals, inbox, reports):
    app.include_router(module.router)


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": message})


@app.exception_handler(ToolInputError)
async def bad_scope(_: Request, exc: ToolInputError):
    return _error(404, str(exc))


@app.exception_handler(DataNotLoaded)
async def no_data(_: Request, exc: DataNotLoaded):
    return _error(503, str(exc))


@app.exception_handler(ToolFailed)
@app.exception_handler(PolicyRuleUnavailable)
async def tool_failed(_: Request, exc: Exception):
    return _error(404 if str(exc).startswith("Unknown ") else 503, str(exc))


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return _error(500, "Something went wrong on the server. See the backend log for details.")
