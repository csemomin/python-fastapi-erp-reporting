# 2. Import the same file once

Status: accepted, built

## Context

A clerk uploads a file, the browser retries, and the same receipts would otherwise land twice. A row also carries `source_ref` or `invoice_ref`, so a second file can try to book a document that already exists.

## Decision

Identify an import by tenant and SHA-256 of the file. An optional `Idempotency-Key` is unique per tenant. A repeat returns the first result and writes nothing. A row whose `source_ref` or `invoice_ref` already exists is rejected, not applied again.

## Alternatives

- Trust the client not to retry. Retries happen.
- Delete and reload the month. That hides history and races with reports.

## Consequences

The same bytes cannot be imported twice for one tenant. A corrected file is a new hash, and rows that reuse an old reference are listed in the reject report.
