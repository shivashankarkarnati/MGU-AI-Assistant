import asyncio
import hashlib
import json
import logging
import os
import re
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Awaitable, Callable, Literal, Optional

from dotenv import load_dotenv

# Load the protected environment file before importing modules that read model settings.
ROOT = Path(__file__).resolve().parents[2]
if os.name == "nt":
    _default_env_file = Path(
        os.getenv("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
    ) / "MGU-Knowledge-Assistant" / "backend.env"
else:
    _default_env_file = Path(
        os.getenv("XDG_CONFIG_HOME", str(Path.home() / ".config"))
    ) / "mgu-knowledge-assistant" / "backend.env"
_fallback_env_file = ROOT / "backend" / ".env"
ENV_FILE = Path(
    os.getenv(
        "MGU_ENV_FILE",
        str(_default_env_file if _default_env_file.exists() else _fallback_env_file),
    )
).expanduser()
load_dotenv(ENV_FILE, override=False)
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from starlette.concurrency import run_in_threadpool

from .chunking_embedding import (
    EMBEDDING_MODEL,
    EmbeddingUnavailableError,
    chunk_sections,
    embed_texts,
)
from .document_processing import extract_document
from .knowledge_base import knowledge_base_stats, replace_document_index, searchable_evidence
from .llama_generation import (
    LLMUnavailableError,
    OLLAMA_MODEL,
    OLLAMA_URL,
    generate_answer,
    generate_conversational_answer,
    generate_context_summary,
    generate_knowledge_answer,
    generate_research_answer,
    normalize_retrieval_query,
)
from .models import AuditLog, Base, Conversation, Document, Evidence, Message, Project, User
from .nlp_query import process_query, resolve_response_language, route_question
from .rag_context import build_rag_context, find_source_conflicts
from .relevance_ranking import rank_evidence
from .response import (
    ABSTENTION,
    build_non_rag_response,
    build_response,
    grounded_date_answer,
    include_supported_date_year,
    matches_grounded_date_answer,
)
from .semantic_retrieval import retrieve_semantic
from .structure_analysis import classify_document
from .web_search import search_research_web, search_university_web


DATA_DIR = ROOT / "data"
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(DATA_DIR / "uploads"))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{(DATA_DIR / 'mgu.db').as_posix()}"
JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM = "HS256"
MAX_UPLOAD_BYTES = 40 * 1024 * 1024
def _positive_env_int(name: str, default: int, minimum: int) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except ValueError:
        return default


CONTEXT_TOKEN_BUDGET = _positive_env_int("CONTEXT_TOKEN_BUDGET", 6000, 1024)
RECENT_CONTEXT_MESSAGES = _positive_env_int("RECENT_CONTEXT_MESSAGES", 16, 4)
SUMMARY_BATCH_MESSAGES = _positive_env_int("SUMMARY_BATCH_MESSAGES", 80, 20)
NORMAL_USER = "NORMAL_USER"
ADMIN = "ADMIN"
logger = logging.getLogger(__name__)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
security = HTTPBearer(auto_error=False)


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(StrictRequest):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("A valid email address is required")
        return normalized


class RegistrationRequest(Credentials):
    password: str = Field(min_length=12, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class AdminUserCreateRequest(RegistrationRequest):
    role: Literal["NORMAL_USER", "ADMIN"]


class RoleUpdateRequest(StrictRequest):
    role: Literal["NORMAL_USER", "ADMIN"]


class AccountStatusRequest(StrictRequest):
    is_active: bool


class ChatRequest(StrictRequest):
    conversation_id: Optional[int] = None
    question: str = Field(min_length=1, max_length=8000)
    response_language: Literal["auto", "english", "telugu", "hindi"] = "auto"


class ConversationTitleRequest(StrictRequest):
    title: str = Field(min_length=1, max_length=120)


class ConversationPinRequest(StrictRequest):
    is_pinned: bool


class ConversationProjectRequest(StrictRequest):
    project_id: Optional[int] = None


class ProjectCreateRequest(StrictRequest):
    name: str = Field(min_length=1, max_length=80)


class ConversationLockRequest(StrictRequest):
    password: str = Field(min_length=8, max_length=128)


class ConversationUnlockRequest(StrictRequest):
    password: str = Field(min_length=8, max_length=128)


class RAGTestRequest(StrictRequest):
    question: str = Field(min_length=1, max_length=8000)


def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    rounds = 600_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), rounds)
    return f"pbkdf2_sha256${rounds}${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        parts = encoded.split("$")
        if len(parts) == 2:
            salt, expected = parts
            rounds = 120_000
        elif len(parts) == 4 and parts[0] == "pbkdf2_sha256":
            _, round_text, salt, expected = parts
            rounds = int(round_text)
        else:
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), rounds).hex()
        return secrets.compare_digest(candidate, expected)
    except (ValueError, TypeError):
        return False


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "iat": now,
        "exp": now + timedelta(minutes=60),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _validate_settings() -> None:
    if len(JWT_SECRET.encode("utf-8")) < 32 or JWT_SECRET == "change-this-secret-in-production":
        raise RuntimeError("Set JWT_SECRET to at least 32 random bytes before starting the API")


def _document_key(filename: str) -> str:
    stem = Path(filename).stem.casefold()
    normalized = re.sub(r"[^a-z0-9]+", "-", stem).strip("-")
    return normalized or hashlib.sha256(filename.encode()).hexdigest()[:20]


def _migrate_schema() -> None:
    existing = inspect(engine)
    old_document_columns = {
        column["name"] for column in existing.get_columns("documents")
    } if existing.has_table("documents") else set()
    Base.metadata.create_all(engine)

    true_default = "1" if engine.dialect.name == "sqlite" else "TRUE"
    false_default = "0" if engine.dialect.name == "sqlite" else "FALSE"
    additions = {
        "users": {
            "is_active": f"BOOLEAN NOT NULL DEFAULT {true_default}",
            "created_by_id": "INTEGER",
        },
        "documents": {
            "document_key": "VARCHAR NOT NULL DEFAULT ''",
            "content_hash": "VARCHAR NOT NULL DEFAULT ''",
            "classification": "VARCHAR",
            "classification_confidence": "FLOAT",
            "classification_method": "VARCHAR",
            "published": f"BOOLEAN NOT NULL DEFAULT {false_default}",
            "is_current": f"BOOLEAN NOT NULL DEFAULT {false_default}",
            "embedding_model": "VARCHAR",
            "uploaded_by_id": "INTEGER",
            "published_by_id": "INTEGER",
            "indexed_at": "TIMESTAMP",
        },
        "evidence": {"embedding_model": "VARCHAR"},
        "messages": {
            "response_language": "VARCHAR",
            "response_language_label": "VARCHAR",
        },
        "audit_logs": {"actor_user_id": "INTEGER"},
        "conversations": {
            "project_id": "INTEGER",
            "is_pinned": f"BOOLEAN NOT NULL DEFAULT {false_default}",
            "closed_at": "TIMESTAMP",
            "is_locked": f"BOOLEAN NOT NULL DEFAULT {false_default}",
            "lock_password_hash": "VARCHAR",
            "lock_version": "INTEGER NOT NULL DEFAULT 0",
            "share_token_hash": "VARCHAR",
            "context_summary": "TEXT",
            "summary_through_message_id": "INTEGER",
            "summary_updated_at": "TIMESTAMP",
        },
    }

    with engine.begin() as connection:
        for table_name, columns in additions.items():
            current = {column["name"] for column in inspect(connection).get_columns(table_name)}
            for name, declaration in columns.items():
                if name not in current:
                    connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {name} {declaration}"))

        connection.execute(text("UPDATE users SET role = 'NORMAL_USER' WHERE lower(role) = 'user'"))
        connection.execute(text("UPDATE users SET role = 'ADMIN' WHERE lower(role) = 'admin'"))
        if "published" not in old_document_columns:
            connection.execute(text(
                "UPDATE documents SET active = :inactive, published = :unpublished, is_current = :not_current"
            ), {"inactive": False, "unpublished": False, "not_current": False})

        rows = connection.execute(text(
            "SELECT id, original_name FROM documents WHERE document_key = '' OR document_key IS NULL"
        )).all()
        for document_id, filename in rows:
            connection.execute(
                text("UPDATE documents SET document_key = :key WHERE id = :id"),
                {"key": _document_key(filename), "id": document_id},
            )

        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_documents_visibility "
            "ON documents(active, published, is_current, status)"
        ))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_evidence_document_location "
            "ON evidence(document_id, page_number, ordinal)"
        ))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_conversations_user_updated "
            "ON conversations(user_id, updated_at)"
        ))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_conversations_share_token_hash "
            "ON conversations(share_token_hash)"
        ))

        legacy_admin = connection.execute(text(
            "SELECT id, password_hash FROM users WHERE lower(email) = 'admin@mgu.ac.in'"
        )).first()
        if legacy_admin and verify_password("Admin@123", legacy_admin.password_hash):
            connection.execute(
                text("UPDATE users SET is_active = :inactive WHERE id = :id"),
                {"inactive": False, "id": legacy_admin.id},
            )


def _record_audit(db: Session, actor: User, action: str, details: str = "") -> None:
    db.add(AuditLog(actor_user_id=actor.id, actor=actor.email, action=action, details=details))


def _user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
    }


def _bootstrap_admin() -> None:
    if os.getenv("BOOTSTRAP_ADMIN", "").strip().lower() != "true":
        with SessionLocal() as db:
            if not db.scalar(select(User.id).where(User.role == ADMIN, User.is_active.is_(True))):
                logger.warning("No active admin exists. Configure explicit bootstrap credentials to provision one.")
        return

    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise RuntimeError("BOOTSTRAP_ADMIN requires a valid ADMIN_EMAIL")
    if len(password) < 16:
        raise RuntimeError("BOOTSTRAP_ADMIN requires an ADMIN_PASSWORD of at least 16 characters")

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user and user.role != ADMIN:
            raise RuntimeError("The configured bootstrap email already belongs to a normal user")
        if user and user.is_active:
            logger.info("Configured bootstrap admin already exists; its password was not changed.")
            return
        if user:
            user.password_hash = hash_password(password)
            user.is_active = True
            _record_audit(db, user, "admin_bootstrapped", "Re-enabled through explicit bootstrap configuration")
        else:
            user = User(
                email=email,
                name="MGU Administrator",
                password_hash=hash_password(password),
                role=ADMIN,
                is_active=True,
            )
            db.add(user)
            db.flush()
            _record_audit(db, user, "admin_bootstrapped", "Created through explicit bootstrap configuration")
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    _validate_settings()
    _migrate_schema()
    _bootstrap_admin()
    yield


app = FastAPI(title="MGU Knowledge Assistant", version="2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://mgu-knowledge-assistant.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(db_session),
) -> User:
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={"require_exp": True, "require_sub": True},
        )
        user = db.get(User, int(payload["sub"]))
    except (JWTError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is inactive or no longer exists")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != ADMIN:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return user


def require_normal_user(user: User = Depends(current_user)) -> User:
    if user.role != NORMAL_USER:
        raise HTTPException(status_code=403, detail="Normal-user access required")
    return user


def _conversation_for_user(
    conversation_id: int,
    user: User,
    db: Session,
) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if not conversation or (conversation.user_id != user.id and user.role != ADMIN):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


def _conversation_unlock_token(conversation: Conversation) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(conversation.user_id),
        "conversation_id": conversation.id,
        "lock_version": conversation.lock_version,
        "type": "conversation_unlock",
        "iat": now,
        "exp": now + timedelta(minutes=15),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _verify_conversation_unlock(conversation: Conversation, token: Optional[str]) -> None:
    if not conversation.is_locked:
        return
    if not token:
        raise HTTPException(status_code=423, detail="Conversation lock password required")
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={"require_exp": True, "require_sub": True},
        )
        valid = (
            payload.get("type") == "conversation_unlock"
            and payload.get("conversation_id") == conversation.id
            and payload.get("lock_version") == conversation.lock_version
            and int(payload.get("sub")) == conversation.user_id
        )
    except (JWTError, KeyError, TypeError, ValueError):
        valid = False
    if not valid:
        raise HTTPException(status_code=423, detail="Conversation unlock has expired or is invalid")


def _conversation_payload(conversation: Conversation, project_name: Optional[str] = None) -> dict:
    return {
        "id": conversation.id,
        "title": conversation.title,
        "is_pinned": conversation.is_pinned,
        "is_locked": conversation.is_locked,
        "is_closed": conversation.closed_at is not None,
        "project_id": conversation.project_id,
        "project_name": project_name,
        "is_shared": conversation.share_token_hash is not None,
        "created_at": conversation.created_at.isoformat() if conversation.created_at else None,
        "updated_at": conversation.updated_at.isoformat() if conversation.updated_at else None,
    }


def _record_message(
    db: Session,
    conversation: Conversation,
    role: str,
    content: str,
    workflow: str = None,
    citations=None,
    language: dict | None = None,
) -> None:
    db.add(Message(
        conversation_id=conversation.id,
        role=role,
        content=content,
        workflow=workflow,
        citations_json=json.dumps(citations or []),
        response_language=language.get("code") if language else None,
        response_language_label=language.get("label") if language else None,
    ))


def _message_context(message: Message) -> str:
    role = "User" if message.role == "user" else "Assistant"
    return f"{role}: {message.content}"


def _fit_context(summary: str, recent_messages: list[Message]) -> str:
    char_budget = CONTEXT_TOKEN_BUDGET * 4
    summary_block = f"Conversation summary:\n{summary}\n\n" if summary else ""
    available = max(0, char_budget - len(summary_block))
    selected = []
    used = 0
    for message in reversed(recent_messages):
        block = _message_context(message)
        if used + len(block) > available and selected:
            break
        if len(block) > available:
            block = block[:available]
        selected.append(block)
        used += len(block)
        if used >= available:
            break
    selected.reverse()
    recent_context = "\n".join(selected)
    if len(summary_block) + len(recent_context) > char_budget:
        summary_block = summary_block[:max(0, char_budget - len(recent_context))]
    return (summary_block + recent_context)[-char_budget:]


async def _conversation_history(
    db: Session,
    conversation: Conversation | None,
    emit: Optional[Callable[[str], Awaitable[None]]] = None,
) -> tuple[str, str]:
    if not conversation:
        return "", ""
    recent_messages = list(db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc())
        .limit(RECENT_CONTEXT_MESSAGES)
    ).all())
    recent_messages.reverse()
    summary_block = (
        f"Conversation summary:\n{conversation.context_summary}\n\n"
        if conversation.context_summary else ""
    )
    raw_history = summary_block + "\n".join(_message_context(message) for message in recent_messages)
    message_count = db.scalar(
        select(func.count(Message.id))
        .where(Message.conversation_id == conversation.id)
    ) or 0
    if message_count <= RECENT_CONTEXT_MESSAGES or not recent_messages:
        return _fit_context(conversation.context_summary or "", recent_messages), ""

    oldest_recent_id = recent_messages[0].id
    summary_through = conversation.summary_through_message_id or 0
    old_character_count = db.scalar(
        select(func.coalesce(func.sum(func.length(Message.content)), 0))
        .where(
            Message.conversation_id == conversation.id,
            Message.id > summary_through,
            Message.id < oldest_recent_id,
        )
    ) or 0
    if len(raw_history) + old_character_count <= CONTEXT_TOKEN_BUDGET * 4:
        return _fit_context(conversation.context_summary or "", recent_messages), ""

    old_messages = list(db.scalars(
        select(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.id > summary_through,
            Message.id < oldest_recent_id,
        )
        .order_by(Message.id)
        .limit(SUMMARY_BATCH_MESSAGES)
    ).all())
    if not old_messages:
        return _fit_context(conversation.context_summary or "", recent_messages), ""

    if emit:
        await emit("Summarizing conversation...")
    try:
        summary = await generate_context_summary(
            conversation.context_summary or "",
            [
                {"role": message.role, "content": message.content}
                for message in old_messages
            ],
        )
        conversation.context_summary = summary
        conversation.summary_through_message_id = old_messages[-1].id
        conversation.summary_updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        return _fit_context(summary, recent_messages), ""
    except LLMUnavailableError as exc:
        logger.warning("Conversation summarization failed for conversation %s: %s", conversation.id, exc)
        warning = "Conversation summarization was unavailable; using recent messages."
        if emit:
            await emit(warning)
        return _fit_context(conversation.context_summary or "", recent_messages), warning


def _retrieve_and_build(
    question: str,
    evidence_rows: list[Evidence],
    retrieval_query: str | None = None,
) -> tuple[dict, list[dict], dict]:
    query = process_query(retrieval_query or question)
    query["original"] = retrieval_query or question
    candidates = retrieve_semantic(query, evidence_rows)
    ranked = rank_evidence(query, candidates)
    context = build_rag_context(ranked, evidence_rows, query=query)
    return query, ranked, context


def _hybrid_abstention(question: str, status: str) -> dict:
    return {
        "answer": (
            "I could not verify this information in the published MGU documents or retrieved "
            "external sources. Please try again later."
        ),
        "citations": [],
        "workflow": "hybrid_university",
        "intent": process_query(question)["intent"],
        "abstained": True,
        "conflicts": [],
        "relevance_score": 0.0,
        "confidence_score": 0.0,
        "confidence_note": "No verified university evidence was available for this response.",
        "web_search_status": status,
    }


async def _answer_hybrid_question(
    question: str,
    db: Session,
    history: str = "",
    emit: Optional[Callable[[str], Awaitable[None]]] = None,
    workflow: str = "hybrid_university",
    retrieval_query: str | None = None,
    language: dict | None = None,
) -> dict:
    async def status(message: str) -> None:
        if emit:
            await emit(message)

    query = process_query(retrieval_query or question)
    retrieval_query = question
    retrieval_warning = ""
    if language and language.get("code") != "english":
        await status("Normalizing multilingual query...")
        try:
            retrieval_query = await normalize_retrieval_query(question, language)
        except LLMUnavailableError as exc:
            logger.warning("Multilingual query normalization failed: %s", exc)
            retrieval_warning = "Multilingual query normalization was unavailable; using the original query."
    rag = {"context": "", "sources": [], "conflicts": []}
    await status("Searching university documents...")
    evidence_rows = searchable_evidence(db)
    if evidence_rows:
        try:
            query, _, rag = await run_in_threadpool(
                _retrieve_and_build,
                question,
                evidence_rows,
                retrieval_query,
            )
        except EmbeddingUnavailableError:
            logger.warning("Hybrid request continued without internal retrieval; embeddings unavailable.")

    await status("Searching official web sources...")
    web_result = await search_university_web(question, start_number=len(rag["sources"]) + 1)
    sources = rag["sources"] + web_result.sources
    if not sources:
        result = _hybrid_abstention(question, web_result.status)
        result["workflow"] = workflow
        if retrieval_warning:
            result["retrieval_query_warning"] = retrieval_warning
        return result

    conflicts = find_source_conflicts(sources)
    if conflicts:
        await status("Comparing and verifying information...")
        result = build_response(
            "",
            sources,
            conflicts,
            workflow,
            query["intent"],
            abstained=True,
        )
    else:
        await status("Comparing and verifying information...")
        context_parts = []
        if history:
            context_parts.append(f"Conversation context (for resolving follow-ups; not evidence):\n{history}")
        if rag["context"]:
            context_parts.append(rag["context"])
        context_parts.extend(
            (
                f"[Source {source['source_number']}: {source['source_label']} - "
                f"{source['document_name']} ({source['url']}); retrieved {source['retrieved_at']}"
                f"{', page ' + str(source['page_number']) if source.get('page_number') else ''}]\n"
                f"{source['text']}"
            )
            for source in web_result.sources
        )
        try:
            await status("Generating answer...")
            if workflow == "mixed_query":
                if language and language.get("code") != "english":
                    answer = await generate_answer(
                        question,
                        "\n\n".join(context_parts),
                        sources,
                        conflicts,
                        allow_general_knowledge=True,
                        language=language,
                    )
                else:
                    answer = await generate_answer(
                        question,
                        "\n\n".join(context_parts),
                        sources,
                        conflicts,
                        allow_general_knowledge=True,
                    )
            else:
                if language and language.get("code") != "english":
                    answer = await generate_answer(
                        question,
                        "\n\n".join(context_parts),
                        sources,
                        conflicts,
                        language=language,
                    )
                else:
                    answer = await generate_answer(
                        question,
                        "\n\n".join(context_parts),
                        sources,
                        conflicts,
                    )
        except LLMUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        if query["intent"] == "date_lookup":
            answer = include_supported_date_year(answer, sources)
            grounded_answer = grounded_date_answer(question, sources)
            if grounded_answer and not matches_grounded_date_answer(answer, grounded_answer):
                answer = grounded_answer
        result = build_response(
            answer,
            sources,
            conflicts,
            workflow,
            query["intent"],
            allow_uncited_general=workflow == "mixed_query",
        )

    result["web_search_status"] = web_result.status
    if retrieval_warning:
        result["retrieval_query_warning"] = retrieval_warning
    if web_result.status != "ok" and rag["sources"] and not result["abstained"]:
        result["answer"] = (
            "External sources were unavailable, so this answer is limited to the cited "
            f"published MGU documents. {result['answer']}"
        )
    return result


async def _answer_web_research(
    question: str,
    history: str = "",
    emit: Optional[Callable[[str], Awaitable[None]]] = None,
    language: dict | None = None,
) -> dict:
    async def status(message: str) -> None:
        if emit:
            await emit(message)

    await status("Searching the web...")
    web_result = await search_research_web(question)
    if not web_result.sources:
        return {
            "answer": (
                "I could not verify this information from the available external sources. "
                "Please try again later or provide a more specific topic."
            ),
            "citations": [],
            "workflow": "web_research",
            "intent": process_query(question)["intent"],
            "abstained": True,
            "conflicts": [],
            "relevance_score": 0.0,
            "confidence_score": 0.0,
            "confidence_note": "No verified external evidence was available for this response.",
            "web_search_status": web_result.status,
        }
    await status("Reading relevant sources...")
    conflicts = find_source_conflicts(web_result.sources)
    await status("Analyzing information...")
    try:
        await status("Preparing your answer...")
        if language and language.get("code") != "english":
            answer = await generate_research_answer(
                question,
                web_result.sources,
                history,
                language,
            )
        else:
            answer = await generate_research_answer(
                question,
                web_result.sources,
                history,
            )
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    result = build_response(
        answer,
        web_result.sources,
        conflicts,
        "web_research",
        process_query(question)["intent"],
    )
    result["web_search_status"] = web_result.status
    return result


async def _answer_question(
    question: str,
    db: Session,
    history: str = "",
    emit: Optional[Callable[[str], Awaitable[None]]] = None,
    language: dict | None = None,
) -> dict:
    route = route_question(question, history)

    async def status(message: str) -> None:
        if emit:
            await emit(message)

    if route == "clarification":
        return build_non_rag_response(
            "Could you clarify what you mean? For official MGU information, include the relevant "
            "programme, semester, document, or topic.",
            "clarification",
            "clarification",
        )
    if route in {"hybrid_university", "mixed_query"}:
        retrieval_query = question
        retrieval_warning = ""
        if language and language.get("code") != "english":
            await status("Normalizing multilingual query...")
            try:
                retrieval_query = await normalize_retrieval_query(question, language)
            except LLMUnavailableError as exc:
                logger.warning("Multilingual query normalization failed: %s", exc)
                retrieval_warning = (
                    "Multilingual query normalization was unavailable; using the original query."
                )
        result = await _answer_hybrid_question(
            question,
            db,
            history,
            emit,
            workflow=route,
            retrieval_query=retrieval_query,
            language=language,
        )
        if retrieval_warning:
            result["retrieval_query_warning"] = retrieval_warning
        return result
    if route == "web_research":
        return await _answer_web_research(question, history, emit, language)
    if route == "general_conversation":
        await status("Thinking...")
        try:
            if language and language.get("code") != "english":
                answer = (
                    await generate_conversational_answer(question, history, language)
                    if history else await generate_conversational_answer(question, language=language)
                )
            else:
                answer = (
                    await generate_conversational_answer(question, history)
                    if history else await generate_conversational_answer(question)
                )
        except LLMUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return build_non_rag_response(answer, "general_conversation", "conversation")
    if route == "general_knowledge":
        await status("Thinking...")
        try:
            if language and language.get("code") != "english":
                answer = await generate_knowledge_answer(question, history, language)
            else:
                answer = await generate_knowledge_answer(question, history)
        except LLMUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return build_non_rag_response(answer, "general_knowledge", "general_knowledge")

    workflow = "university_rag"
    query = process_query(question)
    retrieval_query = question
    retrieval_warning = ""
    if language and language.get("code") != "english":
        await status("Normalizing multilingual query...")
        try:
            retrieval_query = await normalize_retrieval_query(question, language)
        except LLMUnavailableError as exc:
            logger.warning("Multilingual query normalization failed: %s", exc)
            retrieval_warning = "Multilingual query normalization was unavailable; using the original query."
    await status("Searching university documents...")
    evidence_rows = searchable_evidence(db)
    if not evidence_rows:
        await status("Searching official web sources...")
        web_result = await search_university_web(question)
        if web_result.sources:
            await status("Analyzing official sources...")
            await status("Generating answer...")
            if language and language.get("code") != "english":
                answer = await generate_answer(
                    question,
                    "",
                    web_result.sources,
                    [],
                    language=language,
                )
            else:
                answer = await generate_answer(
                    question,
                    "",
                    web_result.sources,
                    [],
                )
            result = build_response(answer, web_result.sources, [], workflow, query["intent"])
            result["web_search_status"] = web_result.status
            if retrieval_warning:
                result["retrieval_query_warning"] = retrieval_warning
            return result
        return {
            **build_response(ABSTENTION, [], [], workflow, query["intent"], abstained=True),
            "web_search_status": web_result.status,
        }

    try:
        query, _, rag = await run_in_threadpool(
            _retrieve_and_build,
            question,
            evidence_rows,
            retrieval_query,
        )
        if not rag["sources"]:
            await status("Searching official web sources...")
            web_result = await search_university_web(question)
            if web_result.sources:
                await status("Analyzing official sources...")
                await status("Generating answer...")
                if language and language.get("code") != "english":
                    answer = await generate_answer(
                        question,
                        "",
                        web_result.sources,
                        [],
                        language=language,
                    )
                else:
                    answer = await generate_answer(
                        question,
                        "",
                        web_result.sources,
                        [],
                    )
                result = build_response(answer, web_result.sources, [], workflow, query["intent"])
                result["web_search_status"] = web_result.status
                if retrieval_warning:
                    result["retrieval_query_warning"] = retrieval_warning
                return result
            return {
                **build_response(ABSTENTION, [], [], workflow, query["intent"], abstained=True),
                "web_search_status": web_result.status,
            }
        if rag["conflicts"]:
            await status("Analyzing retrieved evidence...")
            return build_response("", rag["sources"], rag["conflicts"], workflow, query["intent"], abstained=True)
        await status("Analyzing retrieved evidence...")
        evidence_context = rag["context"]
        if history:
            evidence_context = (
                f"Conversation context (for resolving follow-ups; not evidence):\n{history}\n\n"
                f"{evidence_context}"
            )
        await status("Generating answer...")
        if language and language.get("code") != "english":
            answer = await generate_answer(
                question,
                evidence_context,
                rag["sources"],
                rag["conflicts"],
                language=language,
            )
        else:
            answer = await generate_answer(
                question,
                evidence_context,
                rag["sources"],
                rag["conflicts"],
            )
        if query["intent"] == "date_lookup":
            answer = include_supported_date_year(answer, rag["sources"])
            grounded_answer = grounded_date_answer(question, rag["sources"])
            if grounded_answer and not matches_grounded_date_answer(answer, grounded_answer):
                answer = grounded_answer
    except EmbeddingUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    result = build_response(answer, rag["sources"], rag["conflicts"], workflow, query["intent"])
    if retrieval_warning:
        result["retrieval_query_warning"] = retrieval_warning
    return result


def _document_payload(document: Document) -> dict:
    return {
        "id": document.id,
        "name": document.original_name,
        "document_key": document.document_key,
        "content_hash": document.content_hash,
        "document_type": document.document_type,
        "classification": document.classification,
        "classification_confidence": document.classification_confidence,
        "classification_method": document.classification_method,
        "version": document.version,
        "status": document.status,
        "active": document.active,
        "published": document.published,
        "is_current": document.is_current,
        "embedding_model": document.embedding_model,
        "page_count": document.page_count,
        "error": document.error,
        "created_at": document.created_at.isoformat() if document.created_at else None,
        "indexed_at": document.indexed_at.isoformat() if document.indexed_at else None,
    }


def _safe_document_path(document: Document) -> Path:
    path = Path(document.file_path).resolve()
    if UPLOAD_DIR not in path.parents:
        raise HTTPException(status_code=404, detail="Document file not found")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found")
    return path


def _index_file(path: Path, document_type: str) -> tuple[list[dict], list[list[float]], int, dict]:
    sections, page_count = extract_document(str(path))
    chunks = chunk_sections(sections)
    if not chunks:
        raise ValueError("No readable text was extracted from this document")
    vectors = embed_texts([chunk["text"] for chunk in chunks])
    extracted_text = "\n".join(chunk["text"] for chunk in chunks)
    classification = classify_document(extracted_text, document_type)
    return chunks, vectors, page_count, classification


def _document_by_id(document_id: int, db: Session) -> Document:
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


def _check_last_admin(db: Session, user: User, target: User, new_role: str = None, active: bool = None) -> None:
    removes_admin = target.role == ADMIN and (
        new_role == NORMAL_USER or active is False
    )
    if removes_admin and target.is_active:
        active_admins = db.scalar(select(User.id).where(
            User.role == ADMIN,
            User.is_active.is_(True),
            User.id != target.id,
        ).limit(1))
        if not active_admins:
            raise HTTPException(status_code=409, detail="The last active administrator cannot be demoted or deactivated")
    if user.id == target.id and new_role is not None:
        raise HTTPException(status_code=409, detail="Administrators cannot change their own role")
    if user.id == target.id and active is False:
        raise HTTPException(status_code=409, detail="Administrators cannot deactivate their own account")

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "ollama_url": OLLAMA_URL,
        "ollama_model": OLLAMA_MODEL,
        "embedding_model": EMBEDDING_MODEL,
    }

@app.post("/api/auth/login")
def login(request: Credentials, db: Session = Depends(db_session)):
    user = db.scalar(select(User).where(User.email == request.email))
    if not user or not user.is_active or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    if not user.password_hash.startswith("pbkdf2_sha256$600000$"):
        user.password_hash = hash_password(request.password)
    _record_audit(db, user, "login", "Successful login")
    db.commit()
    return {
        "access_token": create_token(user),
        "token_type": "bearer",
        "user": _user_payload(user),
    }


@app.post("/api/auth/register", status_code=201)
def register(request: RegistrationRequest, db: Session = Depends(db_session)):
    if db.scalar(select(User.id).where(User.email == request.email)):
        raise HTTPException(status_code=409, detail="An account already exists with this email")
    user = User(
        email=request.email,
        name=request.name.strip(),
        password_hash=hash_password(request.password),
        role=NORMAL_USER,
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
        _record_audit(db, user, "user_registered", "Public registration")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account already exists with this email") from exc
    db.refresh(user)
    return {
        "access_token": create_token(user),
        "token_type": "bearer",
        "user": _user_payload(user),
    }


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return _user_payload(user)


@app.get("/api/conversations")
def conversations(user: User = Depends(require_normal_user), db: Session = Depends(db_session)):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
    ).all()
    return [_conversation_payload(row, row.project.name if row.project else None) for row in rows]


@app.get("/api/conversations/{conversation_id}")
def conversation(
    conversation_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
    conversation_unlock: Optional[str] = Header(default=None, alias="X-Conversation-Unlock"),
):
    row = _conversation_for_user(conversation_id, user, db)
    _verify_conversation_unlock(row, conversation_unlock)
    messages = db.scalars(
        select(Message).where(Message.conversation_id == row.id).order_by(Message.created_at)
    ).all()
    return {
        **_conversation_payload(row, row.project.name if row.project else None),
        "messages": [{
            "id": message.id,
            "role": message.role,
            "content": message.content,
            "workflow": message.workflow,
            "citations": json.loads(message.citations_json) if message.citations_json else [],
            "response_language": message.response_language,
            "response_language_label": message.response_language_label,
        } for message in messages],
    }


@app.patch("/api/conversations/{conversation_id}/title")
def rename_conversation(
    conversation_id: int,
    request: ConversationTitleRequest,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    title = request.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Conversation title is required")
    conversation.title = title
    conversation.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return _conversation_payload(conversation, conversation.project.name if conversation.project else None)


@app.patch("/api/conversations/{conversation_id}/pin")
def pin_conversation(
    conversation_id: int,
    request: ConversationPinRequest,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    conversation.is_pinned = request.is_pinned
    db.commit()
    return _conversation_payload(conversation, conversation.project.name if conversation.project else None)


@app.post("/api/conversations/{conversation_id}/close")
def close_conversation(
    conversation_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    conversation.closed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return _conversation_payload(conversation, conversation.project.name if conversation.project else None)


@app.post("/api/conversations/{conversation_id}/reopen")
def reopen_conversation(
    conversation_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    conversation.closed_at = None
    db.commit()
    return _conversation_payload(conversation, conversation.project.name if conversation.project else None)


@app.delete("/api/conversations/{conversation_id}", status_code=200)
def delete_conversation(
    conversation_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    db.delete(conversation)
    db.commit()
    return {"deleted": True}


@app.get("/api/projects")
def projects(user: User = Depends(require_normal_user), db: Session = Depends(db_session)):
    rows = db.scalars(select(Project).where(Project.user_id == user.id).order_by(Project.name)).all()
    return [{"id": row.id, "name": row.name} for row in rows]


@app.post("/api/projects", status_code=201)
def create_project(
    request: ProjectCreateRequest,
    user: User = Depends(require_normal_user),
    db: Session = Depends(db_session),
):
    name = request.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Project name is required")
    if db.scalar(select(Project.id).where(Project.user_id == user.id, Project.name == name)):
        raise HTTPException(status_code=409, detail="A project with this name already exists")
    project = Project(user_id=user.id, name=name)
    db.add(project)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A project with this name already exists") from exc
    db.refresh(project)
    return {"id": project.id, "name": project.name}


@app.patch("/api/conversations/{conversation_id}/project")
def move_conversation_to_project(
    conversation_id: int,
    request: ConversationProjectRequest,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    project = None
    if request.project_id is not None:
        project = db.get(Project, request.project_id)
        if not project or project.user_id != conversation.user_id:
            raise HTTPException(status_code=400, detail="Invalid project")
    conversation.project_id = project.id if project else None
    db.commit()
    return _conversation_payload(conversation, project.name if project else None)


@app.post("/api/conversations/{conversation_id}/lock")
def lock_conversation(
    conversation_id: int,
    request: ConversationLockRequest,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    if conversation.is_locked:
        raise HTTPException(status_code=409, detail="Conversation is already locked")
    conversation.is_locked = True
    conversation.lock_password_hash = hash_password(request.password)
    conversation.lock_version += 1
    conversation.share_token_hash = None
    db.commit()
    return _conversation_payload(conversation, conversation.project.name if conversation.project else None)


@app.post("/api/conversations/{conversation_id}/unlock")
def unlock_conversation(
    conversation_id: int,
    request: ConversationUnlockRequest,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    if not conversation.is_locked:
        raise HTTPException(status_code=409, detail="Conversation is not locked")
    if not verify_password(request.password, conversation.lock_password_hash or ""):
        raise HTTPException(status_code=401, detail="Incorrect conversation lock password")
    conversation.is_locked = False
    conversation.lock_password_hash = None
    conversation.lock_version += 1
    db.commit()
    return _conversation_payload(conversation, conversation.project.name if conversation.project else None)


@app.post("/api/conversations/{conversation_id}/access")
def access_locked_conversation(
    conversation_id: int,
    request: ConversationUnlockRequest,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    if not conversation.is_locked:
        raise HTTPException(status_code=409, detail="Conversation is not locked")
    if not verify_password(request.password, conversation.lock_password_hash or ""):
        raise HTTPException(status_code=401, detail="Incorrect conversation lock password")
    return {"unlock_token": _conversation_unlock_token(conversation)}


@app.post("/api/conversations/{conversation_id}/share")
def share_conversation(
    conversation_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    if conversation.is_locked:
        raise HTTPException(status_code=409, detail="Unlock the conversation before sharing it")
    share_token = secrets.token_urlsafe(32)
    conversation.share_token_hash = hashlib.sha256(share_token.encode()).hexdigest()
    db.commit()
    return {"share_token": share_token}


@app.delete("/api/conversations/{conversation_id}/share")
def revoke_conversation_share(
    conversation_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    conversation = _conversation_for_user(conversation_id, user, db)
    conversation.share_token_hash = None
    db.commit()
    return {"revoked": True}


@app.get("/api/shared/{share_token}")
def shared_conversation(share_token: str, db: Session = Depends(db_session)):
    token_hash = hashlib.sha256(share_token.encode()).hexdigest()
    conversation = db.scalar(select(Conversation).where(Conversation.share_token_hash == token_hash))
    if not conversation or conversation.is_locked:
        raise HTTPException(status_code=404, detail="Shared conversation not found")
    messages = db.scalars(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at)
    ).all()
    return {
        "title": conversation.title,
        "messages": [{
            "role": message.role,
            "content": message.content,
            "workflow": message.workflow,
            "citations": json.loads(message.citations_json) if message.citations_json else [],
            "response_language": message.response_language,
            "response_language_label": message.response_language_label,
        } for message in messages],
    }


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    user: User = Depends(require_normal_user),
    db: Session = Depends(db_session),
    conversation_unlock: Optional[str] = Header(default=None, alias="X-Conversation-Unlock"),
):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required")
    conversation = _conversation_for_user(request.conversation_id, user, db) if request.conversation_id else None
    if conversation:
        _verify_conversation_unlock(conversation, conversation_unlock)

    created = conversation is None
    if created:
        conversation = Conversation(user_id=user.id, title=question[:60])
        db.add(conversation)
        db.flush()
    language = resolve_response_language(request.response_language, question)
    history, context_warning = await _conversation_history(db, conversation)
    try:
        result = await _answer_question(question, db, history, language=language)
    except HTTPException:
        db.rollback()
        raise
    _record_message(db, conversation, "user", question, language=language)
    _record_message(
        db,
        conversation,
        "assistant",
        result["answer"],
        result["workflow"],
        result["citations"],
        language,
    )
    conversation.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    result["response_language"] = language["code"]
    result["response_language_label"] = language["label"]
    result["response_language_style"] = language["style"]
    if context_warning:
        result["context_warning"] = context_warning
    return {
        "conversation_id": conversation.id,
        "route": route_question(question, history),
        **result,
    }


def _sse_event(event_type: str, payload: dict) -> str:
    return f"data: {json.dumps({'type': event_type, **payload}, ensure_ascii=False)}\n\n"


@app.post("/api/chat/stream")
async def chat_stream(
    request: ChatRequest,
    user: User = Depends(require_normal_user),
    db: Session = Depends(db_session),
    conversation_unlock: Optional[str] = Header(default=None, alias="X-Conversation-Unlock"),
):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required")
    conversation = _conversation_for_user(request.conversation_id, user, db) if request.conversation_id else None
    if conversation:
        _verify_conversation_unlock(conversation, conversation_unlock)

    created = conversation is None
    if created:
        conversation = Conversation(user_id=user.id, title=question[:60])
        db.add(conversation)
        db.flush()
    async def events():
        try:
            status_queue = asyncio.Queue()

            async def emit(message: str) -> None:
                await status_queue.put(message)

            async def produce():
                try:
                    language = resolve_response_language(request.response_language, question)
                    history, context_warning = await _conversation_history(db, conversation, emit)
                    route = route_question(question, history)
                    result = await _answer_question(
                        question,
                        db,
                        history,
                        emit,
                        language,
                    )
                    _record_message(db, conversation, "user", question, language=language)
                    _record_message(
                        db,
                        conversation,
                        "assistant",
                        result["answer"],
                        result["workflow"],
                        result["citations"],
                        language,
                    )
                    conversation.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                    db.commit()
                    result["response_language"] = language["code"]
                    result["response_language_label"] = language["label"]
                    result["response_language_style"] = language["style"]
                    if context_warning:
                        result["context_warning"] = context_warning
                    await status_queue.put(("result", route, result))
                except HTTPException as exc:
                    db.rollback()
                    await status_queue.put(("error", exc.detail))
                except Exception:
                    db.rollback()
                    logger.exception("Streaming chat request failed")
                    await status_queue.put(("error", "The assistant could not complete this response."))

            task = asyncio.create_task(produce())
            try:
                while True:
                    item = await status_queue.get()
                    if isinstance(item, tuple):
                        event_type = item[0]
                        if event_type == "error":
                            yield _sse_event("error", {"message": item[1]})
                            break
                        _, route, result = item
                        yield _sse_event("result", {
                            "conversation_id": conversation.id,
                            "route": route,
                            **result,
                        })
                        break
                    yield _sse_event("status", {"message": item})
            finally:
                await task
        except HTTPException as exc:
            db.rollback()
            yield _sse_event("error", {"message": exc.detail})
        except Exception:
            db.rollback()
            logger.exception("Streaming chat request failed")
            yield _sse_event("error", {"message": "The assistant could not complete this response."})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/chat/attachment", dependencies=[Depends(require_normal_user)])
async def reject_private_knowledge_upload():
    raise HTTPException(
        status_code=403,
        detail="University answers can only use documents published in the central MGU knowledge base.",
    )


@app.get("/api/documents", dependencies=[Depends(require_admin)])
def list_documents(db: Session = Depends(db_session)):
    rows = db.scalars(select(Document).order_by(Document.document_key, Document.created_at.desc())).all()
    return [_document_payload(row) for row in rows]


@app.post("/api/admin/documents", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form("other"),
    version: str = Form("1"),
    user: User = Depends(require_admin),
    db: Session = Depends(db_session),
):
    suffix = Path(file.filename or "upload").suffix.lower()
    if suffix not in (".pdf", ".docx", ".txt", ".md"):
        raise HTTPException(status_code=400, detail="Supported formats: PDF, DOCX, TXT, and Markdown")
    if document_type not in {"regulation", "circular", "notice", "examination", "course", "other"}:
        raise HTTPException(status_code=400, detail="Unsupported document type")
    version = version.strip()
    if not version or len(version) > 40:
        raise HTTPException(status_code=400, detail="Version must contain 1 to 40 characters")
    filename = Path(file.filename or "upload").name
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Document must be 40 MB or smaller")
    digest = hashlib.sha256(content).hexdigest()
    key = _document_key(filename)
    existing = db.scalar(select(Document).where(
        Document.document_key == key,
        Document.version == version,
    ))
    if existing:
        if existing.content_hash == digest:
            return _document_payload(existing)
        raise HTTPException(
            status_code=409,
            detail=f"Version {version!r} already exists for {filename!r}; use a new version number.",
        )

    storage_name = f"{secrets.token_hex(16)}{suffix}"
    path = UPLOAD_DIR / storage_name
    path.write_bytes(content)
    document = Document(
        name=storage_name,
        original_name=filename,
        document_key=key,
        content_hash=digest,
        document_type=document_type,
        version=version,
        status="processing",
        active=False,
        published=False,
        is_current=False,
        file_path=str(path),
        uploaded_by_id=user.id,
    )
    db.add(document)
    try:
        db.commit()
        db.refresh(document)
    except IntegrityError as exc:
        db.rollback()
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="This document version was uploaded concurrently") from exc

    try:
        chunks, vectors, page_count, classification = await run_in_threadpool(
            _index_file, path, document_type
        )
        replace_document_index(db, document, chunks, vectors)
        document.page_count = page_count
        document.classification = classification["classification"]
        document.classification_confidence = classification["confidence"]
        document.classification_method = classification["method"]
        document.status = "processed"
        document.error = None
        document.indexed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        _record_audit(db, user, "document_indexed", f"Document {document.id}, version {version}")
        db.commit()
    except (OSError, RuntimeError, ValueError) as exc:
        db.rollback()
        document = db.get(Document, document.id)
        document.status = "failed"
        document.active = False
        document.published = False
        document.is_current = False
        document.error = str(exc)[:2000]
        _record_audit(db, user, "document_processing_failed", f"Document {document.id}: {exc}")
        db.commit()
        status_code = 503 if isinstance(exc, EmbeddingUnavailableError) else 422
        raise HTTPException(status_code=status_code, detail=f"Document indexing failed: {exc}") from exc
    return _document_payload(document)


@app.get("/api/admin/documents/{document_id}", dependencies=[Depends(require_admin)])
def document_metadata(
    document_id: int,
    db: Session = Depends(db_session),
):
    return _document_payload(_document_by_id(document_id, db))


@app.get("/api/admin/documents/{document_id}/preview", dependencies=[Depends(require_admin)])
def preview_document(
    document_id: int,
    db: Session = Depends(db_session),
):
    document = _document_by_id(document_id, db)
    path = _safe_document_path(document)
    media_type = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
        ".md": "text/markdown",
    }.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media_type)


@app.post("/api/admin/documents/{document_id}/publish")
def publish_document(
    document_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(db_session),
):
    document = _document_by_id(document_id, db)
    evidence_count = db.scalar(select(Evidence.id).where(Evidence.document_id == document.id).limit(1))
    if document.status != "processed" or not evidence_count:
        raise HTTPException(status_code=409, detail="Only successfully indexed documents can be published")
    if document.embedding_model != EMBEDDING_MODEL:
        raise HTTPException(status_code=409, detail="Reprocess this document with the configured embedding model before publishing")
    document.published = True
    document.published_by_id = user.id
    _record_audit(db, user, "document_published", f"Document {document.id}, version {document.version}")
    db.commit()
    return _document_payload(document)


@app.post("/api/admin/documents/{document_id}/toggle")
def toggle_document(
    document_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(db_session),
):
    document = _document_by_id(document_id, db)
    if not document.published or document.status != "processed":
        raise HTTPException(status_code=409, detail="Publish a successfully indexed document before activation")
    if document.embedding_model != EMBEDDING_MODEL:
        raise HTTPException(status_code=409, detail="Reprocess this document with the configured embedding model before activation")
    if document.active:
        document.active = False
        action = "document_deactivated"
    else:
        siblings = db.scalars(select(Document).where(
            Document.document_key == document.document_key,
            Document.id != document.id,
        )).all()
        for sibling in siblings:
            sibling.active = False
            sibling.is_current = False
        document.active = True
        document.is_current = True
        action = "document_activated"
    _record_audit(db, user, action, f"Document {document.id}, version {document.version}")
    db.commit()
    return _document_payload(document)


@app.post("/api/admin/documents/{document_id}/reprocess")
async def reprocess_document(
    document_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(db_session),
):
    document = _document_by_id(document_id, db)
    old_status = document.status
    path = _safe_document_path(document)
    try:
        chunks, vectors, page_count, classification = await run_in_threadpool(
            _index_file, path, document.document_type
        )
        replace_document_index(db, document, chunks, vectors)
        document.page_count = page_count
        document.classification = classification["classification"]
        document.classification_confidence = classification["confidence"]
        document.classification_method = classification["method"]
        document.status = "processed"
        document.error = None
        document.indexed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        _record_audit(db, user, "document_reprocessed", f"Document {document.id}, version {document.version}")
        db.commit()
    except (OSError, RuntimeError, ValueError) as exc:
        db.rollback()
        document = _document_by_id(document_id, db)
        document.status = old_status
        document.error = str(exc)[:2000]
        _record_audit(db, user, "document_reprocessing_failed", f"Document {document.id}: {exc}")
        db.commit()
        status_code = 503 if isinstance(exc, EmbeddingUnavailableError) else 422
        raise HTTPException(status_code=status_code, detail=f"Document reprocessing failed: {exc}") from exc
    return _document_payload(document)


@app.delete("/api/admin/documents/{document_id}")
def delete_document(
    document_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(db_session),
):
    document = _document_by_id(document_id, db)
    path = _safe_document_path(document) if Path(document.file_path).exists() else None
    document_name = document.original_name
    document_version = document.version
    db.delete(document)
    _record_audit(db, user, "document_deleted", f"{document_name} version {document_version}")
    db.commit()
    if path:
        try:
            path.unlink()
        except OSError as exc:
            logger.error("Document record %s was deleted but file cleanup failed: %s", document_id, exc)
            raise HTTPException(
                status_code=500,
                detail="Document was removed from the knowledge base, but its stored file could not be deleted.",
            ) from exc
    return {"deleted": True}


@app.get("/api/admin/knowledge-base", dependencies=[Depends(require_admin)])
def knowledge_base_overview(db: Session = Depends(db_session)):
    return {
        **knowledge_base_stats(db),
        "reranker_model": os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"),
        "llm_model": OLLAMA_MODEL,
        "llm_url": OLLAMA_URL,
        "retrieval_policy": "Only active, published, current, successfully indexed document versions are searchable.",
    }


@app.post("/api/admin/rag-test", dependencies=[Depends(require_admin)])
async def rag_test(
    request: RAGTestRequest,
    db: Session = Depends(db_session),
):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required")
    return await _answer_question(question, db)


@app.get("/api/admin/users", dependencies=[Depends(require_admin)])
def list_users(db: Session = Depends(db_session)):
    rows = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return [_user_payload(row) | {"created_at": row.created_at.isoformat() if row.created_at else None} for row in rows]


@app.post("/api/admin/users", status_code=201)
def create_managed_user(
    request: AdminUserCreateRequest,
    actor: User = Depends(require_admin),
    db: Session = Depends(db_session),
):
    if db.scalar(select(User.id).where(User.email == request.email)):
        raise HTTPException(status_code=409, detail="An account already exists with this email")
    new_user = User(
        email=request.email,
        name=request.name.strip(),
        password_hash=hash_password(request.password),
        role=request.role,
        is_active=True,
        created_by_id=actor.id,
    )
    db.add(new_user)
    try:
        db.flush()
        _record_audit(db, actor, "managed_user_created", f"Created {request.role} account {request.email}")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account already exists with this email") from exc
    db.refresh(new_user)
    return _user_payload(new_user)


@app.patch("/api/admin/users/{user_id}/role")
def update_user_role(
    user_id: int,
    request: RoleUpdateRequest,
    actor: User = Depends(require_admin),
    db: Session = Depends(db_session),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    _check_last_admin(db, actor, target, new_role=request.role)
    old_role = target.role
    target.role = request.role
    _record_audit(db, actor, "user_role_changed", f"User {target.email}: {old_role} -> {request.role}")
    db.commit()
    return _user_payload(target)


@app.patch("/api/admin/users/{user_id}/status")
def update_user_status(
    user_id: int,
    request: AccountStatusRequest,
    actor: User = Depends(require_admin),
    db: Session = Depends(db_session),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    _check_last_admin(db, actor, target, active=request.is_active)
    target.is_active = request.is_active
    _record_audit(db, actor, "user_status_changed", f"User {target.email}: active={request.is_active}")
    db.commit()
    return _user_payload(target)


@app.get("/api/admin/audit", dependencies=[Depends(require_admin)])
def audit_log(db: Session = Depends(db_session)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200)).all()
    return [{
        "id": row.id,
        "actor_user_id": row.actor_user_id,
        "actor": row.actor,
        "action": row.action,
        "details": row.details,
        "created_at": row.created_at.isoformat(),
    } for row in rows]
