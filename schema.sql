CREATE TABLE IF NOT EXISTS books (
    isbn TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    author TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS copies (
    copy_id TEXT PRIMARY KEY,
    isbn TEXT NOT NULL REFERENCES books(isbn),
    is_available INTEGER NOT NULL CHECK (is_available IN (0, 1))
);
CREATE TABLE IF NOT EXISTS loans (
    loan_id INTEGER PRIMARY KEY,
    copy_id TEXT NOT NULL REFERENCES copies(copy_id),
    borrower_name TEXT NOT NULL,
    due_date TEXT NOT NULL,
    returned INTEGER NOT NULL CHECK (returned IN (0, 1))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_loan_per_copy
ON loans(copy_id) WHERE returned = 0;

CREATE TABLE IF NOT EXISTS loan_sequence (
    next_id INTEGER NOT NULL
);
INSERT INTO loan_sequence SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM loan_sequence);
