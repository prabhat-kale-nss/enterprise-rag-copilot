"""FastAPI application. Handlers validate input and call services; no model call happens here."""

import logging
import threading
from contextlib import asynccontextmanager
from datetime import date
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader, HTTPBearer
from starlette.exceptions import HTTPException

from . import db, schemas, security, services
from .config import settings
from .security import AppError, Principal

log = logging.getLogger("copilot")


def setup_logging() -> None:
    folder = Path(settings.state_dir) / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    log.setLevel(logging.INFO)
    log.propagate = False
    log.handlers.clear()
    for handler in (RotatingFileHandler(folder / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"),
                    logging.StreamHandler()):
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        handler.addFilter(security.RedactingFilter())
        log.addHandler(handler)


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET must have at least 32 characters. Run setup.ps1 to create .env.")
    db.init_db()
    if not services.try_seed():
        # The process stays alive but "not ready" and keeps trying, e.g. while the vector store is starting.
        threading.Thread(target=services.seed_until_ready, daemon=True).start()
    yield
    services.store.close()


app = FastAPI(title="Enterprise RAG Copilot", version="1.0.0", lifespan=lifespan, docs_url="/docs",
              openapi_url="/api/v1/openapi.json",
              description="Permission-aware question answering for Northwind Retail and Northwind Logistics.")


def error(request: Request, status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"request_id": request.state.request_id, "error": {"code": code, "message": message}}, status)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request.state.request_id = db.new_id("req")
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error request_id=%s", request.state.request_id)
        response = error(request, 500, "internal_error", "Something went wrong. Please try again.")
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    log.info("%s %s %s request_id=%s", request.method, request.url.path, response.status_code, request.state.request_id)
    return response


app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_methods=["*"],
                   allow_headers=["Authorization", "Content-Type", "X-API-Key"], expose_headers=["X-Request-ID"])


@app.exception_handler(AppError)
async def app_error(request: Request, exc: AppError):
    return error(request, exc.status, exc.code, exc.message)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return error(request, exc.status_code, "http_error", str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    text = "; ".join(f"{'.'.join(str(p) for p in e['loc'] if p != 'body')}: {e['msg']}" for e in exc.errors())
    return error(request, 422, "invalid_request", text)


bearer_scheme = HTTPBearer(auto_error=False, description="Token from POST /api/v1/auth/login")
key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False, description="Key of a service client")


def current_user(request: Request, bearer=Depends(bearer_scheme), key=Depends(key_scheme)) -> Principal:
    user = security.authenticate(bearer.credentials if bearer else None, key)
    security.limiter.check(user.user_id, settings.rate_limit_per_minute)
    return user


def allow(permission: str):
    def check(request: Request, user: Annotated[Principal, Depends(current_user)]) -> Principal:
        security.require(user, permission, request.state.request_id)
        return user

    return Depends(check)


async def read_upload(file: UploadFile) -> bytes:
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "file_too_large", f"The file is larger than {settings.max_upload_mb} MB.")
    if not data:
        raise AppError(422, "empty_file", "The file is empty.")
    return data


def check_title(title: str) -> str:
    title = title.strip()
    if not services.valid_title(title) or security.is_attack(title):
        raise AppError(422, "invalid_title", "The title must be 3 to 100 normal characters.")
    return title


ERRORS = {c: {"model": schemas.ErrorResponse} for c in (401, 403, 404, 409, 413, 415, 422, 429, 503)}
api = APIRouter(prefix="/api/v1", responses=ERRORS)


@api.get("/health", response_model=schemas.HealthResponse, tags=["Health"],
         responses={503: {"model": schemas.HealthResponse}})
def health(request: Request, check: Literal["liveness", "readiness"] = "readiness"):
    status, label, checks = services.health(check)
    return JSONResponse({"request_id": request.state.request_id, "status": label, "checks": checks}, status)


@api.post("/auth/login", response_model=schemas.LoginResponse, tags=["Sign in"])
def login(request: Request, body: schemas.LoginRequest):
    host = request.client.host if request.client else "unknown"
    security.limiter.check(f"login:{host}:{body.user_id}", settings.login_limit_per_minute)
    token, user = security.login(body.user_id, body.password)
    return {"request_id": request.state.request_id, "access_token": token, "user": user.__dict__}


@api.post("/chat", response_model=schemas.ChatResponse, tags=["Chat"])
def chat(request: Request, body: schemas.ChatRequest, user: Principal = allow("chat")):
    return services.ask(user, body.question, request.state.request_id)


@api.get("/chat", response_model=schemas.ConversationList, tags=["Chat"])
def chat_history(request: Request, user: Principal = allow("chat")):
    return {"request_id": request.state.request_id, "items": services.history(user)}


@api.get("/chat/{answer_id}", response_model=schemas.ChatResponse, tags=["Chat"])
def chat_answer(answer_id: str, user: Principal = allow("chat")):
    """Check one of your own answers, for example after a review. request_id is the ID of that answer."""
    return services.get_answer(user, answer_id)


@api.post("/feedback", response_model=schemas.FeedbackResponse, status_code=201, tags=["Feedback"])
def feedback(request: Request, body: schemas.FeedbackRequest, user: Principal = allow("feedback")):
    rid = request.state.request_id
    feedback_id = services.give_feedback(user, body.request_id, body.rating, body.comment, rid)
    return {"request_id": rid, "feedback_id": feedback_id, "answer_request_id": body.request_id,
            "message": "Thank you. Your feedback has been recorded."}


@api.get("/documents", response_model=schemas.DocumentList, tags=["Documents"])
def documents(request: Request, user: Principal = allow("documents:read")):
    return {"request_id": request.state.request_id, "items": services.list_documents(user)}


@api.post("/documents", response_model=schemas.DocumentResult, status_code=201, tags=["Documents"])
def upload(request: Request, file: Annotated[UploadFile, File()], title: Annotated[str, Form()],
           department: Annotated[Literal["HR", "Finance", "IT", "Operations", "Legal"], Form()],
           access_level: Annotated[schemas.AccessLevel, Form()] = "All staff",
           effective_from: Annotated[date | None, Form()] = None, user: Principal = allow("documents:write"),
           data: bytes = Depends(read_upload)):
    rid = request.state.request_id
    return {"request_id": rid, **services.create_document(user, file.filename or "", data, check_title(title),
                                                          department, access_level, effective_from, rid)}


@api.put("/documents/{doc_id}", response_model=schemas.DocumentResult, tags=["Documents"])
def update(request: Request, doc_id: str, file: Annotated[UploadFile, File()],
           title: Annotated[str | None, Form()] = None, access_level: Annotated[schemas.AccessLevel | None, Form()] = None,
           effective_from: Annotated[date | None, Form()] = None, user: Principal = allow("documents:write"),
           data: bytes = Depends(read_upload)):
    rid = request.state.request_id
    return {"request_id": rid, **services.update_document(user, doc_id, file.filename or "", data,
                                                          check_title(title) if title else None, access_level,
                                                          effective_from, rid)}


@api.delete("/documents/{doc_id}", response_model=schemas.DocumentResult, tags=["Documents"])
def delete(request: Request, doc_id: str, user: Principal = allow("documents:write")):
    rid = request.state.request_id
    return {"request_id": rid, **services.delete_document(user, doc_id, rid)}


@api.get("/reviews", response_model=schemas.ReviewList, tags=["Reviews"])
def reviews(request: Request, include_decided: bool = False, user: Principal = allow("reviews")):
    return {"request_id": request.state.request_id, "items": services.list_reviews(user, include_decided)}


@api.post("/reviews/{review_id}", response_model=schemas.ReviewResult, tags=["Reviews"])
def decide(request: Request, review_id: str, body: schemas.ReviewDecision, user: Principal = allow("reviews")):
    rid = request.state.request_id
    label, answer = services.decide_review(user, review_id, body.decision, body.final_answer, body.reason, rid)
    return {"request_id": rid, "review_id": review_id, "decision": label, "final_answer": answer}


@api.get("/audit", response_model=schemas.AuditList, tags=["Audit and monitoring"])
def audit(request: Request, limit: Annotated[int, Query(ge=1, le=500)] = 100, user: Principal = allow("audit")):
    return {"request_id": request.state.request_id, "items": services.audit_log(user, limit)}


@api.get("/monitoring", response_model=schemas.MonitoringResponse, tags=["Audit and monitoring"])
def monitoring(request: Request, user: Principal = allow("monitoring")):
    return {"request_id": request.state.request_id, **services.monitoring(user)}


@api.get("/monitoring/requests/{answer_id}", response_model=schemas.TraceResponse, tags=["Audit and monitoring"])
def trace(request: Request, answer_id: str, user: Principal = allow("monitoring")):
    return {"request_id": request.state.request_id, "trace": services.trace(user, answer_id)}


app.include_router(api)