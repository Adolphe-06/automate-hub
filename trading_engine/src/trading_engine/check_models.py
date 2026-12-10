"""Run a provider-only smoke test for the configured eight-agent council."""
from __future__ import annotations

import sys

from trading_engine.agents.llm_adapter import verify_model_council


def main() -> int:
    try:
        results = verify_model_council()
    except Exception as exc:
        # Adapter errors are deliberately sanitized; never print environment secrets.
        print(f"MODEL CHECK FAILED: {exc}", file=sys.stderr)
        return 1

    for item in results:
        print(
            f"OK | {item['role']} | {item['provider']} | {item['model']}"
        )
    print("All eight configured model endpoints returned valid JSON.")
    print("This check does not connect to Binance or place orders.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
