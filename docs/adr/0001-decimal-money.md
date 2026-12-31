# 1. Keep quantities and costs as decimals

Status: accepted, built

## Context

A CSV can carry `9.65`. If that becomes a binary float, later sums drift and a valuation report no longer matches the rows that were imported.

## Decision

Store quantity and unit cost as `Numeric(18, 4)` and compute in Python with `Decimal`. Print the stored scale in JSON.

## Alternatives

- Float: simpler in JSON, wrong for money.
- Integer cents: good for money, awkward for quantities such as `1.2500`.

## Consequences

Clients must treat amounts as strings or decimals, not as IEEE floats. Reports add the stored values, they do not round on every line.
