"""
Supabase credentials for shared suite activity (all deployments).

Streamlit Cloud → Settings → Secrets (paste TOML below).
Same block on Command Center and every suite app.

Environment fallback (local / CI):
  SUITE_SUPABASE_URL
  SUITE_SUPABASE_KEY
  SUITE_SUPABASE_ANON_KEY  (preferred for Auth sign-in; optional — falls back to SUPABASE_KEY)

A configured store is used only together with sign-in: see ``cloud_identity_misconfigured``.

Local development: sign-in off means every browser session gets its own temporary workspace (see
``suite_workspace_access``). To work in the persistent ``daniel`` workspace on your own machine, start the app
with ``MUSIC_LOCAL_SINGLE_USER=1``. The variable is ignored on Streamlit Community Cloud, when sign-in is on,
and when a cloud store is configured. It never grants admin rights.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

EXPECTED_SECRETS_TOML = """\
[suite_activity]
supabase_url = "https://YOUR_PROJECT_REF.supabase.co"
supabase_key = "YOUR_SERVICE_ROLE_KEY"
# Public anon key — required for Real Accounts email/password login (Supabase Auth API)
supabase_anon_key = "YOUR_ANON_PUBLIC_KEY"
# Same on phone, laptop, and every suite app (unified account memory)
suite_user_id = "daniel"
suite_user_email = "you@example.com"
# Dev only — Real Accounts UI + Supabase Auth (Sprint C/D)
# suite_auth_enabled = true
"""


@dataclass(frozen=True)
class SuiteCloudConfig:
    url: str
    key: str


@dataclass(frozen=True)
class SecretsProbe:
    """Safe diagnostics — never exposes secret values."""

    env_supabase_url_set: bool
    env_supabase_key_set: bool
    streamlit_secrets_available: bool
    suite_activity_section_found: bool
    supabase_url_found: bool
    supabase_key_found: bool
    top_level_url_found: bool
    top_level_key_found: bool
    secrets_error: str
    resolved_source: str  # env | suite_activity | top_level | none


def _coerce_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _mapping_get(block: Any, *names: str) -> str:
    """Read from dict or Streamlit Secrets section (not always isinstance(dict))."""
    if block is None:
        return ""
    for name in names:
        val: Any = None
        if isinstance(block, Mapping):
            val = block.get(name)
        elif hasattr(block, "get"):
            try:
                val = block.get(name)
            except Exception:
                val = None
        if val is None and hasattr(block, name):
            try:
                val = getattr(block, name)
            except Exception:
                val = None
        cleaned = _coerce_str(val)
        if cleaned:
            return cleaned
    return ""


def _empty_probe(*, secrets_error: str = "") -> SecretsProbe:
    return SecretsProbe(
        env_supabase_url_set=bool(os.environ.get("SUITE_SUPABASE_URL", "").strip()),
        env_supabase_key_set=bool(os.environ.get("SUITE_SUPABASE_KEY", "").strip()),
        streamlit_secrets_available=False,
        suite_activity_section_found=False,
        supabase_url_found=False,
        supabase_key_found=False,
        top_level_url_found=False,
        top_level_key_found=False,
        secrets_error=secrets_error,
        resolved_source="none",
    )


def _from_streamlit_secrets() -> tuple[str, str, SecretsProbe]:
    """Return (url, key, probe). Never raises."""
    try:
        import streamlit as st  # noqa: WPS433

        probe = replace(
            _empty_probe(),
            streamlit_secrets_available=True,
        )
        root = st.secrets
        block = None
        try:
            block = root.get("suite_activity")
        except Exception:
            try:
                block = root["suite_activity"]
            except Exception as exc:
                return "", "", replace(probe, secrets_error=f"suite_activity missing: {exc}")

        if block is not None:
            probe = replace(probe, suite_activity_section_found=True)
            url = _mapping_get(block, "supabase_url", "url", "SUPABASE_URL")
            key = _mapping_get(
                block, "supabase_key", "service_role_key", "key", "SUPABASE_KEY"
            )
            probe = replace(
                probe,
                supabase_url_found=bool(url),
                supabase_key_found=bool(key),
            )
            if url and key:
                return url, key, replace(probe, resolved_source="suite_activity")

        top_url = _mapping_get(root, "supabase_url", "SUITE_SUPABASE_URL", "url")
        top_key = _mapping_get(
            root, "supabase_key", "service_role_key", "SUITE_SUPABASE_KEY", "key"
        )
        probe = replace(
            probe,
            top_level_url_found=bool(top_url),
            top_level_key_found=bool(top_key),
        )
        if top_url and top_key:
            return top_url, top_key, replace(probe, resolved_source="top_level")

        if block is not None and not probe.supabase_url_found:
            err = (
                "[suite_activity] exists but supabase_url / supabase_key not found. "
                "Use exact key names (see admin panel TOML example)."
            )
        elif block is None:
            err = (
                "No [suite_activity] section in Streamlit secrets. "
                "Paste the TOML block from .streamlit/secrets.toml.example."
            )
        else:
            err = "supabase_url and supabase_key must both be set under [suite_activity]."
        return "", "", replace(probe, secrets_error=err)
    except Exception as exc:
        return "", "", _empty_probe(secrets_error=f"st.secrets unavailable: {exc}")


def probe_secrets() -> SecretsProbe:
    """Inspect how credentials would resolve (clears config cache)."""
    reset_cloud_config_cache()
    url = os.environ.get("SUITE_SUPABASE_URL", "").strip()
    key = os.environ.get("SUITE_SUPABASE_KEY", "").strip()
    if url and key:
        return replace(_empty_probe(), resolved_source="env")
    _, _, probe = _from_streamlit_secrets()
    return probe


@lru_cache(maxsize=1)
def _configured_cloud_config() -> SuiteCloudConfig | None:
    """Cloud store settings as configured, before the sign-in check below."""
    url = os.environ.get("SUITE_SUPABASE_URL", "").strip()
    key = os.environ.get("SUITE_SUPABASE_KEY", "").strip()
    if not url or not key:
        sec_url, sec_key, _probe = _from_streamlit_secrets()
        url = url or sec_url
        key = key or sec_key
    if not url or not key:
        return None
    return SuiteCloudConfig(url=url.rstrip("/"), key=key)


LOCAL_SINGLE_USER_ENV = "MUSIC_LOCAL_SINGLE_USER"
_COMMUNITY_CLOUD_ROOT = "/mount/src"
_APP_DIR = Path(__file__).resolve().parent
_logger = logging.getLogger(__name__)
_logged_states: set[str] = set()


def _log_once(state: str, message: str) -> None:
    if state not in _logged_states:
        _logged_states.add(state)
        _logger.warning(message)


def _sign_in_enabled() -> bool:
    """True only when sign-in is known to be on; a check that fails counts as off."""
    try:
        from suite_auth import is_auth_enabled  # noqa: WPS433 (lazy: suite_auth imports this module)

        return bool(is_auth_enabled())
    except Exception:
        return False


def _cloud_store_configured() -> bool:
    """True when a cloud store is configured; a check that fails counts as configured."""
    try:
        return _configured_cloud_config() is not None
    except Exception:
        return True


def cloud_identity_misconfigured() -> bool:
    """True when a cloud store is configured but sign-in is not enabled.

    Without sign-in there is no account to keep cloud rows apart by, so the store is treated as off for the
    whole process: no read, no write, no client. Stored rows are not touched.
    """
    if _sign_in_enabled() or not _cloud_store_configured():
        return False
    _log_once(
        "misconfigured",
        "Cloud saving is off: a cloud store is configured but sign-in is not enabled for this deployment. "
        "Each visitor's work stays in its own browser session.",
    )
    return True


def on_community_cloud() -> bool:
    """True when the app's files are under Streamlit Community Cloud's source mount."""
    path = _APP_DIR.as_posix()
    return path == _COMMUNITY_CLOUD_ROOT or path.startswith(_COMMUNITY_CLOUD_ROOT + "/")


def local_single_user_mode() -> bool:
    """One person on their own machine, by explicit opt-in (see the module docstring)."""
    if os.environ.get(LOCAL_SINGLE_USER_ENV, "").strip().lower() not in ("1", "true", "yes", "on"):
        return False
    return not (on_community_cloud() or _sign_in_enabled() or _cloud_store_configured())


def get_cloud_config() -> SuiteCloudConfig | None:
    """Cloud store settings, or None when no store is configured or sign-in is not enabled."""
    return None if cloud_identity_misconfigured() else _configured_cloud_config()


get_cloud_config.cache_clear = _configured_cloud_config.cache_clear  # type: ignore[attr-defined]


def cloud_storage_enabled() -> bool:
    return get_cloud_config() is not None


def reset_cloud_config_cache() -> None:
    _configured_cloud_config.cache_clear()
    _configured_auth_api_key.cache_clear()
    try:
        from suite_storage_supabase import reset_supabase_client_cache

        reset_supabase_client_cache()
    except ImportError:
        pass


def _auth_key_from_streamlit_secrets() -> str:
    try:
        import streamlit as st  # noqa: WPS433

        root = st.secrets
        block = None
        try:
            block = root.get("suite_activity")
        except Exception:
            try:
                block = root["suite_activity"]
            except Exception:
                block = None
        if block is not None:
            key = _mapping_get(
                block,
                "supabase_anon_key",
                "anon_key",
                "SUPABASE_ANON_KEY",
                "supabase_public_key",
            )
            if key:
                return key
        return _mapping_get(root, "supabase_anon_key", "anon_key", "SUPABASE_ANON_KEY")
    except Exception:
        return ""


def get_auth_api_key() -> str | None:
    """API key for Supabase Auth, or None while the cloud store is off (see ``get_cloud_config``)."""
    return None if cloud_identity_misconfigured() else _configured_auth_api_key()


@lru_cache(maxsize=1)
def _configured_auth_api_key() -> str | None:
    """
    API key for Supabase Auth (sign-in / sign-up / reset).

    Prefer the public anon key. Falls back to ``supabase_key`` (service role) for dev
    when anon is not set — anon is recommended for production auth flows.
    """
    env_anon = os.environ.get("SUITE_SUPABASE_ANON_KEY", "").strip()
    if env_anon:
        return env_anon
    secret_anon = _auth_key_from_streamlit_secrets()
    if secret_anon:
        return secret_anon
    cfg = get_cloud_config()
    return cfg.key if cfg else None


get_auth_api_key.cache_clear = _configured_auth_api_key.cache_clear  # type: ignore[attr-defined]
