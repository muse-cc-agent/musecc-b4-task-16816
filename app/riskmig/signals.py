"""Risk signal vocabulary: aliases, tokenizing, and severity weights.

The legacy feed spells signals in lower snake case, sometimes with
synonyms. The v2 schema uses one canonical upper snake case token per
signal. The alias table is data; how a record combines its signals
into a band is engine policy and lives with the engine.
"""

ALIASES = {
    "velocity": "VELOCITY",
    "geo_mismatch": "GEO_MISMATCH",
    "device_new": "NEW_DEVICE",
    "new_device": "NEW_DEVICE",
    "proxy_exit": "PROXY_EXIT",
    "amount_spike": "AMOUNT_SPIKE",
    "credential_risk": "CREDENTIAL_RISK",
    "watchlist_merchant": "WATCHLIST_MERCHANT",
}

SEVERITY = {
    "VELOCITY": 2,
    "GEO_MISMATCH": 3,
    "NEW_DEVICE": 1,
    "PROXY_EXIT": 4,
    "AMOUNT_SPIKE": 3,
    "CREDENTIAL_RISK": 5,
    "WATCHLIST_MERCHANT": 6,
}

WATCHLIST = "WATCHLIST_MERCHANT"


def raw_tokens(flags):
    """Split a legacy flags value into raw tokens.

    Accepts a comma separated string, a list or tuple of strings, or
    None. Anything else yields no tokens and lets validation of the
    surrounding record decide whether that matters.
    """
    if flags is None:
        return []
    if isinstance(flags, str):
        return flags.split(",")
    if isinstance(flags, (list, tuple)):
        return [item for item in flags if isinstance(item, str)]
    return []


def clean_token(token):
    return token.strip().lower().replace("-", "_").replace(" ", "_")


def canonical(token):
    cleaned = clean_token(token)
    if not cleaned:
        return ""
    if cleaned in ALIASES:
        return ALIASES[cleaned]
    return cleaned.upper()


def severity_of(signals):
    return sum(SEVERITY.get(signal, 1) for signal in signals)


def has_watchlist(signals):
    return WATCHLIST in signals
