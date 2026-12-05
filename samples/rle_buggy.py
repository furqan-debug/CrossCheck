# A typical first draft for tasks/rle.md: passes the visible examples,
# but drops the last run and never checks the input type.
def rle_encode(s: str) -> str:
    if s == "":
        return ""
    out = ""
    count = 1
    for i in range(1, len(s)):
        if s[i] == s[i - 1]:
            count += 1
        else:
            out += s[i - 1] + str(count)
            count = 1
    if count > 1:
        out += s[-1] + str(count)
    return out
