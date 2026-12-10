from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    bot_token: str
    db_path: str
    admin_ids: frozenset[int]
    shop_name: str
    support_username: str | None
    order_ttl_min: int
    max_qty: int
    # Platega (SBP). Without credentials SBP works in demo mode only.
    platega_merchant_id: str | None
    platega_secret: str | None
    platega_base: str
    platega_return_url: str
    platega_poll_sec: int
    # Optional HTTPS callback endpoint for Platega (behind a reverse proxy)
    webhook_host: str | None
    webhook_port: int
    webhook_path: str
    # Demo payments: a "simulate payment" button. NEVER enable in production.
    demo_payments: bool

    @property
    def platega_enabled(self) -> bool:
        return bool(self.platega_merchant_id and self.platega_secret)


def _ids(raw: str) -> frozenset[int]:
    return frozenset(int(x) for x in raw.replace(" ", "").split(",") if x)


def load_config() -> Config:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN не задан (см. .env.example)")
    return Config(
        bot_token=token,
        db_path=os.getenv("DB_PATH", "shop.db"),
        admin_ids=_ids(os.getenv("ADMIN_IDS", "")),
        shop_name=os.getenv("SHOP_NAME", "Nova Store"),
        support_username=(os.getenv("SUPPORT_USERNAME") or "").lstrip("@") or None,
        order_ttl_min=int(os.getenv("ORDER_TTL_MIN", "20")),
        max_qty=int(os.getenv("MAX_QTY", "10")),
        platega_merchant_id=os.getenv("PLATEGA_MERCHANT_ID") or None,
        platega_secret=os.getenv("PLATEGA_SECRET") or None,
        platega_base=os.getenv("PLATEGA_BASE", "https://api.payplatform.cc").rstrip("/"),
        platega_return_url=os.getenv("PLATEGA_RETURN_URL", ""),
        platega_poll_sec=int(os.getenv("PLATEGA_POLL_SEC", "15")),
        webhook_host=os.getenv("WEBHOOK_HOST") or None,
        webhook_port=int(os.getenv("WEBHOOK_PORT", "8080")),
        webhook_path=os.getenv("WEBHOOK_PATH", "/platega/callback"),
        demo_payments=os.getenv("DEMO_PAYMENTS", "0") == "1",
    )
