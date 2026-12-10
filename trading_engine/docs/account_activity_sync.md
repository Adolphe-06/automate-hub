# Resumable account activity synchronization

`sync_account_activity_source` is a provider-neutral coordinator over a
verified page adapter and `AccountActivityStore`.

## Flow

1. An operator or trusted importer initializes a source with a known provider
   cursor using `initialize_source`.
2. Each run reads the persisted cursor and asks the provider adapter for one
   normalized page for the exact requested interval.
3. The coordinator checks source and interval identity, then atomically stores
   the page and next opaque cursor.
4. If the page is not final, it continues up to `max_pages`. If the cap is
   reached, the latest cursor remains stored and a later run can resume.
5. Unknown activity types are persisted, counted, and keep the interval
   incomplete even if pagination is exhausted.

## Adapter contract

An adapter implements `fetch_activity_page(source, start_time_ms, end_time_ms,
cursor)` and returns an `AccountActivityBatch` plus a non-empty next cursor.
It must map only official, verified provider response fields into the
canonical model. The coordinator does not parse raw Binance payloads or
invent endpoint-specific pagination.

## Scope of the report

`source_interval_complete` means only that the requested page sequence was
exhausted without unclassified records. It is not proof of full historical
coverage, Binance Spot Demo support, or completeness across all ledger
categories. The capability registry and ledger evidence gates remain
mandatory.
