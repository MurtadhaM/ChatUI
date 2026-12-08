"""Write-only provider credentials and the editable fields exposed in Settings."""
from __future__ import annotations

import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from urllib.parse import urlsplit

from dotenv import set_key
from fastapi import HTTPException

from .config import BACKEND_DIR, settings

FIELDS = {
    "offline": (),
    "azure_openai": ("azure_openai_endpoint", "azure_openai_deployment", "azure_openai_api_version", "azure_openai_api_key"),
    "openai": ("openai_base_url", "openai_model", "openai_api_key"),
    "anthropic": ("anthropic_model", "anthropic_api_key"),
    "yuxor": ("yuxor_model", "chatui_yuxor_token"),
    "ollama": ("ollama_base_url", "ollama_model"),
}
SECRETS = {"azure_openai_api_key", "openai_api_key", "anthropic_api_key", "chatui_yuxor_token"}
config_lock = RLock()


def public_config() -> dict:
    with config_lock:
        return {
            "provider_config": {
                field: getattr(settings, field)
                for fields in FIELDS.values() for field in fields if field not in SECRETS
            },
            "credential_set": {key: bool(getattr(settings, key)) for key in SECRETS},
            "llm_temperature": settings.llm_temperature,
        }


def provider_updates(provider: str, fields: dict[str, str]) -> dict[str, str]:
    allowed = FIELDS[provider]
    if fields.keys() - set(allowed):
        raise HTTPException(422, "Unknown field for the selected provider.")
    changes = {k: v.strip() for k, v in fields.items() if k not in SECRETS or v.strip()}
    for key in allowed:
        value = changes.get(key, getattr(settings, key))
        if not value:
            raise HTTPException(422, f"Enter {key.replace('_', ' ')} in Settings.")
        if key.endswith(('_url', '_endpoint')):
            try:
                url = urlsplit(value)
                valid = url.hostname and url.scheme in ('https', 'http') and url.port != 0
                if url.scheme == 'http' and provider != 'ollama':
                    valid = valid and url.hostname in ('127.0.0.1', 'localhost', '::1')
            except ValueError:
                valid = False
            if not valid or url.username or url.password or url.query or url.fragment or any(c.isspace() for c in value):
                raise HTTPException(422, "Enter a valid provider endpoint without credentials, query, or fragment. Use HTTPS for a remote API key.")
            if value.rstrip('/') != getattr(settings, key).rstrip('/'):
                if any(secret not in changes for secret in SECRETS.intersection(allowed)):
                    raise HTTPException(422, "Re-enter the API key for the new endpoint.")
    return changes


def persist_env(updates: dict) -> None:
    """Replace the complete file before publishing any changes to live readers."""
    path = BACKEND_DIR / ".env"
    with config_lock:
        encoded = {}
        for key, value in updates.items():
            value = str(value)
            if any(c in value for c in ('\r', '\n', '\x00', '${')) or len(value) > 8192:
                raise HTTPException(422, "Configuration values must be single-line literals.")
            encoded[key.upper()] = "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"
        with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            staged = Path(temp.name)
        try:
            if path.exists():
                staged.write_bytes(path.read_bytes())
            for key, value in encoded.items():
                set_key(str(staged), key, value, quote_mode="never")
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)
        for key, value in updates.items():
            setattr(settings, key.lower(), value)
