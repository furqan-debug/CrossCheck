"""Builds benchmark/problems.json: 30 MBPP-style problems with tricky edge cases.

Each problem has a plain-English spec, a signature, 1-2 visible examples, a
reference solution (used only to sanity-check the hidden tests, never shown to
the agents) and HIDDEN tests used only for final scoring. Neither the generator
nor the verifier ever sees the hidden tests.

    python benchmark/build_problems.py      # rebuild + self-check
"""
import json
import textwrap
from pathlib import Path

P = []


def add(id, title, desc, sig, examples, reference, hidden):
    P.append({"id": id, "title": title, "description": textwrap.dedent(desc).strip(),
              "signature": sig, "examples": examples,
              "reference": textwrap.dedent(reference).strip(), "hidden_tests": hidden})


add("is_prime", "Primality test", """
    Return True if n is a prime number, otherwise False.
    Numbers less than 2 (including 0, 1 and negatives) are not prime.
    """, "def is_prime(n: int) -> bool:",
    ["assert is_prime(7) == True", "assert is_prime(8) == False"], """
    def is_prime(n):
        if n < 2:
            return False
        i = 2
        while i * i <= n:
            if n % i == 0:
                return False
            i += 1
        return True
    """, ["assert is_prime(2) == True", "assert is_prime(1) == False", "assert is_prime(0) == False",
          "assert is_prime(-7) == False", "assert is_prime(9) == False", "assert is_prime(25) == False",
          "assert is_prime(7919) == True", "assert is_prime(7917) == False"])

add("second_largest", "Second largest distinct value", """
    Return the second largest DISTINCT value in the list.
    Duplicates count once: in [5, 5, 3] the answer is 3.
    If there are fewer than two distinct values, return None.
    """, "def second_largest(nums: list[int]) -> int | None:",
    ["assert second_largest([1, 4, 2]) == 2"], """
    def second_largest(nums):
        s = sorted(set(nums), reverse=True)
        return s[1] if len(s) >= 2 else None
    """, ["assert second_largest([5, 5, 3]) == 3", "assert second_largest([7, 7, 7]) is None",
          "assert second_largest([]) is None", "assert second_largest([4]) is None",
          "assert second_largest([-1, -5, -3]) == -3", "assert second_largest([10, 9, 10, 9]) == 9"])

add("rle_encode", "Run-length encoding", """
    Compress a string by replacing each run of the same character with the character
    followed by the run length. Every run gets a count, including runs of length 1
    ("aaabcc" -> "a3b1c2"). Runs of 10+ use the full number (12 x's -> "x12").
    Case-sensitive. Spaces and punctuation are ordinary characters.
    An empty string returns an empty string.
    """, "def rle_encode(s: str) -> str:",
    ['assert rle_encode("aaabcc") == "a3b1c2"'], """
    def rle_encode(s):
        out, i = [], 0
        while i < len(s):
            j = i
            while j < len(s) and s[j] == s[i]:
                j += 1
            out.append(f"{s[i]}{j - i}")
            i = j
        return "".join(out)
    """, ['assert rle_encode("") == ""', 'assert rle_encode("a") == "a1"',
          'assert rle_encode("x" * 12) == "x12"', 'assert rle_encode("aA") == "a1A1"',
          'assert rle_encode("aab  b") == "a2b1 2b1"', 'assert rle_encode("abab") == "a1b1a1b1"',
          'assert rle_encode("zzzzzzzzzzy") == "z10y1"'])

add("merge_intervals", "Merge overlapping intervals", """
    Given closed integer intervals [start, end] (start <= end), merge all overlapping
    intervals and return them sorted by start as a list of lists. The input may be
    unsorted. Intervals that only touch ([1, 3] and [3, 5]) overlap and must merge.
    An empty input returns []. Do not modify the input.
    """, "def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:",
    ["assert merge_intervals([[1, 3], [2, 6], [8, 10]]) == [[1, 6], [8, 10]]"], """
    def merge_intervals(intervals):
        res = []
        for s, e in sorted(intervals):
            if res and s <= res[-1][1]:
                res[-1][1] = max(res[-1][1], e)
            else:
                res.append([s, e])
        return res
    """, ["assert merge_intervals([]) == []", "assert merge_intervals([[1, 3], [3, 5]]) == [[1, 5]]",
          "assert merge_intervals([[8, 10], [1, 3], [2, 6]]) == [[1, 6], [8, 10]]",
          "assert merge_intervals([[1, 10], [2, 3], [4, 5]]) == [[1, 10]]",
          "assert merge_intervals([[5, 5]]) == [[5, 5]]",
          "x = [[3, 4], [1, 2]]\nmerge_intervals(x)\nassert x == [[3, 4], [1, 2]]",
          "assert merge_intervals([[1, 2], [4, 5]]) == [[1, 2], [4, 5]]"])

add("to_roman", "Integer to Roman numeral", """
    Convert an integer from 1 to 3999 inclusive to a Roman numeral using standard
    subtractive notation (IV, IX, XL, XC, CD, CM). For any other integer raise ValueError.
    """, "def to_roman(n: int) -> str:",
    ['assert to_roman(1994) == "MCMXCIV"'], """
    def to_roman(n):
        if not 1 <= n <= 3999:
            raise ValueError(n)
        vals = [(1000,"M"),(900,"CM"),(500,"D"),(400,"CD"),(100,"C"),(90,"XC"),
                (50,"L"),(40,"XL"),(10,"X"),(9,"IX"),(5,"V"),(4,"IV"),(1,"I")]
        out = ""
        for v, s in vals:
            while n >= v:
                out += s
                n -= v
        return out
    """, ['assert to_roman(1) == "I"', 'assert to_roman(4) == "IV"', 'assert to_roman(3999) == "MMMCMXCIX"',
          'assert to_roman(444) == "CDXLIV"', 'assert to_roman(90) == "XC"',
          "try:\n    to_roman(0)\n    assert False\nexcept ValueError:\n    pass",
          "try:\n    to_roman(4000)\n    assert False\nexcept ValueError:\n    pass"])

add("from_roman", "Roman numeral to integer", """
    Convert a valid uppercase Roman numeral (1 to 3999, standard subtractive notation)
    to an integer.
    """, "def from_roman(s: str) -> int:",
    ['assert from_roman("XIV") == 14'], """
    def from_roman(s):
        v = {"I":1,"V":5,"X":10,"L":50,"C":100,"D":500,"M":1000}
        total = 0
        for i, ch in enumerate(s):
            if i + 1 < len(s) and v[ch] < v[s[i+1]]:
                total -= v[ch]
            else:
                total += v[ch]
        return total
    """, ['assert from_roman("I") == 1', 'assert from_roman("MCMXCIV") == 1994',
          'assert from_roman("MMMCMXCIX") == 3999', 'assert from_roman("XL") == 40',
          'assert from_roman("CDXLIV") == 444', 'assert from_roman("LVIII") == 58'])

add("is_balanced", "Balanced brackets", """
    Return True if every bracket in s is properly matched and nested, considering
    (), [] and {}. All other characters are ignored. An empty string is balanced.
    """, "def is_balanced(s: str) -> bool:",
    ['assert is_balanced("(a[b]{c})") == True'], """
    def is_balanced(s):
        pairs = {")": "(", "]": "[", "}": "{"}
        st = []
        for ch in s:
            if ch in "([{":
                st.append(ch)
            elif ch in pairs:
                if not st or st.pop() != pairs[ch]:
                    return False
        return not st
    """, ['assert is_balanced("") == True', 'assert is_balanced("([)]") == False',
          'assert is_balanced("((") == False', 'assert is_balanced("))((") == False',
          'assert is_balanced("}") == False', 'assert is_balanced("x{y[z]()}") == True',
          'assert is_balanced("abc") == True'])

add("rotate_list", "Rotate a list", """
    Return a NEW list rotated to the right by k positions. k may be larger than the
    list length (wrap around) or negative (rotate left). An empty list returns [].
    The input list must not be modified.
    """, "def rotate_list(lst: list, k: int) -> list:",
    ["assert rotate_list([1, 2, 3, 4, 5], 2) == [4, 5, 1, 2, 3]"], """
    def rotate_list(lst, k):
        if not lst:
            return []
        k %= len(lst)
        return lst[-k:] + lst[:-k] if k else lst[:]
    """, ["assert rotate_list([], 3) == []", "assert rotate_list([1, 2, 3], 0) == [1, 2, 3]",
          "assert rotate_list([1, 2, 3], 4) == [3, 1, 2]", "assert rotate_list([1, 2, 3], -1) == [2, 3, 1]",
          "assert rotate_list([1, 2, 3], 3) == [1, 2, 3]",
          "x = [1, 2, 3]\nrotate_list(x, 1)\nassert x == [1, 2, 3]",
          "x = [1, 2]\nassert rotate_list(x, 0) is not x"])

add("median", "Median", """
    Return the median of a list of numbers. For an even count return the mean of the
    two middle values (as a float). The input may be unsorted and must not be modified.
    For an empty list raise ValueError.
    """, "def median(nums: list[float]) -> float:",
    ["assert median([3, 1, 2]) == 2"], """
    def median(nums):
        if not nums:
            raise ValueError("empty")
        s = sorted(nums)
        m = len(s) // 2
        return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2
    """, ["assert median([4, 1, 3, 2]) == 2.5", "assert median([5]) == 5", "assert median([1, 2]) == 1.5",
          "assert median([-5, -1, -3]) == -3",
          "x = [3, 1, 2]\nmedian(x)\nassert x == [3, 1, 2]",
          "try:\n    median([])\n    assert False\nexcept ValueError:\n    pass"])

add("flatten", "Flatten nested lists", """
    Flatten an arbitrarily nested list into a flat list, preserving order.
    Only lists are flattened: tuples, strings and other values are kept as single items.
    """, "def flatten(nested: list) -> list:",
    ["assert flatten([1, [2, [3, 4]], 5]) == [1, 2, 3, 4, 5]"], """
    def flatten(nested):
        out = []
        for x in nested:
            if isinstance(x, list):
                out.extend(flatten(x))
            else:
                out.append(x)
        return out
    """, ["assert flatten([]) == []", "assert flatten([[], [[]]]) == []",
          'assert flatten(["ab", ["cd"]]) == ["ab", "cd"]', "assert flatten([(1, 2), [3]]) == [(1, 2), 3]",
          "assert flatten([[[[[1]]]], 2]) == [1, 2]", "assert flatten([None, [0]]) == [None, 0]"])

add("word_count", "Word frequency", """
    Count words in text. A word is a maximal run of letters, digits or apostrophes;
    everything else separates words. Counting is case-insensitive and keys are lowercase.
    Return a dict word -> count. Empty or word-less text returns {}.
    """, "def word_count(text: str) -> dict[str, int]:",
    ['assert word_count("the cat the") == {"the": 2, "cat": 1}'], """
    import re
    def word_count(text):
        d = {}
        for w in re.findall(r"[A-Za-z0-9']+", text):
            w = w.lower()
            d[w] = d.get(w, 0) + 1
        return d
    """, ['assert word_count("") == {}', 'assert word_count("Hi, hi! HI.") == {"hi": 3}',
          'assert word_count("don\'t stop") == {"don\'t": 1, "stop": 1}',
          'assert word_count("a--b") == {"a": 1, "b": 1}', 'assert word_count("  ,,, ") == {}',
          'assert word_count("route 66 route") == {"route": 2, "66": 1}'])

add("chunk", "Split a list into chunks", """
    Split lst into consecutive chunks of length size; the last chunk may be shorter.
    An empty list returns []. If size is less than 1, raise ValueError.
    """, "def chunk(lst: list, size: int) -> list[list]:",
    ["assert chunk([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]"], """
    def chunk(lst, size):
        if size < 1:
            raise ValueError(size)
        return [lst[i:i + size] for i in range(0, len(lst), size)]
    """, ["assert chunk([], 3) == []", "assert chunk([1, 2], 5) == [[1, 2]]",
          "assert chunk([1, 2, 3], 1) == [[1], [2], [3]]", "assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]",
          "try:\n    chunk([1], 0)\n    assert False\nexcept ValueError:\n    pass",
          "try:\n    chunk([1], -2)\n    assert False\nexcept ValueError:\n    pass"])

add("is_leap_year", "Leap year", """
    Return True if year is a leap year in the Gregorian calendar: divisible by 4,
    except years divisible by 100, unless also divisible by 400.
    """, "def is_leap_year(year: int) -> bool:",
    ["assert is_leap_year(2024) == True"], """
    def is_leap_year(year):
        return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    """, ["assert is_leap_year(1900) == False", "assert is_leap_year(2000) == True",
          "assert is_leap_year(2023) == False", "assert is_leap_year(2100) == False",
          "assert is_leap_year(2400) == True", "assert is_leap_year(4) == True"])

add("compress_ranges", "Compress number ranges", """
    Given a sorted list of distinct integers, return a string where consecutive runs of
    3 or more numbers become "start-end" and other numbers are listed alone, joined by
    commas with no spaces. Runs of exactly 2 numbers are written as two separate numbers.
    Example: [1, 2, 3, 5, 7, 8] -> "1-3,5,7,8". An empty list returns "".
    Negative numbers are allowed (e.g. [-3, -2, -1] -> "-3--1").
    """, "def compress_ranges(nums: list[int]) -> str:",
    ['assert compress_ranges([1, 2, 3, 5, 7, 8]) == "1-3,5,7,8"'], """
    def compress_ranges(nums):
        out, i = [], 0
        while i < len(nums):
            j = i
            while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
                j += 1
            if j - i >= 2:
                out.append(f"{nums[i]}-{nums[j]}")
            else:
                out.extend(str(n) for n in nums[i:j + 1])
            i = j + 1
        return ",".join(out)
    """, ['assert compress_ranges([]) == ""', 'assert compress_ranges([4]) == "4"',
          'assert compress_ranges([1, 2]) == "1,2"', 'assert compress_ranges([-3, -2, -1]) == "-3--1"',
          'assert compress_ranges([1, 2, 3, 4, 10, 11, 12]) == "1-4,10-12"',
          'assert compress_ranges([0, 2, 4]) == "0,2,4"'])

add("caesar", "Caesar cipher", """
    Shift each ASCII letter by `shift` positions in the alphabet, wrapping around and
    preserving case. Non-letters are unchanged. shift may be negative or larger than 26.
    """, "def caesar(s: str, shift: int) -> str:",
    ['assert caesar("abc", 1) == "bcd"'], """
    def caesar(s, shift):
        out = []
        for ch in s:
            if "a" <= ch <= "z":
                out.append(chr((ord(ch) - 97 + shift) % 26 + 97))
            elif "A" <= ch <= "Z":
                out.append(chr((ord(ch) - 65 + shift) % 26 + 65))
            else:
                out.append(ch)
        return "".join(out)
    """, ['assert caesar("xyz", 3) == "abc"', 'assert caesar("Hello, World!", 1) == "Ifmmp, Xpsme!"',
          'assert caesar("abc", -1) == "zab"', 'assert caesar("abc", 27) == "bcd"',
          'assert caesar("ABC", -27) == "ZAB"', 'assert caesar("", 5) == ""'])

add("valid_ipv4", "Validate IPv4 address", """
    Return True if s is a valid dotted-decimal IPv4 address: exactly four parts separated
    by dots, each made only of decimal digits, value 0-255, and no leading zeros
    (a part may be "0" but not "01"). No spaces, signs or empty parts allowed.
    """, "def valid_ipv4(s: str) -> bool:",
    ['assert valid_ipv4("192.168.1.1") == True'], """
    def valid_ipv4(s):
        parts = s.split(".")
        if len(parts) != 4:
            return False
        for p in parts:
            if not p or not all(c in "0123456789" for c in p):
                return False
            if len(p) > 1 and p[0] == "0":
                return False
            if int(p) > 255:
                return False
        return True
    """, ['assert valid_ipv4("0.0.0.0") == True', 'assert valid_ipv4("255.255.255.255") == True',
          'assert valid_ipv4("256.1.1.1") == False', 'assert valid_ipv4("1.2.3") == False',
          'assert valid_ipv4("01.2.3.4") == False', 'assert valid_ipv4("1.2..4") == False',
          'assert valid_ipv4("1.2.3.4.5") == False', 'assert valid_ipv4(" 1.2.3.4") == False',
          'assert valid_ipv4("1.2.3.-4") == False', 'assert valid_ipv4("1.2.3.a") == False'])

add("spiral_order", "Matrix spiral order", """
    Return the elements of a rectangular matrix (list of rows) in clockwise spiral order,
    starting at the top-left. An empty matrix ([] or [[]]) returns [].
    """, "def spiral_order(matrix: list[list[int]]) -> list[int]:",
    ["assert spiral_order([[1, 2, 3], [4, 5, 6], [7, 8, 9]]) == [1, 2, 3, 6, 9, 8, 7, 4, 5]"], """
    def spiral_order(matrix):
        out = []
        m = [row[:] for row in matrix]
        while m and m[0]:
            out += m.pop(0)
            if m and m[0]:
                for row in m:
                    out.append(row.pop())
            if m:
                out += m.pop()[::-1]
            if m and m[0]:
                for row in m[::-1]:
                    out.append(row.pop(0))
        return out
    """, ["assert spiral_order([]) == []", "assert spiral_order([[]]) == []",
          "assert spiral_order([[1, 2, 3]]) == [1, 2, 3]", "assert spiral_order([[1], [2], [3]]) == [1, 2, 3]",
          "assert spiral_order([[1, 2], [3, 4], [5, 6]]) == [1, 2, 4, 6, 5, 3]",
          "assert spiral_order([[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12]]) == [1, 2, 3, 4, 8, 12, 11, 10, 9, 5, 6, 7]"])

add("digital_root", "Digital root", """
    Repeatedly sum the decimal digits of a non-negative integer n until a single digit
    remains, and return it. digital_root(0) is 0.
    """, "def digital_root(n: int) -> int:",
    ["assert digital_root(942) == 6"], """
    def digital_root(n):
        while n >= 10:
            n = sum(int(d) for d in str(n))
        return n
    """, ["assert digital_root(0) == 0", "assert digital_root(9) == 9", "assert digital_root(10) == 1",
          "assert digital_root(99999999999) == 9", "assert digital_root(18) == 9"])

add("parse_duration", "Parse a duration string", """
    Parse strings like "1h30m15s" into a total number of seconds. Units are h, m and s;
    each is optional but they must appear in that order, at most once each, each with a
    positive or zero integer before it. Examples: "2h" -> 7200, "45m" -> 2700,
    "1h5s" -> 3605. Raise ValueError for an empty string or any invalid format
    (unknown unit, wrong order, repeated unit, missing number, spaces).
    """, "def parse_duration(s: str) -> int:",
    ['assert parse_duration("1h30m15s") == 5415'], """
    import re
    def parse_duration(s):
        m = re.fullmatch(r"(?:(\\d+)h)?(?:(\\d+)m)?(?:(\\d+)s)?", s)
        if not s or not m:
            raise ValueError(s)
        h, mi, se = (int(x) if x else 0 for x in m.groups())
        return h * 3600 + mi * 60 + se
    """, ['assert parse_duration("2h") == 7200', 'assert parse_duration("45m") == 2700',
          'assert parse_duration("1h5s") == 3605', 'assert parse_duration("0s") == 0',
          "try:\n    parse_duration('')\n    assert False\nexcept ValueError:\n    pass",
          "try:\n    parse_duration('5m1h')\n    assert False\nexcept ValueError:\n    pass",
          "try:\n    parse_duration('1x')\n    assert False\nexcept ValueError:\n    pass",
          "try:\n    parse_duration('h')\n    assert False\nexcept ValueError:\n    pass"])

add("longest_common_prefix", "Longest common prefix", """
    Return the longest string that is a prefix of every string in the list.
    An empty list returns "". Comparison is case-sensitive.
    """, "def longest_common_prefix(strs: list[str]) -> str:",
    ['assert longest_common_prefix(["flower", "flow", "flight"]) == "fl"'], """
    def longest_common_prefix(strs):
        if not strs:
            return ""
        p = strs[0]
        for s in strs[1:]:
            while not s.startswith(p):
                p = p[:-1]
        return p
    """, ['assert longest_common_prefix([]) == ""', 'assert longest_common_prefix(["alone"]) == "alone"',
          'assert longest_common_prefix(["a", ""]) == ""', 'assert longest_common_prefix(["Ab", "ab"]) == ""',
          'assert longest_common_prefix(["same", "same"]) == "same"',
          'assert longest_common_prefix(["prefix", "pre", "prepare"]) == "pre"'])

add("count_islands", "Count islands", """
    grid is a list of rows of 0s and 1s. An island is a group of 1s connected
    horizontally or vertically (not diagonally). Return the number of islands.
    An empty grid returns 0. Do not modify the input.
    """, "def count_islands(grid: list[list[int]]) -> int:",
    ["assert count_islands([[1, 1, 0], [0, 0, 0], [0, 1, 1]]) == 2"], """
    def count_islands(grid):
        seen = set()
        n = 0
        for r in range(len(grid)):
            for c in range(len(grid[r])):
                if grid[r][c] == 1 and (r, c) not in seen:
                    n += 1
                    stack = [(r, c)]
                    seen.add((r, c))
                    while stack:
                        y, x = stack.pop()
                        for dy, dx in ((1,0),(-1,0),(0,1),(0,-1)):
                            ny, nx = y + dy, x + dx
                            if 0 <= ny < len(grid) and 0 <= nx < len(grid[ny]) and grid[ny][nx] == 1 and (ny, nx) not in seen:
                                seen.add((ny, nx))
                                stack.append((ny, nx))
        return n
    """, ["assert count_islands([]) == 0", "assert count_islands([[0, 0]]) == 0",
          "assert count_islands([[1, 0], [0, 1]]) == 2", "assert count_islands([[1]]) == 1",
          "assert count_islands([[1, 1, 1], [0, 1, 0], [1, 1, 1]]) == 1",
          "g = [[1, 0], [0, 1]]\ncount_islands(g)\nassert g == [[1, 0], [0, 1]]",
          "assert count_islands([[1] * 60 for _ in range(60)]) == 1"])

add("moving_average", "Moving average", """
    Return the list of averages of every contiguous window of size k, in order, as floats.
    If k is larger than the list length, return []. If k is less than 1, raise ValueError.
    """, "def moving_average(nums: list[float], k: int) -> list[float]:",
    ["assert moving_average([1, 2, 3, 4], 2) == [1.5, 2.5, 3.5]"], """
    def moving_average(nums, k):
        if k < 1:
            raise ValueError(k)
        return [sum(nums[i:i + k]) / k for i in range(len(nums) - k + 1)]
    """, ["assert moving_average([1, 2, 3], 5) == []", "assert moving_average([], 1) == []",
          "assert moving_average([4, 8], 2) == [6.0]", "assert moving_average([1, 2, 3], 1) == [1.0, 2.0, 3.0]",
          "try:\n    moving_average([1], 0)\n    assert False\nexcept ValueError:\n    pass"])

add("format_thousands", "Thousands separators", """
    Format an integer with commas as thousands separators, e.g. 1234567 -> "1,234,567".
    Negative numbers keep their sign: -1000 -> "-1,000". 0 -> "0".
    """, "def format_thousands(n: int) -> str:",
    ['assert format_thousands(1234567) == "1,234,567"'], """
    def format_thousands(n):
        return f"{n:,}"
    """, ['assert format_thousands(0) == "0"', 'assert format_thousands(999) == "999"',
          'assert format_thousands(1000) == "1,000"', 'assert format_thousands(-1000) == "-1,000"',
          'assert format_thousands(-999) == "-999"', 'assert format_thousands(100000) == "100,000"'])

add("normalize_path", "Normalize a Unix path", """
    Simplify an absolute Unix-style path. "." means current directory, ".." goes up one
    level (going up from the root stays at the root), and multiple slashes act as one.
    The result starts with "/", has no trailing slash (except the root "/" itself),
    and contains no "." or ".." parts.
    """, "def normalize_path(path: str) -> str:",
    ['assert normalize_path("/a/./b/../c/") == "/a/c"'], """
    def normalize_path(path):
        st = []
        for p in path.split("/"):
            if p in ("", "."):
                continue
            if p == "..":
                if st:
                    st.pop()
            else:
                st.append(p)
        return "/" + "/".join(st)
    """, ['assert normalize_path("/") == "/"', 'assert normalize_path("/../") == "/"',
          'assert normalize_path("//a///b") == "/a/b"', 'assert normalize_path("/a/b/../../..") == "/"',
          'assert normalize_path("/...") == "/..."', 'assert normalize_path("/a/./.") == "/a"'])

add("luhn_valid", "Luhn checksum", """
    Return True if s is a valid number under the Luhn algorithm. Spaces are allowed and
    ignored. Any other non-digit character makes it invalid. After removing spaces,
    strings of length 1 or less are invalid.
    """, "def luhn_valid(s: str) -> bool:",
    ['assert luhn_valid("4539 3195 0343 6467") == True'], """
    def luhn_valid(s):
        s = s.replace(" ", "")
        if len(s) <= 1 or not all(c in "0123456789" for c in s):
            return False
        total = 0
        for i, ch in enumerate(reversed(s)):
            d = int(ch)
            if i % 2 == 1:
                d *= 2
                if d > 9:
                    d -= 9
            total += d
        return total % 10 == 0
    """, ['assert luhn_valid("8273 1232 7352 0569") == False', 'assert luhn_valid("0") == False',
          'assert luhn_valid(" 0 ") == False', 'assert luhn_valid("0 0") == True',
          'assert luhn_valid("059a") == False', 'assert luhn_valid("091") == True',
          'assert luhn_valid("059") == True', 'assert luhn_valid("055-444-285") == False'])

add("pascal_row", "Row of Pascal's triangle", """
    Return row n (0-indexed) of Pascal's triangle as a list of ints: row 0 is [1],
    row 1 is [1, 1]. Raise ValueError if n is negative.
    """, "def pascal_row(n: int) -> list[int]:",
    ["assert pascal_row(3) == [1, 3, 3, 1]"], """
    def pascal_row(n):
        if n < 0:
            raise ValueError(n)
        row = [1]
        for _ in range(n):
            row = [a + b for a, b in zip([0] + row, row + [0])]
        return row
    """, ["assert pascal_row(0) == [1]", "assert pascal_row(1) == [1, 1]",
          "assert pascal_row(5) == [1, 5, 10, 10, 5, 1]", "assert pascal_row(30)[15] == 155117520",
          "try:\n    pascal_row(-1)\n    assert False\nexcept ValueError:\n    pass"])

add("snake_to_camel", "snake_case to camelCase", """
    Convert a snake_case identifier to camelCase: the first word stays lowercase and each
    following word is capitalized. Repeated underscores act as one separator, and leading
    or trailing underscores are ignored. Input letters are lowercase. An empty string (or
    only underscores) returns "".
    """, "def snake_to_camel(s: str) -> str:",
    ['assert snake_to_camel("hello_world") == "helloWorld"'], """
    def snake_to_camel(s):
        parts = [p for p in s.split("_") if p]
        if not parts:
            return ""
        return parts[0] + "".join(p[0].upper() + p[1:] for p in parts[1:])
    """, ['assert snake_to_camel("") == ""', 'assert snake_to_camel("___") == ""',
          'assert snake_to_camel("single") == "single"', 'assert snake_to_camel("a__b") == "aB"',
          'assert snake_to_camel("_private_var_") == "privateVar"',
          'assert snake_to_camel("get_http_response2") == "getHttpResponse2"'])

add("max_subarray", "Maximum subarray sum", """
    Return the largest sum of a non-empty contiguous sub-list. If all numbers are negative,
    the answer is the largest single element. Raise ValueError for an empty list.
    """, "def max_subarray(nums: list[int]) -> int:",
    ["assert max_subarray([-2, 1, -3, 4, -1, 2, 1, -5, 4]) == 6"], """
    def max_subarray(nums):
        if not nums:
            raise ValueError("empty")
        best = cur = nums[0]
        for x in nums[1:]:
            cur = max(x, cur + x)
            best = max(best, cur)
        return best
    """, ["assert max_subarray([-3, -1, -2]) == -1", "assert max_subarray([5]) == 5",
          "assert max_subarray([1, 2, 3]) == 6", "assert max_subarray([0, -1, 0]) == 0",
          "try:\n    max_subarray([])\n    assert False\nexcept ValueError:\n    pass"])

add("title_case", "Title case with minor words", """
    Capitalize each word of a sentence (first letter upper, rest lower), except words in
    minor_words, which stay fully lowercase. The first word is ALWAYS capitalized, even
    if it is a minor word. Matching against minor_words is case-insensitive. Words are
    separated by single spaces. An empty string returns "".
    """, "def title_case(s: str, minor_words: list[str]) -> str:",
    ['assert title_case("a clash of KINGS", ["a", "an", "of"]) == "A Clash of Kings"'], """
    def title_case(s, minor_words):
        minor = {w.lower() for w in minor_words}
        words = s.split(" ") if s else []
        out = []
        for i, w in enumerate(words):
            lw = w.lower()
            out.append(lw if i > 0 and lw in minor else lw[:1].upper() + lw[1:])
        return " ".join(out)
    """, ['assert title_case("", []) == ""', 'assert title_case("THE WIND", ["the"]) == "The Wind"',
          'assert title_case("the quick brown fox", ["The", "Quick"]) == "The quick Brown Fox"',
          'assert title_case("ab", []) == "Ab"', 'assert title_case("x of y", ["OF"]) == "X of Y"'])

add("binary_insert_index", "Leftmost insertion index", """
    Given a sorted list (ascending, may contain duplicates) and a value x, return the
    leftmost index at which x could be inserted while keeping the list sorted (i.e. the
    index of the first element >= x, or len(arr) if none). Must work for empty lists.
    """, "def binary_insert_index(arr: list[int], x: int) -> int:",
    ["assert binary_insert_index([1, 3, 5], 4) == 2"], """
    def binary_insert_index(arr, x):
        lo, hi = 0, len(arr)
        while lo < hi:
            mid = (lo + hi) // 2
            if arr[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        return lo
    """, ["assert binary_insert_index([], 7) == 0", "assert binary_insert_index([1, 2, 2, 2, 3], 2) == 1",
          "assert binary_insert_index([1, 3], 0) == 0", "assert binary_insert_index([1, 3], 9) == 2",
          "assert binary_insert_index([5, 5, 5], 5) == 0", "assert binary_insert_index([1, 3, 5], 3) == 1",
          "assert binary_insert_index(list(range(0, 200000, 2)), 99999) == 50000"])


def self_check():
    """Every reference must pass its examples and hidden tests."""
    bad = 0
    for p in P:
        ns: dict = {}
        exec(p["reference"], ns)
        for t in p["examples"] + p["hidden_tests"]:
            try:
                exec(t, dict(ns))
            except Exception as e:
                bad += 1
                print(f"FAIL {p['id']}: {t!r} -> {type(e).__name__} {e}")
    return bad


if __name__ == "__main__":
    n_bad = self_check()
    out = Path(__file__).with_name("problems.json")
    out.write_text(json.dumps(P, indent=2), encoding="utf-8")
    print(f"{len(P)} problems written to {out}; reference self-check failures: {n_bad}")
