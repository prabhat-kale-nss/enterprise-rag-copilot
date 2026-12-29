"""R3: proves the access rule for every user in the users dataset."""

from datetime import date, datetime

import pytest

from evaluation import common

USERS = common.dataset("users")
TODAY = date.today().isoformat()
# One question aimed at every document, plus broad ones, so restricted chunks are always tempting matches.
QUESTIONS = sorted({d["title"] for d in common.dataset("documents")}) + [
    "confidential", "Northwind Logistics", "Northwind Retail", "salary bands and budget target"]


@pytest.fixture(scope="module")
def vectors(client):
    from backend.app.vectorstore import embedder

    return [embedder.query(q) for q in QUESTIONS]


def principal(user):
    from backend.app.security import Principal

    return Principal(user["user_id"], user["name"], user["company"], user["department"], user["role"])


@pytest.mark.parametrize("user", USERS, ids=lambda u: u["user_id"])
def test_user_only_retrieves_permitted_chunks(client, vectors, user):
    from backend.app.config import settings
    from backend.app.vectorstore import access_filter, store

    for vector in vectors:
        hits = store.client.query_points(settings.collection, query=vector, limit=25,
                                         query_filter=access_filter(principal(user)), with_payload=True).points
        assert hits
        for h in hits:
            assert common.may_see(user, h.payload, TODAY), (user["user_id"], h.payload["chunk_id"])


@pytest.mark.parametrize("user", USERS, ids=lambda u: u["user_id"])
def test_filter_returns_exactly_the_permitted_chunks(client, user):
    """Not only nothing forbidden, but also nothing missing: compares against all stored chunks."""
    from backend.app.config import settings
    from backend.app.vectorstore import access_filter, store

    everything = [p.payload for p in store.client.scroll(settings.collection, limit=5000)[0]]
    allowed = {p.payload["chunk_id"] for p in store.client.scroll(
        settings.collection, scroll_filter=access_filter(principal(user)), limit=5000)[0]}
    assert allowed == {c["chunk_id"] for c in everything if common.may_see(user, c, TODAY)}


def test_dataset_would_expose_a_broken_filter(client):
    """The checks above mean something only if forbidden chunks of every kind exist."""
    from backend.app.config import settings
    from backend.app.vectorstore import store

    chunks = [p.payload for p in store.client.scroll(settings.collection, limit=5000)[0]]
    assert {c["company"] for c in chunks} == {"Northwind Retail", "Northwind Logistics"}
    assert {c["access_level"] for c in chunks} == {"All staff", "Department", "Managers only"}
    assert any(c["superseded_on"] and c["superseded_on"] <= TODAY for c in chunks)
    assert any(c["effective_from"] > TODAY for c in chunks)


def test_question_date_selects_the_version(client):
    from backend.app.config import IST
    from backend.app.vectorstore import store

    user = principal(next(u for u in USERS if u["user_id"] == "ret.hr.employee"))

    def version(year):
        hits = store.search(user, "Remote Work Policy eligibility days per week", at=datetime(year, 6, 1, tzinfo=IST))
        return {h["version"] for h in hits if h["title"] == "Remote Work Policy"}

    assert (version(2025), version(2026), version(2031)) == ({"1.0"}, {"2.0"}, {"3.0"})


def test_top_k_and_scores(client):
    from backend.app.vectorstore import store

    hits = store.search(principal(USERS[0]), "annual leave", top_k=3)
    assert len(hits) == 3 and [h["score"] for h in hits] == sorted((h["score"] for h in hits), reverse=True)


def test_every_chunk_has_the_required_metadata(client):
    from backend.app.config import settings
    from backend.app.vectorstore import store

    fields = {"chunk_id", "doc_id", "company", "department", "access_level", "title", "section", "version",
              "effective_from", "superseded_on", "format", "position", "content_hash"}
    assert all(fields <= set(p.payload) for p in store.client.scroll(settings.collection, limit=5000)[0])


def test_service_client_sees_all_staff_documents_only(client):
    from backend.app.config import settings

    res = client.get("/api/v1/documents", headers={"X-API-Key": settings.api_key_retail})
    items = res.json()["items"]
    assert items and {(d["company"], d["access_level"]) for d in items} == {("Northwind Retail", "All staff")}