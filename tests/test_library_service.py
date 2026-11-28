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


def test_search_books_scores_case_insensitive_title_and_author_matches():
    books = BookRepository()
    matches = [
        Book("Python", "A Writer", "isbn-1"),
        Book("Python Guide", "A Writer", "isbn-2"),
        Book("Cooking", "Python Author", "isbn-3"),
        Book("Cooking", "Another Writer", "isbn-4"),
    ]
    for book in matches:
        books.add_book(book)

    results = LibraryService(books, LoanRepository()).search_books("pYtHoN")

    assert [(book.title, score) for book, score in results] == [
        ("Python", 15),
        ("Python Guide", 5),
        ("Cooking", 3),
    ]


def test_search_books_returns_at_most_ten_ranked_results():
    books = BookRepository()
    for index in range(12):
        book = Book(f"Python Guide {index}", "A Writer", f"isbn-{index}")
        books.add_book(book)

    exact_match = Book("Python", "Python Author", "exact")
    books.add_book(exact_match)

    results = LibraryService(books, LoanRepository()).search_books("python")

    assert len(results) == 10
    assert results[0] == (exact_match, 18)
    assert all(score == 5 for _, score in results[1:])


def test_search_books_returns_no_results_for_blank_query(service):
    assert service.search_books("  ") == []
