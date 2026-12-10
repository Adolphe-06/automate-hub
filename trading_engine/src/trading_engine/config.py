"""Environment configuration with safe defaults."""
from dataclasses import dataclass
import os

DEMO_BASE_URL = "https://demo-api.binance.com"


@dataclass(frozen=True)
class Settings:
    api_key: str = ""
    api_secret: str = ""
    base_url: str = DEMO_BASE_URL
    trading_enabled: bool = False
    app_env: str = "development"

    @classmethod
    def from_env(cls) -> "Settings":
        base_url = os.getenv("BINANCE_BASE_URL", DEMO_BASE_URL).rstrip("/")
        # Refuse accidental use of a live Binance host in this first demo-only milestone.
        if base_url != DEMO_BASE_URL:
            raise ValueError("This milestone accepts Binance Spot Demo only.")
        return cls(
            api_key=os.getenv("BINANCE_API_KEY", ""),
            api_secret=os.getenv("BINANCE_API_SECRET", ""),
            base_url=base_url,
            # Even if the environment says true, order placement is not implemented.
            trading_enabled=False,
            app_env=os.getenv("APP_ENV", "development"),
        )
