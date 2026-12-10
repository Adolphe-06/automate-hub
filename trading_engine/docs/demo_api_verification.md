# Binance Spot Demo read-only API preflight

The `verify_spot_demo_read_api` helper performs a controlled, bounded
preflight against the configured official Demo host only.

## Requests performed

- `GET /api/v3/ping`: public connectivity.
- `GET /api/v3/exchangeInfo`: public Spot symbol metadata.
- `GET /api/v3/account`: signed read-only account balances.
- For each explicitly supplied symbol, `GET /api/v3/myTrades` with
  `limit=1`: signed read-only trade-history permission and response shape.

The helper does not automatically guess symbols, download a full history,
place orders, call Futures, or call Wallet SAPI. It does not return balances
or trade contents. Error text is redacted to the exception class.

## How to use after Demo credentials are configured locally

```python
from trading_engine.config import Settings
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient
from trading_engine.exchange.demo_api_verification import verify_spot_demo_read_api

client = BinanceSpotDemoClient(Settings.from_env())
report = verify_spot_demo_read_api(client, symbols=("BTCUSDT",))
for check in report.checks:
    print(check.name, check.passed, check.detail)
```

Use only a Demo API key with read permission. Keep the key and secret in
environment variables or a secret manager, never in source code or chat.
Do not enable withdrawals, transfers, or live trading for this test.

## Interpretation

A successful check demonstrates that the tested Spot Demo read endpoint
responded for this key and symbol at that time. It does not prove complete
historical trade coverage, first-ever trade ID discovery, all-symbol coverage,
or account-wide PnL completeness. The capability registry remains conservative
until the result is reviewed and the exact coverage limitations are recorded.

## Wallet SAPI

The Spot Demo guide instructs API users to follow the Spot API documentation
with the Demo REST base URL. Wallet history APIs are documented separately
under SAPI. The Demo guide does not explicitly confirm Wallet SAPI availability.
No deposit, withdrawal, transfer, reward, conversion, or dust endpoint is
called or marked Demo-verified by this preflight.
