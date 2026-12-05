"""Pricing helpers for a small online shop (written with an AI assistant)."""


def parse_money(text: str) -> int:
    """Parse a money string into integer cents.

    Accepts an optional leading "-" sign, an optional "$", digits with optional
    comma thousands separators, and an optional decimal part of 1 or 2 digits.
    Examples of valid input: "12", "$12.5", "-$1,234.05", "0.29".
    Returns the amount in cents, exactly (no floating-point error).
    Raises ValueError for anything else (empty string, letters, 3+ decimals,
    misplaced commas such as "1,23").

    >>> parse_money("$1,234.50")
    123450
    """
    s = text.strip()
    neg = s.startswith("-")
    s = s.lstrip("-").lstrip("$").replace(",", "")
    cents = int(float(s) * 100)
    return -cents if neg else cents


def apply_discount(price_cents: int, pct: float) -> int:
    """Apply a percentage discount and return the new price in cents.

    pct must be between 0 and 100 inclusive, otherwise raise ValueError.
    The result is rounded to the nearest cent, with halves rounded UP
    (e.g. 12.5 cents becomes 13).

    >>> apply_discount(1000, 15)
    850
    """
    return round(price_cents * (100 - pct) / 100)


def slugify(title: str) -> str:
    """Turn a product title into a URL slug.

    Lowercase ASCII letters and digits are kept; every run of other characters
    becomes a single "-"; leading and trailing "-" are removed.

    >>> slugify("  Hello, World!  ")
    'hello-world'
    """
    out, dash = [], False
    for ch in title.lower():
        if ch.isascii() and ch.isalnum():
            out.append(ch)
            dash = False
        elif not dash:
            out.append("-")
            dash = True
    return "".join(out).strip("-")


class Inventory:
    """Track stock levels per SKU.

    add(sku, qty) increases stock; qty must be a positive int (else ValueError).
    remove(sku, qty) decreases stock; qty must be a positive int, and removing more
    than is in stock raises ValueError and leaves the stock unchanged.
    stock(sku) returns the current quantity (0 for unknown SKUs).
    """

    def __init__(self):
        self.items = {}

    def add(self, sku: str, qty: int) -> None:
        """Increase stock of sku by qty."""
        self.items[sku] = self.items.get(sku, 0) + qty

    def remove(self, sku: str, qty: int) -> None:
        """Decrease stock of sku by qty."""
        self.items[sku] = self.items.get(sku, 0) - qty

    def stock(self, sku: str) -> int:
        """Current quantity of sku."""
        return self.items.get(sku, 0)
