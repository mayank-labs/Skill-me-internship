from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app import create_app
from library_service import LibraryService, NoCopyAvailableError
from lru_cache import LRUCache
from sqlite_store import SqliteBookRepository, initialize_database, repositories


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "library.db"
    initialize_database(path)
    with repositories(path) as (books, _):
        book = books.list_books()[0]
        assert len(books.list_copies(book.isbn)) == 1
    return path, book.isbn


def checkout(path, isbn, borrower):
    with repositories(path, write=True) as repos:
        return LibraryService(*repos).checkout(isbn, borrower)


def test_sold_out(database):
    path, isbn = database
    loan = checkout(path, isbn, "Asha")
    with pytest.raises(NoCopyAvailableError):
        checkout(path, isbn, "Ravi")
    with repositories(path) as (books, loans):
        assert loans.list() == [loan]
        assert books.find_available_copy(isbn) is None


def test_concurrent_checkout(database):
    path, isbn = database
    start = Barrier(2, timeout=5)

    def attempt(name):
        start.wait()
        try:
            return checkout(path, isbn, name)
        except NoCopyAvailableError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, ["Asha", "Ravi"]))
    winners = [loan for loan in results if loan is not None]
    assert len(winners) == 1
    with repositories(path) as (_, loans):
        assert loans.list() == winners


def test_return_and_checkout_in_same_transaction(database):
    path, isbn = database
    first = checkout(path, isbn, "Asha")
    with repositories(path, write=True) as repos:
        service = LibraryService(*repos)
        service.return_copy(first.loan_id)
        second = service.checkout(isbn, "Ravi")

    with repositories(path) as (books, loans):
        assert loans.get(first.loan_id).returned
        assert loans.get(second.loan_id) == second
        assert books.find_available_copy(isbn) is None


def test_search_cache_across_requests(tmp_path, monkeypatch):
    monkeypatch.setenv("LIBRARY_BACKEND", "sqlite")
    monkeypatch.setenv("LIBRARY_DB_PATH", str(tmp_path / "library.db"))
    reads = []
    list_books = SqliteBookRepository.list_books

    def count_read(repo):
        reads.append(1)
        return list_books(repo)

    monkeypatch.setattr(SqliteBookRepository, "list_books", count_read)
    with TestClient(create_app()) as client:
        def search(query):
            response = client.get("/books/search", params={"q": query})
            assert response.status_code == 200
            return response.json()

        matches = search("algorithms")
        assert search("algorithms") == matches
        assert len(reads) == 1
        search("python")
        loan = client.post("/checkout", json={
            "isbn": matches[0]["book"]["isbn"], "borrower_name": "Asha"
        }).json()
        for query in ["algorithms", "python"]:
            search(query)
        assert len(reads) == 4
        assert client.post(f"/return/{loan['loan_id']}").status_code == 200
        for query in ["python", "algorithms"]:
            search(query)
        assert len(reads) == 6


def test_cache_evicts_least_recently_used():
    loads = []

    def load(key):
        loads.append(key)
        return key

    cache = LRUCache(max_size=2)
    for key in ["a", "b", "a", "c", "a", "b"]:
        assert cache.get_or_load(key, load) == key
    assert loads == ["a", "b", "c", "b"]
