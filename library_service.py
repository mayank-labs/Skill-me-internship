from datetime import date, timedelta
from typing import Callable

from models import Loan
from store import BookRepository, LoanRepository

LOAN_PERIOD_DAYS = 14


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
    ):
        self._books = books
        self._loans = loans
        self._today = today  # injectable so tests can control "today"

    def checkout(self, isbn: str, borrower_name: str) -> Loan:
        available = [c for c in self._books.list_copies(isbn) if c.is_available]
        if not available:
            raise NoCopyAvailableError(f"No available copies for ISBN {isbn}")

        copy = available[0]
        copy.is_available = False
        loan = Loan(
            loan_id=self._loans.next_id(),
            copy=copy,
            borrower_name=borrower_name,
            due_date=self._today() + timedelta(days=LOAN_PERIOD_DAYS),
        )
        self._loans.add(loan)
        return loan

    def return_copy(self, loan_id: int) -> Loan:
        loan = self._loans.get(loan_id)
        if loan is None:
            raise LoanNotFoundError(f"Loan {loan_id} not found")
        if loan.returned:
            raise LoanAlreadyReturnedError(f"Loan {loan_id} was already returned")

        loan.returned = True
        loan.copy.is_available = True
        return loan

    def list_overdue(self, today: date) -> list[Loan]:
        return [
            loan
            for loan in self._loans.list()
            if not loan.returned and loan.due_date < today
        ]