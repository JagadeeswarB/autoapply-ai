"""API keys and the mail app password, kept only in the .env file on this computer. Git ignores that file."""
import os

from dotenv import dotenv_values, set_key, unset_key

from services import paths

SERPAPI, CLAUDE, OPENAI = "SERPAPI_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"
MAIL = "MAIL_APP_PASSWORD"


def _file():
    return paths.ROOT / ".env"


def get(name):
    """Read at every use, so the website and the worker always see the newest key."""
    file = _file()
    return ((dotenv_values(file).get(name) if file.exists() else "") or os.getenv(name) or "").strip()


def save(name, value):
    value = value.strip()
    if not value:
        if _file().exists() and name in dotenv_values(_file()):
            unset_key(_file(), name)
        return
    if any(sign.isspace() or not sign.isprintable() for sign in value) or len(value) > 500:
        raise ValueError("That does not look like a key. Copy it again, without spaces.")
    _file().touch()
    set_key(_file(), name, value)


def hint(name):
    """Enough of a key to recognise it, and no more."""
    value = get(name)
    return f"ends in {value[-4:]}" if len(value) > 12 else "saved" if value else ""
