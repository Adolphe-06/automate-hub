"""Command-line entry point for the read-only Binance Spot Demo preflight."""
from __future__ import annotations

import argparse
import sys

from trading_engine.config import Settings
from trading_engine.exchange.binance_spot import BinanceSpotDemoClient
from trading_engine.exchange.demo_api_verification import verify_spot_demo_read_api


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify read-only access to Binance Spot Demo (never places orders)."
    )
    parser.add_argument(
        "--symbol",
        action="append",
        required=True,
        help="Spot symbol to probe with one read-only trade-history row request; repeatable.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = Settings.from_env()
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    if not settings.api_key or not settings.api_secret:
        print(
            "Missing BINANCE_API_KEY or BINANCE_API_SECRET. "
            "Set both as local environment variables; do not paste them into chat.",
            file=sys.stderr,
        )
        return 2

    client = BinanceSpotDemoClient(settings)
    try:
        report = verify_spot_demo_read_api(client, symbols=tuple(args.symbol))
    except ValueError as exc:
        print(f"Preflight configuration error: {exc}", file=sys.stderr)
        return 2

    print(f"Host: {report.base_url}")
    for check in report.checks:
        status = "PASS" if check.passed else "FAIL"
        print(f"{status:4}  {check.name}  {check.detail}")
    print(
        "Result: "
        + ("ALL CHECKS PASSED" if report.all_checks_passed else "ONE OR MORE CHECKS FAILED")
    )
    return 0 if report.all_checks_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
