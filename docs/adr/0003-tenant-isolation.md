# 3. Keep each tenant's rows apart

Status: accepted, built

## Context

Two invented companies share this service. A missing tenant filter would show one company's stock to the other.

## Decision

Every business table stores `tenant_id`. The API requires `X-Tenant`. Reads and writes look up that tenant first, then filter by its id. An import id from another tenant returns 404.

## Alternatives

- A database per company: stronger isolation, heavier to run for a demo.
- Row level security as in nestjs-erp-core: useful later, extra roles for this first version.

## Consequences

Tests import as `larkfield` and read as `northfield`. Adding row level security later would still need the same tenant column.
