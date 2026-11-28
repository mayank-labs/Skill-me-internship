from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from library_service import (
    LibraryService,
    LoanAlreadyReturnedError,
    LoanNotFoundError,
    NoCopyAvailableError,
)
from models import Book, Loan
from store import LoanRepository, load_catalog


class CheckoutRequest(BaseModel):
    isbn: str
    borrower_name: str


class SearchResult(BaseModel):
    book: Book
    score: int


def create_app() -> FastAPI:
    app = FastAPI()
    service = LibraryService(load_catalog(), LoanRepository())

    @app.exception_handler(LoanNotFoundError)
    async def missing_loan(_request: Request, error: LoanNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @app.exception_handler(NoCopyAvailableError)
    @app.exception_handler(LoanAlreadyReturnedError)
    async def lending_conflict(_request: Request, error: Exception):
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @app.post("/checkout")
    def checkout(request: CheckoutRequest) -> Loan:
        return service.checkout(request.isbn, request.borrower_name)

    @app.post("/return/{loan_id}")
    def return_book(loan_id: int) -> Loan:
        return service.return_copy(loan_id)

    @app.get("/books")
    def get_books(
        page: int | None = Query(default=None, ge=1),
        page_size: int | None = Query(default=None, ge=1),
    ) -> list[Book]:
        books = service.list_books()
        if page is None and page_size is None:
            return books

        size = page_size or 10
        start = ((page or 1) - 1) * size
        return books[start : start + size]

    @app.get("/books/search")
    def search_books(q: str) -> list[SearchResult]:
        matches = service.search_books(q)
        return [SearchResult(book=book, score=score) for book, score in matches]

    @app.get("/loans/{loan_id}")
    def get_loan(loan_id: int) -> Loan:
        return service.get_loan(loan_id)

    return app


app = create_app()
