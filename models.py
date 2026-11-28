from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Book:
    title: str
    author: str
    isbn: str


@dataclass
class Copy:
    copy_id: str
    book: Book
    is_available: bool = True


@dataclass
class Loan:
    loan_id: int
    copy: Copy
    borrower_name: str
    due_date: date
    returned: bool = False
