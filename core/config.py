"""Fleet configuration loader. Reads .env + config/services.yaml."""

import os
from pathlib import Path
from functools import lru_cache

import yaml
from dotenv import load_dotenv

FLEET_ROOT = Path(__file__).parent.parent
ENV_PATH = FLEET_ROOT / ".env"
SERVICES_YAML = FLEET_ROOT / "config" / "services.yaml"

load_dotenv(ENV_PATH)


@lru_cache()
def load_services_config() -> dict:
    with open(SERVICES_YAML) as f:
        return yaml.safe_load(f)


def get_pricing(service: str, endpoint: str) -> float:
    cfg = load_services_config()
    return cfg.get("pricing", {}).get(service, {}).get(endpoint, 0.01)


# One API-key credit is worth $0.005 (the Starter pack rate). A call costs
# its x402 price in credits, rounded, and never less than 1, so a $0.03
# vendor check costs 6 credits instead of 1.
CREDIT_VALUE_USD = 0.005


def credits_for_price(price_usd: float) -> int:
    return max(1, round(price_usd / CREDIT_VALUE_USD))


def get_cache_ttl(service: str, endpoint: str) -> int:
    cfg = load_services_config()
    return cfg.get("cache_ttl", {}).get(service, {}).get(endpoint, 60)


def is_service_enabled(service: str) -> bool:
    cfg = load_services_config()
    return cfg.get("services", {}).get(service, {}).get("enabled", False)


class Settings:
    # Builder codes
    base_builder_code: str = os.getenv("BASE_BUILDER_CODE", "")
    kalshi_builder_code: str = os.getenv("KALSHI_BUILDER_CODE", "")
    polymarket_builder_code: str = os.getenv("POLYMARKET_BUILDER_CODE", "")
    hyperliquid_builder_code: str = os.getenv("HYPERLIQUID_BUILDER_CODE", "")

    # Coinbase
    coinbase_cdp_api_key: str = os.getenv("COINBASE_CDP_API_KEY", "")
    coinbase_cdp_api_secret: str = os.getenv("COINBASE_CDP_API_SECRET", "")

    # RPC
    base_rpc_url: str = os.getenv("BASE_RPC_URL", "")
    eth_rpc_url: str = os.getenv("ETH_RPC_URL", "")
    arb_rpc_url: str = os.getenv("ARB_RPC_URL", "")

    # Settlement
    settlement_wallet: str = os.getenv("SETTLEMENT_WALLET_ADDRESS", "")
    usdc_contract_base: str = os.getenv(
        "USDC_CONTRACT_BASE",
        "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
    )

    # Data source keys
    brave_search_api_key: str = os.getenv("BRAVE_SEARCH_API_KEY", "")
    kalshi_api_key: str = os.getenv("KALSHI_API_KEY", "")
    kalshi_api_secret: str = os.getenv("KALSHI_API_SECRET", "")
    polymarket_api_key: str = os.getenv("POLYMARKET_API_KEY", "")
    polymarket_api_secret: str = os.getenv("POLYMARKET_API_SECRET", "")
    polymarket_passphrase: str = os.getenv("POLYMARKET_PASSPHRASE", "")
    relayer_api_key: str = os.getenv("RELAYER_API_KEY", "")
    relayer_api_key_address: str = os.getenv("RELAYER_API_KEY_ADDRESS", "")
    signer_address: str = os.getenv("SIGNER_ADDRESS", "")

    # SAM.gov
    sam_gov_api_key: str = os.getenv("SAM_GOV_API_KEY", "")

    # Database
    fleet_db_host: str = os.getenv("FLEET_DB_HOST", "/var/run/postgresql")
    fleet_db_name: str = os.getenv("FLEET_DB_NAME", "neprovenance")
    fleet_db_user: str = os.getenv("FLEET_DB_USER", "mluekens")
    fleet_db_password: str = os.getenv("FLEET_DB_PASSWORD", "")
    fleet_db_schema: str = os.getenv("FLEET_DB_SCHEMA", "fleet")

    # Stripe
    stripe_secret_key: str = os.getenv("STRIPE_SECRET_KEY", "")
    stripe_webhook_secret: str = os.getenv("STRIPE_WEBHOOK_SECRET", "")

    # AWS Marketplace Agentic Commerce
    aws_quote_signing_key: str = os.getenv("AWS_QUOTE_SIGNING_KEY", "")
    aws_quote_signing_kid: str = os.getenv("AWS_QUOTE_SIGNING_KID", "pdg-aws-quote-1")
    aws_marketplace_product_id: str = os.getenv("AWS_MARKETPLACE_PRODUCT_ID", "")

    # Dashboard
    dashboard_key: str = os.getenv("DASHBOARD_KEY", "")

    # Server
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8402"))
    log_level: str = os.getenv("LOG_LEVEL", "info")

    @property
    def db_url(self) -> str:
        if self.fleet_db_host.startswith("/"):
            return (
                f"postgresql://{self.fleet_db_user}@"
                f"/{self.fleet_db_name}"
                f"?host={self.fleet_db_host}"
            )
        return (
            f"postgresql://{self.fleet_db_user}@"
            f"{self.fleet_db_host}/{self.fleet_db_name}"
        )


settings = Settings()
