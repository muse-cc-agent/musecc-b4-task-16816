"""Limit and offset parsing for list endpoints.

Kept separate from the HTTP handler so the bounds policy (default
page size, hard ceiling, rejection of negative values) is unit
testable without opening a socket.
"""

DEFAULT_LIMIT = 50
MAX_LIMIT = 500


class Page:
    def __init__(self, limit, offset):
        self.limit = limit
        self.offset = offset

    def slice(self, rows):
        return rows[self.offset:self.offset + self.limit]

    def envelope(self, rows):
        total = len(rows)
        page = self.slice(rows)
        return {
            "items": page,
            "total": total,
            "limit": self.limit,
            "offset": self.offset,
            "has_more": self.offset + len(page) < total,
        }


def parse_page(query):
    """Build a Page from a parsed query mapping of name to value list."""
    def one(name, default):
        values = query.get(name)
        if not values:
            return default
        try:
            return int(values[0])
        except (TypeError, ValueError):
            raise ValueError("%s must be an integer" % name)

    limit = one("limit", DEFAULT_LIMIT)
    offset = one("offset", 0)
    if limit <= 0:
        raise ValueError("limit must be positive")
    if offset < 0:
        raise ValueError("offset must not be negative")
    return Page(min(limit, MAX_LIMIT), offset)
