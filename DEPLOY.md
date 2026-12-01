# Deploy the Library Lending Service

## Fresh checkout

Use Git and CPython 3.13 on macOS or Linux. These commands check out the Week 4
branch and install the pinned runtime and test dependencies.

```bash
git clone --branch week-4-ci-import https://github.com/mayank-labs/Skill-me-internship.git
cd Skill-me-internship
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m pytest -v
```

## Configuration

| Setting | Default | Deployment use |
| --- | --- | --- |
| `LIBRARY_BACKEND` | `sqlite` | Use SQLite for persistent storage. The `memory` backend resets the catalog and loans on each restart. |
| `LIBRARY_DB_PATH` | `library.db` next to `app.py` | Choose an absolute file path on a persistent local volume. The service account needs write access to the parent directory for SQLite journals. |
| `PORT` | `8000` in the command below | Set the port passed to Uvicorn by your shell or process supervisor. |

## Initialize or migrate SQLite

Set the same database path for migration and startup. The example uses a data
directory in the current checkout. On a host that replaces its checkout on
deploy, point this variable at the mounted data volume.

```bash
export LIBRARY_BACKEND=sqlite
mkdir -p "$PWD/data"
export LIBRARY_DB_PATH="$PWD/data/library.db"
python -m sqlite_store
```

Both this command and application startup apply `schema.sql` inside a write
transaction. The current schema uses idempotent table and index creation
and is compatible with the Week 3 database. An empty catalog is seeded from
`catalog.csv`. Re-running initialization preserves existing books and loans.

## Start and check the service

With the virtual environment active, launch one worker. The search cache and
per-IP checkout limit live in that worker's memory. Configure your process
supervisor to run the command from the checkout with the settings above.

```bash
python -m uvicorn app:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 --no-access-log
```

Uvicorn uses production mode by default. Application middleware writes one
JSON request log per line to stderr with `method`, `path`, `status_code`, and
`duration_ms`. The command disables Uvicorn's duplicate access log. If a
reverse proxy supplies client IPs, configure Uvicorn's
`--forwarded-allow-ips` to trust that proxy's address.

From a second terminal, run the readiness check (adjust the port if needed).

```bash
curl --fail-with-body http://127.0.0.1:8000/health
```

A fresh instance returns HTTP 200 and
`{"status":"healthy","database":"connected","cache_size":0}`. The probe
opens the configured SQLite file read-only and queries the catalog. A missing
or unreadable catalog returns HTTP 503 with `database` set to `unreachable`.
Memory mode reports `database` as `memory`. Cache size counts distinct cached
searches and resets when cached results are cleared.

## Continuous integration

[Library CI](.github/workflows/ci.yml) runs on every push and pull request.
The Ubuntu runner checks out the revision, selects Python 3.13, installs
`requirements.txt`, runs `python -m pip check`, and executes
`python -m pytest -v` from the repository root. The fresh-checkout commands
above reproduce these steps locally. Tests create temporary databases and
exercise both storage backends. In GitHub, open **Actions → Library CI**,
select the run for your commit, then open the **tests** job and its
**Run unit, API and integration tests** step for individual results.
