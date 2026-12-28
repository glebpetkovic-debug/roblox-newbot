"""Settings that come from the environment.

The Roblox login cookie is the only secret this module reads. Roblox and
its tools use two names for it: ROBLOX_COOKIE and ROBLOSECURITY. A value
copied from a browser can carry spaces, quotes or the ".ROBLOSECURITY="
prefix, so the value is cleaned before any request sends it.
"""

import os

# Both names are accepted. ROBLOX_COOKIE wins when both are set.
COOKIE_VARIABLES = ("ROBLOX_COOKIE", "ROBLOSECURITY")
COOKIE_PREFIX = ".ROBLOSECURITY="


def clean_cookie(raw):
    """A bare cookie value: no spaces, no quotes, no field prefix."""
    value = str(raw or "").strip()
    while len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
        value = value[1:-1].strip()
    if value.startswith(COOKIE_PREFIX):
        value = value[len(COOKIE_PREFIX):].strip()
    # A pasted header form: "Cookie: .ROBLOSECURITY=..." or "ROBLOSECURITY=...".
    lowered = value.lower()
    for prefix in ("cookie:", "roblosecurity="):
        if lowered.startswith(prefix):
            value = value[len(prefix):].strip()
            lowered = value.lower()
    if value.startswith(COOKIE_PREFIX):
        value = value[len(COOKIE_PREFIX):].strip()
    return value


def load_roblox_cookie(environ=None):
    """Roblox cookie from ROBLOX_COOKIE or ROBLOSECURITY, or ""."""
    env = os.environ if environ is None else environ
    for name in COOKIE_VARIABLES:
        raw = env.get(name)
        if raw is None:
            continue
        value = clean_cookie(raw)
        if value:
            return value
    return ""
