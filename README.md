# Library Lending Service

In-memory domain model for lending books.

The library service supports checking out and returning copies, and listing
unreturned loans past their due date with `list_overdue(today)`.

## Layout
- `models.py`: dataclasses (Book, Copy, Loan)
- `store.py`: in-memory repositories (dict-backed)
- `library_service.py`: business rules + custom errors
- `tests/`: pytest suite

## Run tests
pip install pytest
pytest -v