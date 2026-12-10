# Canonical account activity normalization

## Purpose

The account activity layer defines one strict internal record shape for future
exchange adapters. It does **not** parse or guess Binance Wallet SAPI payloads.
Each provider adapter must first be implemented against a verified official
response schema and map its response into the canonical keys below.

## Canonical row

- `source`: one of the six required ledger source identifiers.
- `event_id`: stable provider event identifier, unique within the imported batch.
- `event_time_ms`: Unix timestamp in milliseconds.
- `asset`: uppercase asset code.
- `amount`: positive decimal amount, retained in its original asset.
- `impact`: `external_inflow`, `external_outflow`, `internal_transfer`,
  `income`, `fee`, or `unknown`.
- `source_type`: provider activity type mapped by the adapter.
- `status` and `reference`: optional provider status/reference.

## Safety rules

- Decimal precision is preserved; binary floats are not used for amounts.
- No asset is assumed equal to USDT or another stablecoin.
- Unknown impact classifications are preserved and counted as unclassified.
  They block complete ledger reconciliation.
- Duplicate event IDs, wrong source, invalid timestamps, invalid amounts,
  out-of-range events, and unexpected adapter fields are rejected.
- Records are sorted deterministically by timestamp and event ID.
- An exhausted pagination flag is necessary but does not by itself prove source
  completeness or Demo endpoint support. Capability and interval evidence
  gates remain separate and mandatory.

## Deliberate limitation

This is a canonical normalization boundary, not a Binance endpoint adapter.
No Binance Wallet endpoint is called by this module, and no capability status
is upgraded as a result of these tests.
