# Integer to Roman numeral

Convert an integer to a Roman numeral using standard subtractive notation
(I=1, V=5, X=10, L=50, C=100, D=500, M=1000; 4 is IV, 9 is IX, 40 is XL,
90 is XC, 400 is CD, 900 is CM).

- Valid input is an integer from 1 to 3999 inclusive.
- For any integer outside that range, raise `ValueError`.
- `bool` values are not accepted: raise `TypeError` for `True`/`False` and for any non-int.

## Signature
```python
def to_roman(n: int) -> str:
```

## Examples
```python
assert to_roman(1994) == "MCMXCIV"
assert to_roman(3) == "III"
```
