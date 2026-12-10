# SQLite persistence for account activity

`AccountActivityStore` persists already-normalized `AccountActivityBatch`
pages in a local SQLite database. It is provider-neutral and does not call
Binance endpoints.

## Resume and transaction semantics

- `initialize_source(source, starting_cursor)` registers a trusted opaque
  provider cursor once; it never overwrites an existing checkpoint.
- The importer reads `get_next_cursor(source)`, requests the next provider
  page, maps and validates it into an `AccountActivityBatch`, then calls
  `commit_page(batch, expected_cursor, next_cursor)`.
- The page's records, import-page metadata, and next cursor are committed in
  one SQLite transaction. A failure leaves the previous cursor intact.
- A retry of the exact already-committed page is idempotent.
- Reusing an existing `(source, event_id)` with changed content is rejected.
  A duplicate identical event is not inserted twice.
- Cursors are opaque strings. The store does not invent provider pagination
  rules or calculate the next cursor.
- A non-final page can be committed so a later run can resume. Its
  `pages_exhausted` flag is stored, but it is not a source-completeness proof.

## Querying and precision

`list_records` returns canonical records ordered by event time, source, and
event ID. `count_records` and `count_pages` provide simple audit counts.
Amounts are stored as decimal strings and reconstructed as `Decimal`, so
binary floating-point conversion is avoided.

## Important limits

This storage layer does not verify that an endpoint is available on Binance
Spot Demo, does not establish the first historical cursor, and does not prove
that every page or every activity category was retrieved. It does not upgrade
the capability registry or create ledger evidence. Unknown activities remain
stored as `UNKNOWN` and must continue to block a complete reconciliation.
The database is local to the running environment; back it up before deleting
that environment.
