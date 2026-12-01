import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path

from models import Book, Copy, Loan
from store import load_catalog


class SqliteBookRepository:
    def __init__(self, db):
        self.db = db
        self.copies = {}

    def add_book(self, book):
        self.db.execute(
            """INSERT INTO books VALUES (?, ?, ?)
               ON CONFLICT(isbn) DO UPDATE SET title=excluded.title, author=excluded.author""",
            (book.isbn, book.title, book.author),
        )

    def add_new_books(self, books):
        cursor = self.db.executemany(
            """INSERT INTO books (isbn, title, author) VALUES (?, ?, ?)
               ON CONFLICT(isbn) DO NOTHING""",
            ((book.isbn, book.title, book.author) for book in books),
        )
        return cursor.rowcount

    def get_book(self, isbn):
        row = self.db.execute("SELECT title, author, isbn FROM books WHERE isbn=?", (isbn,)).fetchone()
        return Book(*row) if row else None

    def list_books(self):
        return [Book(*row) for row in self.db.execute("SELECT title, author, isbn FROM books ORDER BY rowid")]

    def add_copy(self, copy):
        self.db.execute(
            """INSERT INTO copies VALUES (?, ?, ?) ON CONFLICT(copy_id)
               DO UPDATE SET isbn=excluded.isbn, is_available=excluded.is_available""",
            (copy.copy_id, copy.book.isbn, copy.is_available),
        )
        self.copies[copy.copy_id] = copy

    def get_copy(self, copy_id):
        if copy_id not in self.copies:
            row = self.db.execute(
                "SELECT isbn, is_available FROM copies WHERE copy_id=?", (copy_id,)
            ).fetchone()
            if row is None:
                return None
            self.copies[copy_id] = Copy(copy_id, self.get_book(row[0]), bool(row[1]))
        return self.copies[copy_id]

    def list_copies(self, isbn=None):
        sql = "SELECT copy_id FROM copies"
        params = ()
        if isbn is not None:
            sql += " WHERE isbn=?"
            params = (isbn,)
        return [self.get_copy(row[0]) for row in self.db.execute(sql + " ORDER BY rowid", params)]

    def find_available_copy(self, isbn):
        return next((copy for copy in self.list_copies(isbn) if copy.is_available), None)


class SqliteLoanRepository:
    def __init__(self, db, books):
        self.db = db
        self.books = books
        self.loans = {}

    def next_id(self):
        value = self.db.execute("SELECT next_id FROM loan_sequence").fetchone()[0]
        self.db.execute("UPDATE loan_sequence SET next_id=next_id+1")
        return value

    def add(self, loan):
        self.save(loan)
        self.loans[loan.loan_id] = loan

    def save(self, loan):
        self.db.execute(
            """INSERT INTO loans VALUES (?, ?, ?, ?, ?) ON CONFLICT(loan_id)
               DO UPDATE SET copy_id=excluded.copy_id, borrower_name=excluded.borrower_name,
                             due_date=excluded.due_date, returned=excluded.returned""",
            (loan.loan_id, loan.copy.copy_id, loan.borrower_name, loan.due_date.isoformat(), loan.returned),
        )

    def get(self, loan_id):
        if loan_id not in self.loans:
            row = self.db.execute(
                "SELECT copy_id, borrower_name, due_date, returned FROM loans WHERE loan_id=?", (loan_id,)
            ).fetchone()
            if row is None:
                return None
            copy_id, borrower, due, returned = row
            self.loans[loan_id] = Loan(loan_id, self.books.get_copy(copy_id), borrower,
                                       date.fromisoformat(due), bool(returned))
        return self.loans[loan_id]

    def list(self):
        return [self.get(row[0]) for row in self.db.execute("SELECT loan_id FROM loans ORDER BY loan_id")]


@contextmanager
def repositories(path, write=False):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        if not write:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        books = SqliteBookRepository(db)
        loans = SqliteLoanRepository(db, books)
        yield books, loans
        if write:
            # The service updates these objects in place during checkout and return.
            for loan in loans.loans.values():
                loans.save(loan)
            for copy in books.copies.values():
                books.add_copy(copy)


def database_path() -> Path:
    return Path(os.getenv("LIBRARY_DB_PATH", Path(__file__).with_name("library.db")))


def database_reachable(path: Path) -> bool:
    try:
        uri = path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
            db.execute("SELECT 1 FROM books LIMIT 1").fetchone()
        return True
    except sqlite3.Error:
        return False


def initialize_database(path):
    schema = Path(__file__).with_name("schema.sql").read_text()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript("BEGIN IMMEDIATE;\n" + schema)
        if db.execute("SELECT 1 FROM books LIMIT 1").fetchone() is None:
            catalog = load_catalog()
            books = SqliteBookRepository(db)
            for book in catalog.list_books():
                books.add_book(book)
            for copy in catalog.list_copies():
                books.add_copy(copy)


if __name__ == "__main__":
    initialize_database(database_path())
