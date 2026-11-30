# Library Lending Service

A small FastAPI app for searching a catalog, borrowing a copy for 14 days, and
returning it. SQLite stores the catalog and loans in `library.db` across restarts.
Startup runs `schema.sql` and seeds an empty catalog from `catalog.csv`.
Set `LIBRARY_DB_PATH` to choose another database file. Set
`LIBRARY_BACKEND=memory` to use a fresh in-memory catalog for each app instance.

## Run locally

From the project directory, create a virtual environment on macOS or Linux
and start the development server.

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

Open the [interactive API docs](http://127.0.0.1:8000/docs) to try the endpoints.

| Method | Route | What it does |
| --- | --- | --- |
| GET | `/books` | Lists the catalog, including each book’s ISBN. |
| GET | `/books/search?q=algorithms` | Returns up to 10 matching books with their scores. |
| GET | `/stats` | Returns search cache hits and misses for this app instance. |
| POST | `/checkout` | Accepts an ISBN and borrower name and returns the loan. Returns 409 when no copy is available. |
| GET | `/loans/{loan_id}` | Looks up a loan. Returns 404 for an unknown ID. |
| POST | `/return/{loan_id}` | Returns the copy. Returns 404 for an unknown loan or 409 for a second return. |

Use `GET /books?page=2&page_size=10` to fetch books 11 through 20 in catalog
order. With either parameter supplied, the other defaults to page 1 or a page
size of 10. Both accept positive integers. A page beyond the catalog returns
an empty list. Plain `GET /books` returns the full catalog.

For example, send this JSON to `POST /checkout`, then use the response’s
`loan_id` to look up or return the loan.

```json
{"isbn": "9780000000001", "borrower_name": "Asha"}
```

## Search ranking

Search ignores case and trims surrounding spaces. An exact title earns 10
points, a title containing the query earns 5, and an author containing the
query earns 3. These scores add up. Searching for `algorithms` gives
*Algorithms* 15 points and *Introduction to Algorithms* 5. Higher scores come
first, with ties in catalog order. A blank query returns an empty list.

Each app instance caches ranked results for up to 128 distinct queries in an
`OrderedDict`. Searching for `Algorithms` and then `algorithms` uses the same
entry, so the second search skips the catalog read and ranking. Each hit moves
the entry to the most recently used position. When the cache fills, adding a
new query evicts the least recently used entry.

A successful checkout or return clears all cached results in that instance.
The hit and miss counters at `GET /stats` accumulate across these clears and
reset when the app restarts. Blank queries bypass the cache and both counters.

## Concurrent checkouts

The SQLite repositories in `sqlite_store.py` start each checkout or return
with `BEGIN IMMEDIATE`. When two borrowers request the last copy, the first
transaction acquires the write lock before checking availability and commits
the loan and copy update together. The second checkout then sees the copy
on loan and returns HTTP 409. A unique index on `loans(copy_id)` for rows
where `returned = 0` also enforces one open loan per copy.

## Code and tests

`app.py` handles HTTP requests and maps service exceptions to status codes.
`library_service.py` handles lending, overdue loans, and ranking. The book,
copy, and loan dataclasses live in `models.py`. The in-memory repositories and
CSV loader live in `store.py`.

Run the service and API tests from the project directory with the virtual
environment active.

```bash
python -m pytest -v
```
