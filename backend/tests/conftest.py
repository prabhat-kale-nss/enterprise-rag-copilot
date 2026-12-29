"""Tests run the real API, vector search and embeddings. Only the LLM is replaced (offline provider)."""

import os

import pytest

from evaluation import common

common.configure(f"tests-{os.getpid()}", LLM_PROVIDER="extractive")


@pytest.fixture(scope="session")
def client():
    with common.api() as c:
        yield c


@pytest.fixture(scope="session")
def auth():
    """auth("ret.hr.employee") returns request headers for that user."""
    from backend.app.security import create_token

    return lambda user_id: {"Authorization": f"Bearer {create_token(user_id)}"}


def pytest_sessionfinish():
    import shutil

    shutil.rmtree(common.ROOT / "runtime" / "eval" / f"tests-{os.getpid()}", ignore_errors=True)