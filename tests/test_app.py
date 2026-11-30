import pytest
from fastapi.testclient import TestClient

from app import create_app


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
