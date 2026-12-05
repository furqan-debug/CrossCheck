# Parse one CSV line

Split a single line of CSV text into fields, following the common CSV rules (RFC 4180):

- Fields are separated by commas.
- A field may be wrapped in double quotes. Inside a quoted field, commas are literal and a doubled quote `""` stands for one `"` character.
- The surrounding quotes are not part of the value: `"a,b"` gives `a,b`.
- Quotes inside an *unquoted* field are kept as ordinary characters: `ab"c` gives `ab"c`.
- Whitespace is preserved exactly; nothing is trimmed.
- Empty fields are allowed: `a,,b` gives `["a", "", "b"]` and `a,` gives `["a", ""]`.
- An empty line gives `[""]`.
- An opening quote that is never closed raises `ValueError`.
- A closing quote that is followed by anything other than a comma or the end of the line raises `ValueError` (e.g. `"ab"c`).

## Signature
```python
def parse_csv_line(line: str) -> list[str]:
```

## Examples
```python
assert parse_csv_line('name,"Smith, John",42') == ["name", "Smith, John", "42"]
assert parse_csv_line('"say ""hi""",x') == ['say "hi"', "x"]
```
