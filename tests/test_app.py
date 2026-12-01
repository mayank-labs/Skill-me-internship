import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter

import pytest
from fastapi.testclient import TestClient

from app import create_app
from request_logging import logger as request_logger


@pytest.fixture(params=["memory", "sqlite"])
def client(request, tmp_path, monkeypatch):
    monkeypatch.setenv("LIBRARY_BACKEND", request.param)
    monkeypatch.setenv("LIBRARY_DB_PATH", str(tmp_path / "library.db"))
    with TestClient(create_app()) as client:
        yield client


def test_catalog_has_at_least_twenty_books(client):
    catalog = client.get("/books")
    assert catalog.status_code == 200
    assert len({book["isbn"] for book in catalog.json()}) >= 20


def test_catalog_page_boundaries(client):
    catalog = client.get("/books").json()
    size = len(catalog) // 2 + 1
    assert client.get("/books", params={"page_size": size}).json() == catalog[:size]
    assert client.get("/books", params={"page": 2, "page_size": size}).json() == catalog[size:]
    assert client.get("/books", params={"page": 3, "page_size": size}).json() == []
    assert client.get("/books", params={"page": 2}).json() == catalog[10:20]


@pytest.mark.parametrize("parameter", ["page", "page_size"])
def test_catalog_rejects_zero_page_parameters(client, parameter):
    assert client.get("/books", params={parameter: 0}).status_code == 422


def test_search_ranks_exact_title_before_partial_match(client):
    response = client.get("/books/search", params={"q": "aLgOrItHmS"})
    assert response.status_code == 200
    assert [(item["book"]["title"], item["score"]) for item in response.json()] == [
        ("Algorithms", 15),
        ("Introduction to Algorithms", 5),
    ]


def test_checkout_return_and_get_loan(client):
    book = client.get("/books").json()[0]
    request = {"isbn": book["isbn"], "borrower_name": "Asha"}
    checkout = client.post("/checkout", json=request)
    assert checkout.status_code == 200
    loan = checkout.json()
    assert loan["copy"]["book"] == book
    assert loan["borrower_name"] == "Asha"
    assert loan["returned"] is False

    loan_id = loan["loan_id"]
    lookup = client.get(f"/loans/{loan_id}")
    assert lookup.status_code == 200
    assert lookup.json() == loan

    returned = client.post(f"/return/{loan_id}")
    assert returned.status_code == 200
    assert returned.json()["returned"] is True
    assert client.get(f"/loans/{loan_id}").json() == returned.json()
    assert client.post(f"/return/{loan_id}").status_code == 409
    assert client.post("/checkout", json=request).status_code == 200


def test_search_cache_stats(client):
    assert client.get("/stats").json() == {"hits": 0, "misses": 0}
    for query in ["algorithms", " Algorithms "]:
        assert client.get("/books/search", params={"q": query}).status_code == 200
    assert client.get("/stats").json() == {"hits": 1, "misses": 1}

    isbn = client.get("/books").json()[0]["isbn"]
    assert client.post("/checkout", json={"isbn": isbn, "borrower_name": "Asha"}).status_code == 200
    assert client.get("/books/search", params={"q": "algorithms"}).status_code == 200
    assert client.get("/stats").json() == {"hits": 1, "misses": 2}


def test_missing_loan(client):
    assert client.get("/loans/999").status_code == 404
    assert client.post("/return/999").status_code == 404


def test_checkout_when_last_copy_is_on_loan(client):
    book = client.get("/books").json()[0]
    request = {"isbn": book["isbn"], "borrower_name": "Asha"}
    assert client.post("/checkout", json=request).status_code == 200
    assert client.post("/checkout", json=request).status_code == 409


def test_sqlite_loan_survives_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("LIBRARY_BACKEND", "sqlite")
    monkeypatch.setenv("LIBRARY_DB_PATH", str(tmp_path / "library.db"))
    with TestClient(create_app()) as client:
        isbn = client.get("/books").json()[0]["isbn"]
        request = {"isbn": isbn, "borrower_name": "Asha"}
        loan = client.post("/checkout", json=request).json()

    with TestClient(create_app()) as client:
        assert client.get(f"/loans/{loan['loan_id']}").json() == loan
        assert client.post("/checkout", json=request).status_code == 409
        assert client.post(f"/return/{loan['loan_id']}").status_code == 200

    with TestClient(create_app()) as client:
        assert client.get(f"/loans/{loan['loan_id']}").json()["returned"] is True
        assert client.post("/checkout", json=request).status_code == 200


def test_bulk_import_counts_persists_and_refreshes_search(client):
    existing = client.get("/books").json()[0]
    books = [
        {"title": f"Batch guide {i}", "author": "Ada", "isbn": f"batch-{i}"}
        for i in range(600)
    ]
    batch = books + [dict(book, author="Duplicate") for book in books[::3]]
    batch.extend([dict(existing, title="Replacement"), existing])
    assert client.get("/books/search", params={"q": "batch guide"}).json() == []

    start = perf_counter()
    result = client.post("/books/import", json=batch)
    elapsed = perf_counter() - start
    assert result.status_code == 200
    assert result.json() == {"added": 600, "skipped": 202}
    assert elapsed < 3, f"Import of 802 records took {elapsed:.3f}s"

    catalog = client.get("/books").json()
    assert existing in catalog
    assert [book for book in catalog if book["isbn"].startswith("batch-")] == books
    matches = client.get("/books/search", params={"q": "batch guide"}).json()
    assert matches[0]["book"] == books[0]
    assert client.post("/books/import", json=batch).json() == {"added": 0, "skipped": 802}


def test_empty_and_invalid_batches(client):
    book = {"title": "Valid title", "author": "Ada", "isbn": "new"}
    assert client.post("/books/import", json=[]).json() == {"added": 0, "skipped": 0}
    assert client.post("/books/import", json=[book, dict(book, isbn=" ")]).status_code == 422
    assert book not in client.get("/books").json()


def test_concurrent_imports(client):
    batch = [{"title": "Shared", "author": "Ada", "isbn": "concurrent"}]
    start = Barrier(2, timeout=5)

    def submit():
        start.wait()
        return client.post("/books/import", json=batch).json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        results = [future.result() for future in futures]
    assert sorted((r["added"], r["skipped"]) for r in results) == [(0, 1), (1, 0)]


def test_health_reports_backend_and_cache_size(client):
    db = "memory" if os.environ["LIBRARY_BACKEND"] == "memory" else "connected"
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "database": db, "cache_size": 0}
    client.get("/books/search", params={"q": "algorithms"})
    assert client.get("/health").json()["cache_size"] == 1


def test_health_detects_missing_sqlite_file(tmp_path, monkeypatch):
    path = tmp_path / "library.db"
    monkeypatch.setenv("LIBRARY_BACKEND", "sqlite")
    monkeypatch.setenv("LIBRARY_DB_PATH", str(path))
    with TestClient(create_app()) as client:
        path.rename(tmp_path / "offline.db")
        response = client.get("/health")
        assert response.status_code == 503
        assert response.json() == {"status": "unhealthy", "database": "unreachable", "cache_size": 0}
        assert not path.exists()


def test_request_log_is_json(client, caplog, monkeypatch):
    monkeypatch.setattr(request_logger, "handlers", [caplog.handler])
    response = client.get("/books", params={"page": 0})
    logs = [json.loads(r.message) for r in caplog.records if r.name == "library.requests"]
    assert len(logs) == 1
    record = logs[0]
    assert record["method"] == "GET"
    assert record["path"] == "/books"
    assert record["status_code"] == response.status_code == 422
    assert record["duration_ms"] >= 0


def test_checkout_rejects_eleventh_rapid_attempt(client):
    books = client.get("/books").json()
    for book in books[:10]:
        assert client.post("/checkout", json={"isbn": book["isbn"], "borrower_name": "Ada"}).status_code == 200
    response = client.post("/checkout", json={"isbn": books[10]["isbn"], "borrower_name": "Ada"})
    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 6


def test_import_survives_sqlite_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("LIBRARY_BACKEND", "sqlite")
    monkeypatch.setenv("LIBRARY_DB_PATH", str(tmp_path / "library.db"))
    batch = [{"isbn": "imported", "title": "Lifecycle", "author": "Ada"}]
    with TestClient(create_app()) as client:
        assert client.post("/books/import", json=batch).json() == {"added": 1, "skipped": 0}
    with TestClient(create_app()) as client:
        assert client.post("/books/import", json=batch).json() == {"added": 0, "skipped": 1}
        assert batch[0] in client.get("/books").json()
