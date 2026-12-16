from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: tuple[int, ...]
    db_path: str
    gemini_api_key: str | None


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    raw_admins = os.getenv("ADMIN_TELEGRAM_IDS", "").strip()
    admin_ids = tuple(
        int(x.strip()) for x in raw_admins.split(",") if x.strip().isdigit()
    )
    db_path = os.getenv("DB_PATH", "routine.db").strip() or "routine.db"
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip() or None
    return Config(
        bot_token=token,
        admin_ids=admin_ids,
        db_path=db_path,
        gemini_api_key=gemini_key,
    )
