"""Builds benchmark/problems_hard.json: 16 harder problems (classes, parsers,
algorithms) where small models make subtle mistakes.

Same rules as build_problems.py: hidden tests are never shown to any agent;
every reference solution must pass its own hidden tests.

    python benchmark/build_hard.py
"""
import json
from pathlib import Path

from build_problems import P, add, self_check

P.clear()

add("lru_cache", "LRU cache", """
    Implement a fixed-capacity cache that evicts the least recently used entry when full.
    LRUCache(capacity): if capacity < 1 raise ValueError.
    get(key) returns the value or None if missing; a successful get marks the key most recently used.
    put(key, value) inserts or updates; updating an existing key changes its value AND marks it
    most recently used, without evicting anything. Inserting a new key into a full cache first
    evicts the least recently used key. len(cache) is the number of entries.
    `key in cache` reports membership and does NOT change recency.
    """, "class LRUCache:\n    def __init__(self, capacity: int): ...\n    def get(self, key): ...\n"
         "    def put(self, key, value) -> None: ...\n    def __len__(self) -> int: ...\n"
         "    def __contains__(self, key) -> bool: ...",
    ["c = LRUCache(2)\nc.put('a', 1)\nc.put('b', 2)\nc.get('a')\nc.put('c', 3)\nassert c.get('b') is None"], """
    from collections import OrderedDict
    class LRUCache:
        def __init__(self, capacity):
            if capacity < 1:
                raise ValueError(capacity)
            self.cap, self.d = capacity, OrderedDict()
        def get(self, key):
            if key not in self.d:
                return None
            self.d.move_to_end(key)
            return self.d[key]
        def put(self, key, value):
            if key in self.d:
                self.d.move_to_end(key)
            elif len(self.d) >= self.cap:
                self.d.popitem(last=False)
            self.d[key] = value
        def __len__(self):
            return len(self.d)
        def __contains__(self, key):
            return key in self.d
    """, [
        "c = LRUCache(2)\nc.put('a', 1)\nc.put('b', 2)\nc.put('a', 10)\nc.put('c', 3)\nassert c.get('b') is None and c.get('a') == 10",
        "c = LRUCache(2)\nc.put('a', 1)\nc.put('b', 2)\nc.put('b', 3)\nassert len(c) == 2 and c.get('a') == 1",
        "c = LRUCache(2)\nc.put('a', 1)\nc.put('b', 2)\nassert 'a' in c\nc.put('c', 3)\nassert 'a' not in c",
        "c = LRUCache(1)\nc.put('a', 1)\nc.put('b', 2)\nassert c.get('a') is None and c.get('b') == 2 and len(c) == 1",
        "try:\n    LRUCache(0)\n    assert False\nexcept ValueError:\n    pass",
        "c = LRUCache(3)\nfor k in 'abc':\n    c.put(k, k)\nc.get('a')\nc.get('b')\nc.put('d', 'd')\nassert 'c' not in c and len(c) == 3",
        "c = LRUCache(2)\nc.put(1, None)\nassert 1 in c and c.get(1) is None",
    ])

add("token_bucket", "Token-bucket rate limiter", """
    TokenBucket(capacity, refill_per_sec): holds at most `capacity` tokens and starts FULL at time 0.0.
    Tokens refill continuously at refill_per_sec per second. Non-positive capacity or rate -> ValueError.
    allow(now, cost=1): first add tokens earned since the previous call (or since time 0 for the first
    call), never exceeding capacity; then if at least `cost` tokens are available remove them and
    return True, else remove nothing and return False. If `now` is earlier than the previous call's
    `now` raise ValueError. Non-positive cost -> ValueError. cost > capacity simply returns False.
    tokens(now): tokens available at `now` (after refilling) without consuming any.
    """, "class TokenBucket:\n    def __init__(self, capacity: float, refill_per_sec: float): ...\n"
         "    def allow(self, now: float, cost: float = 1) -> bool: ...\n    def tokens(self, now: float) -> float: ...",
    ["b = TokenBucket(2, 1)\nassert b.allow(0.0) is True\nassert b.allow(0.0) is True\nassert b.allow(0.0) is False"], """
    class TokenBucket:
        def __init__(self, capacity, refill_per_sec):
            if capacity <= 0 or refill_per_sec <= 0:
                raise ValueError("bad config")
            self.cap, self.rate, self.t, self.last = capacity, refill_per_sec, float(capacity), 0.0
        def _refill(self, now):
            if now < self.last:
                raise ValueError("clock went backwards")
            self.t = min(self.cap, self.t + (now - self.last) * self.rate)
            self.last = now
        def allow(self, now, cost=1):
            if cost <= 0:
                raise ValueError(cost)
            self._refill(now)
            if self.t >= cost:
                self.t -= cost
                return True
            return False
        def tokens(self, now):
            self._refill(now)
            return self.t
    """, [
        "b = TokenBucket(5, 1)\nassert abs(b.tokens(100.0) - 5) < 1e-9",
        "b = TokenBucket(3, 1)\nfor _ in range(3):\n    b.allow(0)\nassert abs(b.tokens(1.5) - 1.5) < 1e-9",
        "b = TokenBucket(2, 1)\nb.allow(5.0)\ntry:\n    b.allow(4.0)\n    assert False\nexcept ValueError:\n    pass",
        "b = TokenBucket(2, 1)\nassert b.allow(0, cost=3) is False and abs(b.tokens(0) - 2) < 1e-9",
        "b = TokenBucket(2, 0.5)\nb.allow(0)\nb.allow(0)\nassert b.allow(1.0) is False\nassert b.allow(2.0) is True",
        "try:\n    TokenBucket(0, 1)\n    assert False\nexcept ValueError:\n    pass",
        "b = TokenBucket(2, 1)\ntry:\n    b.allow(0, cost=0)\n    assert False\nexcept ValueError:\n    pass",
        "b = TokenBucket(1, 1)\nassert b.allow(0.0)\nassert b.allow(0.0) is False\nassert b.allow(0.0) is False\nassert b.allow(1.0)",
    ])

add("parse_csv_line", "Parse one CSV line", """
    Split one CSV line into fields (RFC 4180 style). Fields are separated by commas. A field may be
    wrapped in double quotes; inside, commas are literal and "" means one " character. The wrapping
    quotes are not part of the value. Quotes inside an UNQUOTED field are ordinary characters
    (ab"c -> ab"c). Whitespace is preserved. Empty fields are allowed (a,,b -> ["a","","b"],
    a, -> ["a",""]). An empty line gives [""]. An unclosed quote raises ValueError. A closing quote
    followed by anything other than a comma or end of line raises ValueError.
    """, "def parse_csv_line(line: str) -> list[str]:",
    ["assert parse_csv_line('name,\"Smith, John\",42') == ['name', 'Smith, John', '42']"], """
    def parse_csv_line(line):
        out, i, n = [], 0, len(line)
        while True:
            if i < n and line[i] == '"':
                i += 1
                buf = []
                while True:
                    if i >= n:
                        raise ValueError("unclosed quote")
                    if line[i] == '"':
                        if i + 1 < n and line[i + 1] == '"':
                            buf.append('"')
                            i += 2
                            continue
                        i += 1
                        break
                    buf.append(line[i])
                    i += 1
                if i < n and line[i] != ",":
                    raise ValueError("text after closing quote")
                out.append("".join(buf))
            else:
                j = line.find(",", i)
                j = n if j == -1 else j
                out.append(line[i:j])
                i = j
            if i >= n:
                return out
            i += 1  # skip comma
    """, [
        "assert parse_csv_line('') == ['']",
        "assert parse_csv_line('a,,b') == ['a', '', 'b']",
        "assert parse_csv_line('a,') == ['a', '']",
        "assert parse_csv_line(',') == ['', '']",
        "assert parse_csv_line('\"say \"\"hi\"\"\",x') == ['say \"hi\"', 'x']",
        "assert parse_csv_line('ab\"c,d') == ['ab\"c', 'd']",
        "assert parse_csv_line(' a , b ') == [' a ', ' b ']",
        "assert parse_csv_line('\"\"') == ['']",
        "assert parse_csv_line('\"a,b\",\"\"') == ['a,b', '']",
        "try:\n    parse_csv_line('\"abc')\n    assert False\nexcept ValueError:\n    pass",
        "try:\n    parse_csv_line('\"ab\"c')\n    assert False\nexcept ValueError:\n    pass",
    ])

add("bank", "Bank ledger", """
    In-memory bank, money in integer cents. open_account(owner, initial=0) returns ids 1, 2, 3, ...
    in order; negative initial -> ValueError. deposit/withdraw(account_id, amount): amount must be a
    positive int else ValueError. Withdrawing more than the balance -> ValueError, balance unchanged.
    transfer(from_id, to_id, amount) is atomic: on any failure NO balance changes; same account ->
    ValueError. Unknown account id -> KeyError. balance(id) returns cents. history(id) returns a list of
    (kind, amount) tuples in order, kinds: "open", "deposit", "withdraw", "transfer_in", "transfer_out";
    opening records ("open", initial); failed operations are not recorded; the returned list is a copy.
    """, "class Bank:\n    def open_account(self, owner: str, initial: int = 0) -> int: ...\n"
         "    def deposit(self, account_id: int, amount: int) -> None: ...\n"
         "    def withdraw(self, account_id: int, amount: int) -> None: ...\n"
         "    def transfer(self, from_id: int, to_id: int, amount: int) -> None: ...\n"
         "    def balance(self, account_id: int) -> int: ...\n"
         "    def history(self, account_id: int) -> list[tuple[str, int]]: ...",
    ["b = Bank()\nx = b.open_account('Ali', 1000)\ny = b.open_account('Sara')\nb.transfer(x, y, 300)\nassert b.balance(x) == 700 and b.balance(y) == 300"], """
    class Bank:
        def __init__(self):
            self.bal, self.hist = {}, {}
        def _chk(self, i):
            if i not in self.bal:
                raise KeyError(i)
        @staticmethod
        def _amt(a):
            if not isinstance(a, int) or isinstance(a, bool) or a <= 0:
                raise ValueError(a)
        def open_account(self, owner, initial=0):
            if initial < 0:
                raise ValueError(initial)
            i = len(self.bal) + 1
            self.bal[i], self.hist[i] = initial, [("open", initial)]
            return i
        def deposit(self, i, a):
            self._chk(i); self._amt(a)
            self.bal[i] += a; self.hist[i].append(("deposit", a))
        def withdraw(self, i, a):
            self._chk(i); self._amt(a)
            if a > self.bal[i]:
                raise ValueError("insufficient")
            self.bal[i] -= a; self.hist[i].append(("withdraw", a))
        def transfer(self, f, t, a):
            self._chk(f); self._chk(t); self._amt(a)
            if f == t:
                raise ValueError("same account")
            if a > self.bal[f]:
                raise ValueError("insufficient")
            self.bal[f] -= a; self.bal[t] += a
            self.hist[f].append(("transfer_out", a)); self.hist[t].append(("transfer_in", a))
        def balance(self, i):
            self._chk(i)
            return self.bal[i]
        def history(self, i):
            self._chk(i)
            return list(self.hist[i])
    """, [
        "b = Bank()\nx = b.open_account('A', 100)\ny = b.open_account('B')\ntry:\n    b.transfer(x, y, 500)\nexcept ValueError:\n    pass\nassert b.balance(x) == 100 and b.balance(y) == 0",
        "b = Bank()\nx = b.open_account('A', 100)\ntry:\n    b.transfer(x, 99, 50)\nexcept KeyError:\n    pass\nelse:\n    assert False\nassert b.balance(x) == 100",
        "b = Bank()\nx = b.open_account('A', 100)\ntry:\n    b.withdraw(x, 101)\n    assert False\nexcept ValueError:\n    pass\nassert b.history(x) == [('open', 100)]",
        "b = Bank()\nx = b.open_account('A')\nh = b.history(x)\nh.append(('deposit', 5))\nassert b.history(x) == [('open', 0)]",
        "b = Bank()\nx = b.open_account('A', 10)\nfor bad in (0, -5, 2.5):\n    try:\n        b.deposit(x, bad)\n        assert False\n    except ValueError:\n        pass\nassert b.balance(x) == 10",
        "b = Bank()\nx = b.open_account('A', 10)\ntry:\n    b.transfer(x, x, 5)\n    assert False\nexcept ValueError:\n    pass",
        "b = Bank()\nassert [b.open_account(n) for n in 'abc'] == [1, 2, 3]",
        "b = Bank()\ntry:\n    b.balance(1)\n    assert False\nexcept KeyError:\n    pass",
        "b = Bank()\nx = b.open_account('A', 50)\ny = b.open_account('B', 5)\nb.transfer(x, y, 50)\nassert b.history(x)[-1] == ('transfer_out', 50) and b.history(y)[-1] == ('transfer_in', 50) and b.balance(x) == 0",
    ])

add("cart_total", "Shopping cart pricing", """
    cart is a list of (sku, unit_price_cents, quantity); the same sku may appear several times
    (combine quantities). promos maps sku -> ("bogo",) meaning every second unit of that sku is free
    (5 units -> pay 3), or ("bulk", min_qty, pct) meaning if that sku's combined quantity >= min_qty,
    its subtotal gets pct percent off. Then apply an order-wide coupon_pct (0-100) to the whole
    subtotal. Round ONLY ONCE at the very end to the nearest cent, half-up (x.5 rounds up).
    Quantity 0 adds nothing; negative quantity or price -> ValueError; coupon outside 0-100 ->
    ValueError. Empty cart -> 0. Returns int cents.
    """, "def cart_total(cart: list[tuple[str, int, int]], promos: dict, coupon_pct: float = 0) -> int:",
    ["assert cart_total([('tea', 250, 3)], {'tea': ('bogo',)}) == 500"], """
    from decimal import Decimal, ROUND_HALF_UP
    def cart_total(cart, promos, coupon_pct=0):
        if not 0 <= coupon_pct <= 100:
            raise ValueError(coupon_pct)
        qty, price = {}, {}
        for sku, p, q in cart:
            if p < 0 or q < 0:
                raise ValueError("negative")
            qty[sku] = qty.get(sku, 0) + q
            price[sku] = p
        total = Decimal(0)
        for sku, q in qty.items():
            p = Decimal(price[sku])
            promo = promos.get(sku)
            if promo and promo[0] == "bogo":
                sub = p * (q - q // 2)
            else:
                sub = p * q
                if promo and promo[0] == "bulk" and q >= promo[1]:
                    sub = sub * (Decimal(100) - Decimal(str(promo[2]))) / 100
            total += sub
        total = total * (Decimal(100) - Decimal(str(coupon_pct))) / 100
        return int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    """, [
        "assert cart_total([], {}) == 0",
        "assert cart_total([('a', 100, 5)], {'a': ('bogo',)}) == 300",
        "assert cart_total([('a', 100, 1), ('a', 100, 1)], {'a': ('bogo',)}) == 100",
        "assert cart_total([('a', 100, 10)], {'a': ('bulk', 10, 15)}) == 850",
        "assert cart_total([('a', 100, 9)], {'a': ('bulk', 10, 15)}) == 900",
        "assert cart_total([('a', 333, 1)], {}, 50) == 167",
        "assert cart_total([('a', 101, 1)], {'a': ('bulk', 1, 50)}, 0) == 51",
        "assert cart_total([('a', 105, 1)], {'a': ('bulk', 1, 10)}, 10) == 85",
        "assert cart_total([('a', 100, 0)], {}) == 0",
        "try:\n    cart_total([('a', 100, -1)], {})\n    assert False\nexcept ValueError:\n    pass",
        "try:\n    cart_total([('a', 100, 1)], {}, 101)\n    assert False\nexcept ValueError:\n    pass",
    ])

add("eval_expr", "Arithmetic expression evaluator", """
    Evaluate an arithmetic expression string with numbers (integers or decimals like 2.5), + - * /,
    parentheses and unary minus/plus (e.g. -3, -(2+1), 2*-3). Normal precedence: * and / before
    + and -, both left-associative (8/4/2 = 1, 2-3-4 = -5). / is true division. Spaces are ignored.
    Return a float. Invalid syntax (empty string, dangling operator, unbalanced parentheses, unknown
    characters) raises ValueError. Division by zero raises ZeroDivisionError. Do not use eval().
    """, "def eval_expr(s: str) -> float:",
    ["assert eval_expr('2 + 3 * 4') == 14"], """
    def eval_expr(s):
        toks, i = [], 0
        while i < len(s):
            c = s[i]
            if c.isspace():
                i += 1
            elif c.isdigit() or c == ".":
                j = i
                while j < len(s) and (s[j].isdigit() or s[j] == "."):
                    j += 1
                try:
                    toks.append(float(s[i:j]))
                except ValueError:
                    raise ValueError(s[i:j])
                i = j
            elif c in "+-*/()":
                toks.append(c)
                i += 1
            else:
                raise ValueError(c)
        pos = 0
        def peek():
            return toks[pos] if pos < len(toks) else None
        def take():
            nonlocal pos
            if pos >= len(toks):
                raise ValueError("unexpected end")
            pos += 1
            return toks[pos - 1]
        def expr():
            v = term()
            while peek() in ("+", "-"):
                v = v + term() if take() == "+" else v - term()
            return v
        def term():
            v = unary()
            while peek() in ("*", "/"):
                if take() == "*":
                    v *= unary()
                else:
                    d = unary()
                    if d == 0:
                        raise ZeroDivisionError("division by zero")
                    v /= d
            return v
        def unary():
            if peek() in ("+", "-"):
                return -unary() if take() == "-" else unary()
            t = take()
            if t == "(":
                v = expr()
                if take() != ")":
                    raise ValueError("expected )")
                return v
            if isinstance(t, float):
                return t
            raise ValueError(t)
        v = expr()
        if pos != len(toks):
            raise ValueError("trailing tokens")
        return float(v)
    """, [
        "assert eval_expr('8/4/2') == 1",
        "assert eval_expr('2-3-4') == -5",
        "assert eval_expr('-(2+3)') == -5",
        "assert eval_expr('2*-3') == -6",
        "assert eval_expr('(1+2)*(3+4)') == 21",
        "assert eval_expr(' 7 / 2 ') == 3.5",
        "assert eval_expr('2.5*2') == 5",
        "assert eval_expr('--3') == 3",
        "for bad in ['', '2+', '(1', '1)', '2 3', '2^3', '()']:\n    try:\n        eval_expr(bad)\n        assert False, bad\n    except ValueError:\n        pass",
        "try:\n    eval_expr('1/(2-2)')\n    assert False\nexcept ZeroDivisionError:\n    pass",
    ])

add("wildcard_match", "Wildcard matching", """
    Return True if the whole string s matches pattern p, where '?' matches exactly one character
    and '*' matches any sequence of characters (including empty). All other characters match
    themselves literally. Must run in polynomial time: patterns with many '*' on long strings
    (e.g. 2000 characters) must finish quickly.
    """, "def wildcard_match(s: str, p: str) -> bool:",
    ["assert wildcard_match('abcde', 'a*d?') == True"], """
    def wildcard_match(s, p):
        i = j = 0
        star, mark = -1, 0
        while i < len(s):
            if j < len(p) and (p[j] == "?" or p[j] == s[i]):
                i += 1; j += 1
            elif j < len(p) and p[j] == "*":
                star, mark = j, i
                j += 1
            elif star != -1:
                j = star + 1
                mark += 1
                i = mark
            else:
                return False
        while j < len(p) and p[j] == "*":
            j += 1
        return j == len(p)
    """, [
        "assert wildcard_match('', '') == True",
        "assert wildcard_match('', '*') == True",
        "assert wildcard_match('', '?') == False",
        "assert wildcard_match('aa', 'a') == False",
        "assert wildcard_match('abc', '*c') == True",
        "assert wildcard_match('abc', 'a*b*c*') == True",
        "assert wildcard_match('adceb', '*a*b') == True",
        "assert wildcard_match('acdcb', 'a*c?b') == False",
        "assert wildcard_match('a.b', 'a.b') == True and wildcard_match('axb', 'a.b') == False",
        "assert wildcard_match('a' * 2000, '*a*a*a*a*a*a*a*a*b') == False",
    ])

add("compare_versions", "Compare version strings", """
    Compare two version strings made of non-negative integers separated by dots ("1.2.10").
    Return -1 if a < b, 1 if a > b, 0 if equal. Compare numerically part by part (1.10 > 1.9).
    Missing parts count as 0, so "1.0.0" equals "1". Leading zeros are allowed ("1.01" == "1.1").
    Raise ValueError for anything else: empty string, empty part ("1..2", "1."), signs, spaces,
    or non-digit characters.
    """, "def compare_versions(a: str, b: str) -> int:",
    ["assert compare_versions('1.2.10', '1.2.9') == 1"], """
    def compare_versions(a, b):
        def parse(v):
            parts = v.split(".")
            if not v or any(not p or not all(c in "0123456789" for c in p) for p in parts):
                raise ValueError(v)
            return [int(p) for p in parts]
        x, y = parse(a), parse(b)
        n = max(len(x), len(y))
        x += [0] * (n - len(x)); y += [0] * (n - len(y))
        return (x > y) - (x < y)
    """, [
        "assert compare_versions('1.0.0', '1') == 0",
        "assert compare_versions('1.01', '1.1') == 0",
        "assert compare_versions('1.9', '1.10') == -1",
        "assert compare_versions('2', '1.99.99') == 1",
        "assert compare_versions('0.0.1', '0') == 1",
        "for bad in ['', '1..2', '1.', '-1', '1.a', ' 1', '+1']:\n    try:\n        compare_versions(bad, '1')\n        assert False, bad\n    except ValueError:\n        pass",
    ])

add("min_meeting_rooms", "Minimum meeting rooms", """
    Each meeting is a [start, end) pair of integers with start < end (end is exclusive, so a meeting
    ending at 10 does not overlap one starting at 10). Return the minimum number of rooms needed to
    hold all meetings. The input may be unsorted and must not be modified. Empty input -> 0.
    """, "def min_meeting_rooms(meetings: list[list[int]]) -> int:",
    ["assert min_meeting_rooms([[0, 30], [5, 10], [15, 20]]) == 2"], """
    def min_meeting_rooms(meetings):
        ev = sorted([(s, 1) for s, e in meetings] + [(e, -1) for s, e in meetings])
        cur = best = 0
        for _, d in ev:
            cur += d
            best = max(best, cur)
        return best
    """, [
        "assert min_meeting_rooms([]) == 0",
        "assert min_meeting_rooms([[1, 10], [10, 20]]) == 1",
        "assert min_meeting_rooms([[1, 5], [2, 6], [3, 7]]) == 3",
        "assert min_meeting_rooms([[5, 8], [1, 3], [2, 6], [8, 9]]) == 2",
        "m = [[3, 4], [1, 2]]\nmin_meeting_rooms(m)\nassert m == [[3, 4], [1, 2]]",
        "assert min_meeting_rooms([[1, 2]] * 4) == 4",
    ])

add("top_k_words", "Top-k frequent words", """
    Return the k most frequent words, most frequent first. Ties are broken alphabetically
    (ascending). Words are compared case-sensitively as given. If k exceeds the number of distinct
    words return all of them. k must be >= 0, else ValueError.
    """, "def top_k_words(words: list[str], k: int) -> list[str]:",
    ["assert top_k_words(['b', 'a', 'b', 'c', 'a', 'b'], 2) == ['b', 'a']"], """
    from collections import Counter
    def top_k_words(words, k):
        if k < 0:
            raise ValueError(k)
        c = Counter(words)
        return sorted(c, key=lambda w: (-c[w], w))[:k]
    """, [
        "assert top_k_words(['x', 'y', 'z'], 2) == ['x', 'y']",
        "assert top_k_words(['b', 'a'], 5) == ['a', 'b']",
        "assert top_k_words([], 3) == []",
        "assert top_k_words(['a', 'b'], 0) == []",
        "assert top_k_words(['B', 'a', 'B', 'a', 'c'], 2) == ['B', 'a']",
        "try:\n    top_k_words(['a'], -1)\n    assert False\nexcept ValueError:\n    pass",
    ])

add("time_map", "Time-versioned key-value store", """
    TimeMap stores multiple values per key at different integer timestamps.
    set(key, value, timestamp) stores the value; setting the same key and timestamp again overwrites.
    get(key, timestamp) returns the value with the LARGEST timestamp <= the given timestamp, or None
    if there is none (or the key is unknown). Timestamps for a key may be set in ANY order.
    """, "class TimeMap:\n    def set(self, key: str, value, timestamp: int) -> None: ...\n"
         "    def get(self, key: str, timestamp: int): ...",
    ["t = TimeMap()\nt.set('k', 'v1', 1)\nt.set('k', 'v2', 5)\nassert t.get('k', 3) == 'v1'"], """
    import bisect
    class TimeMap:
        def __init__(self):
            self.d = {}
        def set(self, key, value, timestamp):
            ts, vs = self.d.setdefault(key, ([], []))
            i = bisect.bisect_left(ts, timestamp)
            if i < len(ts) and ts[i] == timestamp:
                vs[i] = value
            else:
                ts.insert(i, timestamp); vs.insert(i, value)
        def get(self, key, timestamp):
            if key not in self.d:
                return None
            ts, vs = self.d[key]
            i = bisect.bisect_right(ts, timestamp)
            return vs[i - 1] if i else None
    """, [
        "t = TimeMap()\nassert t.get('x', 10) is None",
        "t = TimeMap()\nt.set('k', 'a', 5)\nassert t.get('k', 4) is None and t.get('k', 5) == 'a'",
        "t = TimeMap()\nt.set('k', 'late', 10)\nt.set('k', 'early', 2)\nassert t.get('k', 5) == 'early' and t.get('k', 11) == 'late'",
        "t = TimeMap()\nt.set('k', 'a', 3)\nt.set('k', 'b', 3)\nassert t.get('k', 3) == 'b'",
        "t = TimeMap()\nt.set('a', 1, 1)\nt.set('b', 2, 1)\nassert t.get('a', 1) == 1 and t.get('b', 1) == 2",
        "t = TimeMap()\nfor i in range(0, 1000, 2):\n    t.set('k', i, i)\nassert t.get('k', 999) == 998 and t.get('k', 0) == 0",
    ])

add("decode_string", "Decode repeat-encoded string", """
    Decode strings like "3[a2[c]]" -> "accaccacc". A number k followed by [inner] means inner
    repeated k times; k can have several digits ("10[a]"). Encodings can be nested and mixed with
    plain letters ("2[ab]c" -> "ababc"). Plain text without brackets is returned unchanged.
    Input is always well-formed.
    """, "def decode_string(s: str) -> str:",
    ["assert decode_string('3[a2[c]]') == 'accaccacc'"], """
    def decode_string(s):
        stack, cur, num = [], "", 0
        for ch in s:
            if ch.isdigit():
                num = num * 10 + int(ch)
            elif ch == "[":
                stack.append((cur, num)); cur, num = "", 0
            elif ch == "]":
                prev, k = stack.pop()
                cur = prev + cur * k
            else:
                cur += ch
        return cur
    """, [
        "assert decode_string('') == ''",
        "assert decode_string('abc') == 'abc'",
        "assert decode_string('10[a]') == 'a' * 10",
        "assert decode_string('2[ab]c') == 'ababc'",
        "assert decode_string('x2[y3[z]]w') == 'xyzzzyzzzw'",
        "assert decode_string('2[a]2[b]') == 'aabb'",
    ])

add("shortest_path", "Weighted shortest path", """
    graph maps each node to a dict of {neighbour: weight} (directed edges, non-negative weights;
    some nodes may appear only as neighbours). Return (total_cost, path) for the cheapest path from
    start to end, where path is the list of nodes including both ends. If end is unreachable return
    None. If start == end return (0, [start]). A cheaper path with more edges must win over a
    direct but expensive edge.
    """, "def shortest_path(graph: dict, start, end):",
    ["assert shortest_path({'a': {'b': 1}, 'b': {'c': 2}}, 'a', 'c') == (3, ['a', 'b', 'c'])"], """
    import heapq
    def shortest_path(graph, start, end):
        dist, prev = {start: 0}, {}
        pq, done = [(0, 0, start)], set()
        tie = 0
        while pq:
            d, _, u = heapq.heappop(pq)
            if u in done:
                continue
            done.add(u)
            if u == end:
                path = [u]
                while path[-1] != start:
                    path.append(prev[path[-1]])
                return (d, path[::-1])
            for v, w in graph.get(u, {}).items():
                nd = d + w
                if v not in dist or nd < dist[v]:
                    dist[v], prev[v] = nd, u
                    tie += 1
                    heapq.heappush(pq, (nd, tie, v))
        return None
    """, [
        "assert shortest_path({'a': {'c': 10, 'b': 1}, 'b': {'c': 1}}, 'a', 'c') == (2, ['a', 'b', 'c'])",
        "assert shortest_path({'a': {'b': 1}}, 'a', 'z') is None",
        "assert shortest_path({}, 'a', 'a') == (0, ['a'])",
        "assert shortest_path({'a': {'b': 0}, 'b': {'c': 0}}, 'a', 'c') == (0, ['a', 'b', 'c'])",
        "assert shortest_path({'a': {'b': 5}, 'b': {'a': 1}}, 'b', 'a') == (1, ['b', 'a'])",
        "g = {i: {i + 1: 1} for i in range(500)}\nassert shortest_path(g, 0, 500)[0] == 500",
    ])

add("wrap_text", "Greedy word wrap", """
    Wrap text into lines of at most `width` characters. Words are separated by any whitespace
    (runs of spaces, tabs or newlines count as one separator). Fill each line greedily with as many
    words as fit, joined by single spaces. A word longer than width goes alone on its own line,
    unsplit. Return the list of lines; text with no words returns []. width < 1 -> ValueError.
    """, "def wrap_text(text: str, width: int) -> list[str]:",
    ["assert wrap_text('the quick brown fox', 10) == ['the quick', 'brown fox']"], """
    def wrap_text(text, width):
        if width < 1:
            raise ValueError(width)
        lines, cur = [], ""
        for w in text.split():
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= width:
                cur += " " + w
            else:
                lines.append(cur); cur = w
        if cur:
            lines.append(cur)
        return lines
    """, [
        "assert wrap_text('', 5) == []",
        "assert wrap_text('   \\n\\t ', 5) == []",
        "assert wrap_text('a  b\\tc\\nd', 3) == ['a b', 'c d']",
        "assert wrap_text('hello', 5) == ['hello']",
        "assert wrap_text('extraordinary is long', 5) == ['extraordinary', 'is', 'long']",
        "assert wrap_text('ab cd', 5) == ['ab cd']",
        "try:\n    wrap_text('a', 0)\n    assert False\nexcept ValueError:\n    pass",
    ])

add("min_stack", "Stack with O(1) minimum", """
    MinStack supports push(x), pop() -> removes and returns the top, top() -> returns the top
    without removing, get_min() -> smallest value currently in the stack, and len(stack). All in
    O(1). pop/top/get_min on an empty stack raise IndexError. Duplicate values must be handled
    correctly (popping one copy of the minimum leaves the other).
    """, "class MinStack:\n    def push(self, x) -> None: ...\n    def pop(self): ...\n"
         "    def top(self): ...\n    def get_min(self): ...\n    def __len__(self) -> int: ...",
    ["s = MinStack()\ns.push(3)\ns.push(1)\nassert s.get_min() == 1\ns.pop()\nassert s.get_min() == 3"], """
    class MinStack:
        def __init__(self):
            self.s, self.m = [], []
        def push(self, x):
            self.s.append(x)
            self.m.append(x if not self.m or x < self.m[-1] else self.m[-1])
        def pop(self):
            if not self.s:
                raise IndexError("empty")
            self.m.pop()
            return self.s.pop()
        def top(self):
            if not self.s:
                raise IndexError("empty")
            return self.s[-1]
        def get_min(self):
            if not self.m:
                raise IndexError("empty")
            return self.m[-1]
        def __len__(self):
            return len(self.s)
    """, [
        "s = MinStack()\nfor x in (2, 1, 1):\n    s.push(x)\ns.pop()\nassert s.get_min() == 1",
        "s = MinStack()\nfor name in ('pop', 'top', 'get_min'):\n    try:\n        getattr(s, name)()\n        assert False\n    except IndexError:\n        pass",
        "s = MinStack()\ns.push(5)\nassert s.pop() == 5 and len(s) == 0",
        "s = MinStack()\nfor x in (5, 3, 7, 3):\n    s.push(x)\nassert s.top() == 3 and s.get_min() == 3\ns.pop(); s.pop()\nassert s.get_min() == 3\ns.pop()\nassert s.get_min() == 5",
        "s = MinStack()\ns.push(-1)\ns.push(-5)\nassert s.get_min() == -5 and len(s) == 2",
    ])

add("human_duration", "Human-readable duration", """
    Format a non-negative number of seconds as a human-readable string using years (365 days),
    days, hours, minutes and seconds. Only non-zero units are shown, largest first, with correct
    singular/plural ("1 minute", "2 minutes"). Join units with ", " except the last two, which are
    joined with " and ". 0 seconds returns "now". Negative input raises ValueError.
    Example: 3662 -> "1 hour, 1 minute and 2 seconds".
    """, "def human_duration(seconds: int) -> str:",
    ["assert human_duration(3662) == '1 hour, 1 minute and 2 seconds'"], """
    def human_duration(seconds):
        if seconds < 0:
            raise ValueError(seconds)
        if seconds == 0:
            return "now"
        parts = []
        for name, size in (("year", 31536000), ("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1)):
            q, seconds = divmod(seconds, size)
            if q:
                parts.append(f"{q} {name}" + ("s" if q > 1 else ""))
        return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    """, [
        "assert human_duration(0) == 'now'",
        "assert human_duration(1) == '1 second'",
        "assert human_duration(62) == '1 minute and 2 seconds'",
        "assert human_duration(120) == '2 minutes'",
        "assert human_duration(3600) == '1 hour'",
        "assert human_duration(31536000 + 86400 * 2 + 1) == '1 year, 2 days and 1 second'",
        "try:\n    human_duration(-1)\n    assert False\nexcept ValueError:\n    pass",
    ])


if __name__ == "__main__":
    bad = self_check()
    out = Path(__file__).with_name("problems_hard.json")
    out.write_text(json.dumps(P, indent=2), encoding="utf-8")
    print(f"{len(P)} hard problems written to {out}; reference self-check failures: {bad}")
