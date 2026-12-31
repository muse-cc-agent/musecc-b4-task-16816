"""Currency exponent data and formatting helpers.

The legacy feed stores every amount in hundredths of the major unit.
The v2 schema stores minor units of the actual currency, so the
exponent table below is the data the conversion depends on. It covers
the ISO 4217 codes whose exponent differs from the common value of 2,
plus a set of common exponent 2 codes used by the synthetic feed.
"""

ZERO_EXPONENT = frozenset(["JPY", "KRW", "VND", "CLP", "ISK", "UGX"])
THREE_EXPONENT = frozenset(["BHD", "KWD", "OMR", "JOD", "TND", "IQD", "LYD"])

KNOWN_TWO_EXPONENT = frozenset([
    "USD", "EUR", "GBP", "SGD", "AUD", "CAD", "CHF", "CNY", "HKD",
    "NZD", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "MXN", "BRL",
    "ZAR", "INR", "THB", "MYR", "IDR", "PHP", "TWD", "AED", "SAR",
    "QAR", "ILS", "TRY", "RUB", "UAH", "RON", "BGN", "HRK", "ARS",
    "COP", "PEN", "KES", "NGN", "EGP", "PKR", "BDT", "LKR", "MMK",
])


def normalize_code(currency):
    """Return the uppercased code, or an empty string for non text."""
    if not isinstance(currency, str):
        return ""
    return currency.strip().upper()


def is_valid_code(currency):
    code = normalize_code(currency)
    return len(code) == 3 and code.isalpha() and code.isascii()


def exponent_for(currency):
    code = normalize_code(currency)
    if code in ZERO_EXPONENT:
        return 0
    if code in THREE_EXPONENT:
        return 3
    return 2


def scale_factor(currency):
    """Multiplier from hundredths of major unit to minor units.

    Exponent 2 currencies keep the value, exponent 3 multiply by ten,
    and exponent 0 divide by one hundred. Returned as a pair of
    numerator and denominator so callers can stay in exact integers.
    """
    exp = exponent_for(currency)
    if exp == 3:
        return (10, 1)
    if exp == 0:
        return (1, 100)
    return (1, 1)


def format_minor(minor, currency):
    """Render a minor unit amount as a decimal string for display."""
    exp = exponent_for(currency)
    sign = "-" if minor < 0 else ""
    digits = str(abs(int(minor)))
    if exp == 0:
        return sign + digits
    digits = digits.rjust(exp + 1, "0")
    return "%s%s.%s" % (sign, digits[:-exp], digits[-exp:])


def describe(currency):
    code = normalize_code(currency)
    return {
        "currency": code,
        "exponent": exponent_for(code),
        "known": code in KNOWN_TWO_EXPONENT
        or code in ZERO_EXPONENT or code in THREE_EXPONENT,
    }
