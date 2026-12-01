import csv
from pathlib import Path

from models import Book, Copy, Loan


class BookRepository:
    def __init__(self) -> None:
        self._books: dict[str, Book] = {}
        self._copies: dict[str, Copy] = {}

    def add_book(self, book: Book) -> None:
        self._books[book.isbn] = book

    def add_new_books(self, books: list[Book]) -> int:
        new = {book.isbn: book for book in books if book.isbn not in self._books}
        self._books.update(new)
        return len(new)

    def get_book(self, isbn: str) -> Book | None:
        return self._books.get(isbn)

    def list_books(self) -> list[Book]:
        return list(self._books.values())

    def add_copy(self, copy: Copy) -> None:
        self._copies[copy.copy_id] = copy

    def get_copy(self, copy_id: str) -> Copy | None:
        return self._copies.get(copy_id)

    def list_copies(self, isbn: str | None = None) -> list[Copy]:
        copies = self._copies.values()
        if isbn is not None:
            return [copy for copy in copies if copy.book.isbn == isbn]
        return list(copies)

    def find_available_copy(self, isbn: str) -> Copy | None:
        for copy in self._copies.values():
            if copy.book.isbn == isbn and copy.is_available:
                return copy
        return None


class LoanRepository:
    def __init__(self) -> None:
        self._loans: dict[int, Loan] = {}
        self._next_id = 1

    def next_id(self) -> int:
        loan_id = self._next_id
        self._next_id += 1
        return loan_id

    def add(self, loan: Loan) -> None:
        self._loans[loan.loan_id] = loan

    def get(self, loan_id: int) -> Loan | None:
        return self._loans.get(loan_id)

    def list(self) -> list[Loan]:
        return list(self._loans.values())


def load_catalog() -> BookRepository:
    books = BookRepository()
    catalog_path = Path(__file__).with_name("catalog.csv")
    with catalog_path.open(encoding="utf-8", newline="") as catalog:
        for index, row in enumerate(csv.DictReader(catalog), start=1):
            book = Book(**row)
            books.add_book(book)
            books.add_copy(Copy(f"copy-{index}", book))
    return books
