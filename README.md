# python-fastapi-erp-reporting

Import inventory and sales CSV files, reject bad rows, and read stock and reconciliation reports.

[![CI](https://github.com/csemomin/python-fastapi-erp-reporting/actions/workflows/ci.yml/badge.svg)](https://github.com/csemomin/python-fastapi-erp-reporting/actions/workflows/ci.yml)

This is a public personal project. The companies, products and files are invented. It does not depend on nestjs-erp-core.

## The problem

A warehouse sends a spreadsheet at the end of the day.

- One row has a product code that does not exist, and a silent import would create stock from nowhere.
- The browser retries the upload, and the same goods receipt is booked twice.
- Sales say 8 washers left the dock, while stock issues say 10, and nobody sees the gap.
- A second company uses the same service, and a missing filter shows the first company's stock.

This service keeps valid rows, lists the rejected ones, and answers those questions with reports.

## What is built

| Area | Status |
| --- | --- |
| CSV upload for inventory movements and sales | Built |
| Row-level validation and a reject report | Built |
| Idempotent re-import of the same file | Built |
| Monthly stock movements, valuation, reconciliation | Built |
| Second tenant for isolation tests | Built |
| Login, roles, a user interface | Not built |

## Sample input and output

Inventory file [`fixtures/larkfield-inventory.csv`](fixtures/larkfield-inventory.csv):

```csv
sku,warehouse,movement_type,quantity,unit_cost,occurred_on,source_ref
BLT-0850,DOCK,receipt,80,9.65,2026-12-02,GR-1001
```

A bad file still imports the good rows. `GET /api/v1/imports/{id}/rejects` returns the line number and the reason.

Reconciliation for December 2026 shows washers: sales 8, issued 10, difference -2.

## Run it

You need Docker.

```sh
docker compose up
```

Then open <http://localhost:8000/docs>. Send `X-Tenant: larkfield` or `X-Tenant: northfield`.

```sh
curl -s http://localhost:8000/api/v1/reports/reconciliation?year=2026\&month=12 \
  -H 'X-Tenant: larkfield'
```

To start over, run `docker compose down --volumes`.

To work on the code with Python 3.12 or later, start PostgreSQL from compose, copy [`.env.example`](.env.example), then:

```sh
pip install '.[dev]'
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000
```

| Variable | Meaning | Default |
| --- | --- | --- |
| `DATABASE_URL` | PostgreSQL URL | see `.env.example` |

## Architecture

```mermaid
flowchart LR
  client[Client] -->|"CSV or report query"| api[FastAPI]
  api --> validate[Row validation]
  validate --> db[(PostgreSQL)]
  api --> reports[Stock and reconciliation queries]
  reports --> db
```

Main files: [`app/imports.py`](app/imports.py), [`app/reports.py`](app/reports.py), [`app/main.py`](app/main.py).

## Key decisions

1. [Decimals, not floats](docs/adr/0001-decimal-money.md)
2. [The same file is imported once](docs/adr/0002-idempotent-imports.md)
3. [Each tenant sees only its rows](docs/adr/0003-tenant-isolation.md)

## Tests

```sh
docker compose run --rm --build test
```

| Claim | Test |
| --- | --- |
| Bad rows are rejected and listed | [`test_rejects_bad_rows_and_keeps_good_ones`](tests/test_imports.py) |
| The same file does not book rows twice | [`test_repeated_file_does_not_book_rows_twice`](tests/test_imports.py) |
| Another tenant cannot read an import | [`test_other_tenant_cannot_read_an_import`](tests/test_imports.py) |
| Another tenant cannot see stock | [`test_northfield_starts_empty_and_cannot_see_larkfield_stock`](tests/test_reports.py) |
| Sales and issues that do not match show up | [`test_reconciliation_shows_sales_that_were_not_issued`](tests/test_reports.py) |

[GitHub Actions](.github/workflows/ci.yml) runs lint, tests and `docker compose up`.

## Limitations

There is no login and no screen. Tenant is a header, which is enough to test isolation and not enough for a public deployment. Valuation uses the unit cost on each movement, not a running average. There is no hosted demo.

## License

[MIT](LICENSE)
