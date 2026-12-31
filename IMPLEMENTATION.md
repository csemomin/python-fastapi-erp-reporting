# Implementation plan

This repo stays local until Momin approves publishing.

## Scope

A FastAPI service that imports inventory and sales CSV files for one tenant at a time, rejects bad rows, and answers stock and reconciliation questions.

## What it will not do

- Depend on nestjs-erp-core
- Host a public demo
- Claim tax, audit or accounting certification

## Design

- PostgreSQL, SQLAlchemy, Alembic
- Tenant chosen by `X-Tenant`
- File hash plus optional `Idempotency-Key` so a repeated upload does not book the same rows twice
- Money and quantities as `Decimal` / `Numeric`
- Seeded tenants `larkfield` and `northfield` with invented products
- pytest against PostgreSQL, GitHub Actions, `docker compose up`

## ADRs

1. Decimal quantities and costs
2. Idempotent imports
3. Tenant isolation
