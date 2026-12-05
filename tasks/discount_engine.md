# Shopping cart pricing

Compute the total price of a shopping cart in integer **cents** after promotions.

`cart` is a list of `(sku, unit_price_cents, quantity)` tuples. The same SKU may appear
more than once; treat its quantities as combined. `promos` is a dict from SKU to a promo:

- `("bogo",)` — buy one get one free: for that SKU, every second unit is free (5 units → pay for 3).
- `("bulk", min_qty, pct)` — if the combined quantity of that SKU is at least `min_qty`, that SKU's subtotal gets `pct` percent off.
- At most one promo per SKU. SKUs without a promo are charged in full.

After per-SKU promos, apply an order-wide coupon `coupon_pct` (0–100) to the whole
subtotal. Round **only once, at the very end**, to the nearest cent using round-half-up
(e.g. 0.5 cents rounds up to 1). Rules:

- A quantity of 0 contributes nothing; a negative quantity or negative price raises `ValueError`.
- `coupon_pct` outside 0–100 raises `ValueError`.
- An empty cart totals 0.

## Signature
```python
def cart_total(cart: list[tuple[str, int, int]], promos: dict, coupon_pct: float = 0) -> int:
```

## Examples
```python
assert cart_total([("tea", 250, 2)], {}) == 500
assert cart_total([("tea", 250, 3)], {"tea": ("bogo",)}) == 500
```
