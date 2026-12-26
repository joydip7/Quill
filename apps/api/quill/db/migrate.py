"""Brings the database up to date: python -m quill.db.migrate"""

from pathlib import Path

from alembic import command
from alembic.config import Config

from quill.config import get_settings


def alembic_config(url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    config.set_main_option("path_separator", "os")
    config.attributes["url"] = url
    return config


def migrate(url: str) -> None:
    command.upgrade(alembic_config(url), "head")


if __name__ == "__main__":
    migrate(get_settings().database_url)
