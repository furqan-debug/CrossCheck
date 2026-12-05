# Run-length encoding

Compress a string by replacing each run of the same character with the character
followed by the length of the run. Every run gets a count, including runs of length 1.

- `"aaabcc"` becomes `"a3b1c2"`.
- Runs of 10 or more use the full number: 12 `x` characters become `"x12"`.
- The function is case-sensitive: `"aA"` becomes `"a1A1"`.
- Spaces and punctuation are characters like any other.
- An empty string returns an empty string.
- If the input is not a `str`, raise `TypeError`.

## Signature
```python
def rle_encode(s: str) -> str:
```

## Examples
```python
assert rle_encode("aaabcc") == "a3b1c2"
assert rle_encode("") == ""
```
