from datetime import date

import pytest

from library_service import (
    LibraryService,
    LoanAlreadyReturnedError,
    LoanNotFoundError,
    NoCopyAvailableError,
)
from models import Book, Copy
from store import BookRepository, LoanRepository

ISBN = "978-0134685991"


@pytest.fixture
def service():
    books = BookRepository()
    book = Book("Effective Python", "Brett Slatkin", ISBN)
    books.add_book(book)
    books.add_copy(Copy("c1", book))
    return LibraryService(books, LoanRepository(), today=lambda: date(2026, 1, 1))


def test_checkout_success(service):
    loan = service.checkout(ISBN, "Asha")

    assert loan.borrower_name == "Asha"
    assert loan.due_date == date(2026, 1, 15)
    assert loan.copy.is_available is False
    assert loan.returned is False


def test_checkout_no_copies_available(service):
    service.checkout(ISBN, "Asha")  # takes the only copy

    with pytest.raises(NoCopyAvailableError):
        service.checkout(ISBN, "Ravi")


def test_checkout_unknown_isbn(service):
    with pytest.raises(NoCopyAvailableError):
        service.checkout("does-not-exist", "Asha")


def test_return_success(service):
    loan = service.checkout(ISBN, "Asha")

    service.return_copy(loan.loan_id)

    assert loan.returned is True
    assert loan.copy.is_available is True


def test_return_unknown_loan(service):
    with pytest.raises(LoanNotFoundError):
        service.return_copy(999)


def test_return_already_returned(service):
    loan = service.checkout(ISBN, "Asha")
    service.return_copy(loan.loan_id)

    with pytest.raises(LoanAlreadyReturnedError):
        service.return_copy(loan.loan_id)


def test_list_overdue_uses_supplied_today_and_excludes_returned_loans(service):
    returned_loan = service.checkout(ISBN, "Asha")
    service.return_copy(returned_loan.loan_id)
    active_loan = service.checkout(ISBN, "Ravi")

    assert service.list_overdue(date(2026, 1, 15)) == []
    assert service.list_overdue(date(2026, 1, 16)) == [active_loan]