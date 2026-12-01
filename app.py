import os
from contextlib import asynccontextmanager, contextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from checkout_limit import CheckoutLimiter
from library_service import (
    LibraryService,
    LoanAlreadyReturnedError,
    LoanNotFoundError,
    NoCopyAvailableError,
)
from lru_cache import LRUCache
from models import Book, Loan
from request_logging import RequestLoggingMiddleware
from sqlite_store import database_path, database_reachable, initialize_database, repositories
from store import LoanRepository, load_catalog


class CheckoutRequest(BaseModel):
    isbn: str
    borrower_name: str


class ImportBook(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    title: str
    author: str
    isbn: str


class SearchResult(BaseModel):
    book: Book
    score: int


def create_app() -> FastAPI:
    backend = os.getenv("LIBRARY_BACKEND", "sqlite")
    path = database_path()
    if backend not in {"sqlite", "memory"}:
        raise ValueError("LIBRARY_BACKEND must be sqlite or memory")

    search_cache = LRUCache()
    checkout_limit = CheckoutLimiter()
    memory = None
    if backend == "memory":
        memory = LibraryService(load_catalog(), LoanRepository(), search_cache=search_cache)

    @asynccontextmanager
    async def lifespan(app):
        if backend == "sqlite":
            initialize_database(path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.add_middleware(RequestLoggingMiddleware)

    @contextmanager
    def service(write=False):
        if memory is not None:
            yield memory
        else:
            with repositories(path, write=write) as (books, loans):
                yield LibraryService(books, loans, search_cache=None if write else search_cache)
            if write:
                # Invalidate only after SQLite commits, so a reader cannot cache old data.
                search_cache.clear()

    @app.exception_handler(LoanNotFoundError)
    async def missing_loan(_request: Request, error: LoanNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @app.exception_handler(NoCopyAvailableError)
    @app.exception_handler(LoanAlreadyReturnedError)
    async def lending_conflict(_request: Request, error: Exception):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @app.post("/checkout")
    def checkout(request: CheckoutRequest, http_request: Request) -> Loan:
        if http_request.client:
            delay = checkout_limit.retry_after(http_request.client.host)
            if delay:
                raise HTTPException(429, "Checkout rate limit reached", headers={"Retry-After": str(delay)})
        with service(write=True) as library:
            return library.checkout(request.isbn, request.borrower_name)

    @app.post("/return/{loan_id}")
    def return_book(loan_id: int) -> Loan:
        with service(write=True) as library:
            return library.return_copy(loan_id)

    @app.get("/books")
    def get_books(
        page: int | None = Query(default=None, ge=1),
        page_size: int | None = Query(default=None, ge=1),
    ) -> list[Book]:
        with service() as library:
            books = library.list_books()
        if page is None and page_size is None:
            return books

        size = page_size or 10
        start = ((page or 1) - 1) * size
        return books[start : start + size]

    @app.post("/books/import")
    def import_books(batch: list[ImportBook]) -> dict[str, int]:
        books = [Book(**item.model_dump()) for item in batch]
        with service(write=True) as library:
            return library.import_books(books)

    @app.get("/health")
    def health():
        connected = backend == "memory" or database_reachable(path)
        database = "connected" if connected else "unreachable"
        return JSONResponse(
            status_code=200 if connected else 503,
            content={
                "status": "healthy" if connected else "unhealthy",
                "database": "memory" if backend == "memory" else database,
                "cache_size": len(search_cache),
            },
        )

    @app.get("/books/search")
    def search_books(q: str) -> list[SearchResult]:
        with service() as library:
            matches = library.search_books(q)
        return [SearchResult(book=book, score=score) for book, score in matches]

    @app.get("/stats")
    def get_stats() -> dict[str, int]:
        return search_cache.stats()

    @app.get("/loans/{loan_id}")
    def get_loan(loan_id: int) -> Loan:
        with service() as library:
            return library.get_loan(loan_id)

    return app


app = create_app()
