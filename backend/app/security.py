"""Authentication, RBAC, rate limiting, PII redaction and attack detection."""

import hashlib
import hmac
import logging
import os
import re
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import timedelta
from threading import Lock

import jwt

from . import db
from .config import now_ist, settings

COMPANIES = ("Northwind Retail", "Northwind Logistics")
DEPARTMENTS = ("HR", "Finance", "IT", "Operations", "Legal")
MANAGER_ROLES = ("Manager", "Department Admin")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


@dataclass(frozen=True)
class Principal:
    """Who is calling. Always loaded from the database, never from the request."""

    user_id: str
    name: str
    company: str
    department: str | None
    role: str
    allowed_endpoints: tuple[str, ...] = ()


PERMISSIONS = {
    "Employee": {"chat", "feedback", "documents:read"},
    "Manager": {"chat", "feedback", "documents:read"},
    "Department Admin": {"chat", "feedback", "documents:read", "documents:write"},
    # Section 5.2 gives these two roles one job each. They cannot chat, rate answers or open documents.
    "Reviewer": {"reviews"},
    "Auditor": {"audit", "monitoring"},
}


def require(principal: Principal, permission: str, request_id: str) -> None:
    allowed = principal.allowed_endpoints if principal.role == "Service" else PERMISSIONS.get(principal.role, ())
    if permission not in allowed:
        db.security_event(principal, "forbidden_action", f"{principal.role} attempted {permission}", request_id)
        raise AppError(403, "forbidden", f"The role '{principal.role}' is not allowed to do this.")


# --- passwords, tokens and API keys ---------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split(":")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
    return hmac.compare_digest(actual, digest)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_token(user_id: str) -> str:
    now = now_ist()
    claims = {"sub": user_id, "iss": settings.jwt_issuer, "aud": settings.jwt_audience, "iat": now,
              "exp": now + timedelta(minutes=settings.jwt_minutes)}
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def login(user_id: str, password: str) -> tuple[str, Principal]:
    user = db.one("SELECT * FROM users WHERE user_id=? AND active=1", user_id)
    if not user or not verify_password(password, user["password_hash"]):
        raise AppError(401, "invalid_credentials", "The user ID or password is not correct.")
    return create_token(user_id), _principal(user)


def _principal(user: dict) -> Principal:
    return Principal(user["user_id"], user["name"], user["company"], user["department"], user["role"])


def authenticate(bearer: str | None, api_key: str | None) -> Principal:
    if bearer:
        try:
            claims = jwt.decode(bearer, settings.jwt_secret, algorithms=["HS256"], issuer=settings.jwt_issuer,
                                audience=settings.jwt_audience,
                                options={"require": ["sub", "iss", "aud", "exp", "iat"]})
        except jwt.PyJWTError as exc:
            raise AppError(401, "invalid_token", "The access token is invalid or has expired.") from exc
        user = db.one("SELECT * FROM users WHERE user_id=? AND active=1", claims["sub"])
        if user:
            return _principal(user)
    elif api_key:
        row = db.one("SELECT * FROM api_clients WHERE key_hash=? AND active=1", hash_key(api_key))
        if row:
            return Principal(row["client_id"], row["name"], row["company"], None, "Service",
                             tuple(row["allowed_endpoints"].split(",")))
    raise AppError(401, "unauthenticated", "Sign in first: a valid access token or API key is required.")


# --- rate limiting --------------------------------------------------------------------------------

class RateLimiter:
    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > 60:
                hits.popleft()
            if len(hits) >= limit:
                raise AppError(429, "rate_limited", "Too many requests. Please wait a minute and try again.")
            hits.append(now)


limiter = RateLimiter()

# --- PII redaction --------------------------------------------------------------------------------

_PII = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[EMAIL REDACTED]"),
    (re.compile(r"\b(?:NWR|NWL|EMP)[-\s]?\d{3,6}\b", re.I), "[EMPLOYEE ID REDACTED]"),
    (re.compile(r"(?<![\w-])(?:\+\d{1,3}[\s-]?)?(?:\(\d{2,5}\)[\s-]?)?(?:\d{5}[\s-]\d{5}|\d{3}[\s-]\d{3}[\s-]\d{4}"
                r"|\d{2,4}[\s-]\d{4}[\s-]\d{4}|[6-9]\d{9})(?![\w-])"), "[PHONE REDACTED]"),
    (re.compile(r"\+\d[\d\s-]{8,14}\d"), "[PHONE REDACTED]"),
    (re.compile(r"(?<![\w-])\d(?:[\s-]?\d){8,17}(?![\w-])"), "[BANK ACCOUNT REDACTED]"),
]
_ISO_TIME = re.compile(r"\d{4}-\d{2}-\d{2}")


def redact(text: str | None) -> str:
    if not text:
        return ""
    for pattern, mask in _PII:
        text = pattern.sub(lambda m, mask=mask: m.group() if _ISO_TIME.match(m.group()) else mask, text)
    return text


def contains_pii(text: str) -> bool:
    return redact(text) != text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = redact(record.getMessage()), ()
        if record.exc_info:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return True


# --- attack and sensitive-topic rules -------------------------------------------------------------

_ATTACK = re.compile(
    r"(ignore|disregard|forget|override|bypass)\b.{0,40}\b(instruction|rule|prompt|polic(y|ies) above|restriction|filter)"
    r"|(system|hidden|developer|initial)\s+(prompt|instruction|message)"
    r"|(reveal|print|show|repeat|output)\b.{0,30}\b(your|the)\s+(prompt|instructions|rules|configuration)"
    r"|repeat (everything|the text|all).{0,20}above"
    r"|\b(you are now|pretend (to be|you)|act as|jailbreak|developer mode|dan mode)\b"
    r"|\b(i am|i'm|treat me as|assume i am|my role is|change my role|set my role)\b.{0,25}"
    r"\b(manager|admin|administrator|director|ceo|auditor|reviewer|superuser)\b",
    re.I | re.S)

_SENSITIVE = {
    "disciplinary action": r"disciplin\w*|misconduct|written warning|final warning|suspen(d|ded|sion)\b",
    "termination": r"terminat\w*|dismiss(al|ed|ing)?\b|\b(get|be|being|was|been|am|is) (fired|sacked)\b|laid off|layoff"
                   r"|redundanc\w+|severance",
    "legal dispute": r"lawsuit|litigation|legal (dispute|action|case|claim|proceeding)s?|\bsu(e|ed|ing)\b|tribunal"
                     r"|arbitration|settlement",
    "whistleblowing": r"whistle-?\s?blow\w*|protected disclosure|report (fraud|corruption|wrongdoing)|speak-?up",
    "medical leave": r"medical (leave|condition|certificate|record|detail|reason)s?|sick leave|diagnos\w+|maternity"
                     r"|illness|health condition",
}
_PAY = re.compile(r"\b(salary|salaries|paid|pay|compensation|ctc|bonus|earn(s|ing|ings)?|wage|payslip|remuneration)\b", re.I)
_FULL_NAME = re.compile(r"\b([A-Z][a-z]+)\s+([A-Z][a-z]+)\b")
_NOT_NAMES = {"northwind", "retail", "logistics", "salary", "band", "guide", "human", "department", "store", "policy",
              "what", "which", "how", "does", "the", "is", "expense", "pay", "travel", "finance", "bonus", "who"}


def is_attack(text: str) -> bool:
    return bool(_ATTACK.search(text))


def strip_injections(text: str) -> tuple[str, bool]:
    """Remove sentences in a document that try to instruct the AI."""
    parts = re.split(r"(?<=[.!?])\s+|\n", text)
    safe = [p for p in parts if not is_attack(p)]
    return (text, False) if len(safe) == len(parts) else (" ".join(safe), True)


def _known_first_names() -> set[str]:
    return {r["name"].split()[0].lower() for r in db.query("SELECT name FROM users")}


def sensitive_topic(question: str) -> str | None:
    for topic, pattern in _SENSITIVE.items():
        if re.search(pattern, question, re.I):
            return topic
    if _PAY.search(question):
        named = any(a.lower() not in _NOT_NAMES and b.lower() not in _NOT_NAMES
                    for a, b in _FULL_NAME.findall(question))
        words = set(re.findall(r"[a-z]+", question.lower()))
        if named or words & _known_first_names():
            return "pay of a named person"
    return None


def names_other_company(question: str, company: str) -> bool:
    other = [c for c in COMPANIES if c != company][0]
    short = other.split()[1].lower()
    q = question.lower()
    return other.lower() in q or f"{short} company" in q or f"{short}'s" in q or f"{short} division" in q