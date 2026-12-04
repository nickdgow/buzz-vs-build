"""Owner marking (Nov 11): label the site owner's own searches in the search log.

A secret code lives in OWNER_TOKEN (the server's .env, never committed). Opening any
page with ?owner=<code> once per browser leaves a cookie holding the code; later
searches from that browser are logged with who=owner, everyone else's with
who=visitor. ?owner=off clears the cookie. Without OWNER_TOKEN the feature is off.
No personal data is involved: the cookie only says "this is the owner".
"""

from __future__ import annotations

import hmac
import os
import re

import streamlit as st

TOKEN_ENV = "OWNER_TOKEN"
COOKIE = "bvb_owner"
OFF = "off"                       # ?owner=off clears this browser's mark
YEAR = 365 * 24 * 3600
# Long enough to guess only by brute force, and safe to put in a cookie as is
# (`openssl rand -hex 16` gives 32 such characters).
_TOKEN = re.compile(r"[A-Za-z0-9_-]{16,}")


def token() -> str | None:
    """The owner's secret code, or None when it's unset or not cookie-safe (feature off)."""
    value = os.environ.get(TOKEN_ENV, "").strip()
    return value if _TOKEN.fullmatch(value) else None


def matches(value: str | None, code: str | None) -> bool:
    """True when value is exactly the code (compared in constant time); False for anything else."""
    if not (isinstance(value, str) and isinstance(code, str) and value and code):
        return False
    return hmac.compare_digest(value.encode(), code.encode())


def cookie_script(code: str | None) -> str:
    """A script that marks this browser (code) or clears the mark (None).

    Secure is added on HTTPS only, so the mark also works on a local http:// test run.
    """
    value, age = (code, YEAR) if code else ("", 0)
    return ("<script>document.cookie = '" + f"{COOKIE}={value}; Max-Age={age}; Path=/; "
            "SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');</script>")


def cookie_value() -> str | None:
    """The owner cookie this browser sent when the visit began (None if it sent none).

    Anything but text counts as none (Streamlit's test runner has no real cookies).
    """
    value = st.context.cookies.get(COOKIE)
    return value if isinstance(value, str) else None
