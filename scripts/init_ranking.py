"""Initialize local shadow inference without printing credentials."""

import secrets
from pathlib import Path

from dotenv import dotenv_values, set_key


def main():
    env = Path(__file__).resolve().parents[1] / ".env"
    values = dotenv_values(env)
    if not values.get("SMARTFILES_RANKING_KEY"):
        set_key(str(env), "SMARTFILES_RANKING_KEY", secrets.token_hex(32))
    if not values.get("SMARTFILES_RANKING_URL"):
        set_key(str(env), "SMARTFILES_RANKING_URL", "http://127.0.0.1:8010")


if __name__ == "__main__":
    main()
