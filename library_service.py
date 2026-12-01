from datetime import date, timedelta
from threading import Lock
from typing import Callable

from lru_cache import LRUCache
from models import Book, Loan
from store import BookRepository, LoanRepository

LOAN_PERIOD_DAYS = 14
EXACT_TITLE_POINTS = 10
TITLE_MATCH_POINTS = 5
AUTHOR_MATCH_POINTS = 3
SEARCH_LIMIT = 10


class NoCopyAvailableError(Exception):
    pass


class LoanNotFoundError(Exception):
    pass


class LoanAlreadyReturnedError(Exception):
    pass


class LibraryService:
    def __init__(
        self,
        books: BookRepository,
        loans: LoanRepository,
        today: Callable[[], date] = date.today,
        search_cache: LRUCache | None = None,
    ) -> None:
        self._books = books
        self._loans = loans
        self._search_cache = search_cache if search_cache is not None else LRUCache()
        self._today = today
        self._write_lock = Lock()

    def checkout(self, isbn: str, borrower_name: str) -> Loan:
        with self._write_lock:
            copy = self._books.find_available_copy(isbn)
            if copy is None:
                raise NoCopyAvailableError(f"No available copies for ISBN {isbn}")

            loan = Loan(
                loan_id=self._loans.next_id(),
                copy=copy,
                borrower_name=borrower_name,
                due_date=self._today() + timedelta(days=LOAN_PERIOD_DAYS),
            )
            self._loans.add(loan)
            copy.is_available = False
            self._search_cache.clear()
            return loan

    def return_copy(self, loan_id: int) -> Loan:
        with self._write_lock:
            loan = self.get_loan(loan_id)
            if loan.returned:
                raise LoanAlreadyReturnedError(f"Loan {loan_id} was already returned")

            loan.returned = True
            loan.copy.is_available = True
            # Close the loan before another checkout can reuse this copy.
            self._loans.add(loan)
            self._search_cache.clear()
            return loan

    def list_overdue(self, today: date) -> list[Loan]:
        return [
            loan
            for loan in self._loans.list()
            if not loan.returned and loan.due_date < today
        ]

    def list_books(self) -> list[Book]:
        return self._books.list_books()

    def import_books(self, books: list[Book]) -> dict[str, int]:
        seen = set()
        unique = []
        for book in books:
            if book.isbn not in seen:
                seen.add(book.isbn)
                unique.append(book)

        with self._write_lock:
            added = self._books.add_new_books(unique)
            if added:
                self._search_cache.clear()
        return {"added": added, "skipped": len(books) - added}

    def get_loan(self, loan_id: int) -> Loan:
        loan = self._loans.get(loan_id)
        if loan is None:
            raise LoanNotFoundError(f"Loan {loan_id} not found")
        return loan

    def search_books(self, query: str) -> list[tuple[Book, int]]:
        normalized_query = query.strip().casefold()
        if not normalized_query:
            return []

        matches = self._search_cache.get_or_load(normalized_query, self._rank_books)
        return list(matches)

    def _rank_books(self, normalized_query: str) -> list[tuple[Book, int]]:
        scored_books = []
        for book in self._books.list_books():
            score = _match_score(book, normalized_query)
            if score:
                scored_books.append((book, score))

        ranked = sorted(scored_books, key=lambda result: result[1], reverse=True)
        return ranked[:SEARCH_LIMIT]


def _match_score(book: Book, query: str) -> int:
    title = book.title.casefold()
    score = 0
    if title == query:
        score += EXACT_TITLE_POINTS
    if query in title:
        score += TITLE_MATCH_POINTS
    if query in book.author.casefold():
        score += AUTHOR_MATCH_POINTS
    return score
