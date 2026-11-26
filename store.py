from models import Book, Copy, Loan


class BookRepository:
    def __init__(self):
        self._books: dict[str, Book] = {}      # keyed by isbn
        self._copies: dict[str, Copy] = {}     # keyed by copy_id

    def add_book(self, book: Book) -> None:
        self._books[book.isbn] = book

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
            copies = [c for c in copies if c.book.isbn == isbn]
        return list(copies)


class LoanRepository:
    def __init__(self):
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