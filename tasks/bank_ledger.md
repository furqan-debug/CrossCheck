# Bank ledger

Implement a small in-memory bank. Money is stored as integer **cents** to avoid
floating-point errors.

- `open_account(owner, initial=0)` creates an account and returns its id. Ids are `1, 2, 3, ...` in order of opening. A negative `initial` raises `ValueError`.
- `deposit(account_id, amount)` and `withdraw(account_id, amount)` change the balance. `amount` must be a positive `int`, otherwise raise `ValueError`.
- Withdrawing more than the balance raises `ValueError` and leaves the balance unchanged (no overdrafts).
- `transfer(from_id, to_id, amount)` moves money atomically: if it fails for any reason, **no** balance changes. Transferring to the same account raises `ValueError`.
- Any unknown account id raises `KeyError`.
- `balance(account_id)` returns the current balance in cents.
- `history(account_id)` returns a list of `(kind, amount)` tuples in order, where kind is one of `"open"`, `"deposit"`, `"withdraw"`, `"transfer_in"`, `"transfer_out"`. Opening always records `("open", initial)`. Failed operations are not recorded. The returned list must be a copy: changing it must not affect the bank.

## Signature
```python
class Bank:
    def open_account(self, owner: str, initial: int = 0) -> int: ...
    def deposit(self, account_id: int, amount: int) -> None: ...
    def withdraw(self, account_id: int, amount: int) -> None: ...
    def transfer(self, from_id: int, to_id: int, amount: int) -> None: ...
    def balance(self, account_id: int) -> int: ...
    def history(self, account_id: int) -> list[tuple[str, int]]: ...
```

## Examples
```python
bank = Bank()
a = bank.open_account("Ali", 1000)
b = bank.open_account("Sara")
bank.transfer(a, b, 300)
assert bank.balance(a) == 700 and bank.balance(b) == 300
assert bank.history(b) == [("open", 0), ("transfer_in", 300)]
```
