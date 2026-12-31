"""SQLite-backed banking demo with explicit, atomic transaction boundaries."""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sqlite3
import uuid

class BankingError(ValueError):
    """A user-facing operation could not be completed."""

def money_to_cents(value: object) -> int:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as error:
        raise BankingError("Enter a valid amount.") from error
    if not amount.is_finite() or amount <= 0:
        raise BankingError("Amount must be greater than zero.")
    if amount.as_tuple().exponent < -2:
        raise BankingError("Use no more than two digits after the decimal.")
    cents = int(amount * 100)
    if cents > 1_000_000_000:
        raise BankingError("Amount is above the demo limit.")
    return cents

def format_money(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

class BankingService:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connection(self):
        connection = sqlite3.connect(self.database_path, timeout=15, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def _write_transaction(self):
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise

    def initialize(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 2 AND 48),
                    kind TEXT NOT NULL CHECK(kind IN ('Checking', 'Savings')),
                    balance_cents INTEGER NOT NULL DEFAULT 0 CHECK(balance_cents >= 0),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS transactions (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK(kind IN ('deposit', 'withdrawal', 'transfer')),
                    from_account_id TEXT REFERENCES accounts(id),
                    to_account_id TEXT REFERENCES accounts(id),
                    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    CHECK (
                        (kind = 'deposit' AND from_account_id IS NULL AND to_account_id IS NOT NULL) OR
                        (kind = 'withdrawal' AND from_account_id IS NOT NULL AND to_account_id IS NULL) OR
                        (kind = 'transfer' AND from_account_id IS NOT NULL AND to_account_id IS NOT NULL AND from_account_id <> to_account_id)
                    )
                );
                CREATE INDEX IF NOT EXISTS transactions_created_at_idx
                    ON transactions(created_at DESC);
                """
            )
            seeds = (
                ("acct-checking-01", "Maya Chen", "Checking", 245_000),
                ("acct-savings-02", "Elias Khan", "Savings", 742_550),
                ("acct-checking-03", "Ava Patel", "Checking", 98_025),
            )
            connection.executemany(
                "INSERT OR IGNORE INTO accounts(id,name,kind,balance_cents,created_at) VALUES (?,?,?,?,?)",
                [(account_id, name, kind, balance, utc_now()) for account_id, name, kind, balance in seeds],
            )

    def _require_account(self, connection, account_id: object):
        if not isinstance(account_id, str) or not account_id:
            raise BankingError("Choose an account.")
        account = connection.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
        if account is None:
            raise BankingError("That account was not found.")
        return account

    def _record(self, connection, kind, from_id, to_id, cents, note):
        transaction_id = uuid.uuid4().hex[:12].upper()
        connection.execute(
            """INSERT INTO transactions
               (id,kind,from_account_id,to_account_id,amount_cents,note,created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (transaction_id, kind, from_id, to_id, cents, str(note)[:100], utc_now()),
        )
        return transaction_id

    def create_account(self, name: object, kind: object) -> dict:
        if not isinstance(name, str) or not 2 <= len(name.strip()) <= 48:
            raise BankingError("Account name must be 2 to 48 characters.")
        if kind not in ("Checking", "Savings"):
            raise BankingError("Choose Checking or Savings.")
        account_id = "acct-" + uuid.uuid4().hex[:10]
        with self._write_transaction() as connection:
            connection.execute(
                "INSERT INTO accounts(id,name,kind,balance_cents,created_at) VALUES (?,?,?,0,?)",
                (account_id, name.strip(), kind, utc_now()),
            )
        return self.get_account(account_id)

    def get_account(self, account_id: str) -> dict:
        with self._connection() as connection:
            return self._account_dict(self._require_account(connection, account_id))

    @staticmethod
    def _account_dict(row) -> dict:
        return {"id": row["id"], "name": row["name"], "kind": row["kind"],
                "balanceCents": row["balance_cents"], "balance": format_money(row["balance_cents"])}

    def deposit(self, account_id: object, amount: object, note: object = "") -> dict:
        cents = money_to_cents(amount)
        with self._write_transaction() as connection:
            account = self._require_account(connection, account_id)
            connection.execute("UPDATE accounts SET balance_cents=balance_cents+? WHERE id=?",
                               (cents, account["id"]))
            transaction_id = self._record(connection, "deposit", None, account["id"], cents, note)
        return {"transactionId": transaction_id, "account": self.get_account(account["id"])}

    def withdraw(self, account_id: object, amount: object, note: object = "") -> dict:
        cents = money_to_cents(amount)
        with self._write_transaction() as connection:
            account = self._require_account(connection, account_id)
            if account["balance_cents"] < cents:
                raise BankingError("Insufficient funds. No change was made.")
            connection.execute("UPDATE accounts SET balance_cents=balance_cents-? WHERE id=?",
                               (cents, account["id"]))
            transaction_id = self._record(connection, "withdrawal", account["id"], None, cents, note)
        return {"transactionId": transaction_id, "account": self.get_account(account["id"])}

    def transfer(self, from_id: object, to_id: object, amount: object, note: object = "") -> dict:
        cents = money_to_cents(amount)
        if from_id == to_id:
            raise BankingError("Choose two different accounts.")
        with self._write_transaction() as connection:
            source = self._require_account(connection, from_id)
            target = self._require_account(connection, to_id)
            if source["balance_cents"] < cents:
                raise BankingError("Insufficient funds. Transfer was rolled back.")
            connection.execute("UPDATE accounts SET balance_cents=balance_cents-? WHERE id=?",
                               (cents, source["id"]))
            connection.execute("UPDATE accounts SET balance_cents=balance_cents+? WHERE id=?",
                               (cents, target["id"]))
            transaction_id = self._record(connection, "transfer", source["id"], target["id"], cents, note)
        return {"transactionId": transaction_id}

    def snapshot(self) -> dict:
        with self._connection() as connection:
            accounts = connection.execute("SELECT * FROM accounts ORDER BY created_at,name").fetchall()
            transactions = connection.execute(
                """SELECT t.*, source.name AS from_name, target.name AS to_name
                   FROM transactions t
                   LEFT JOIN accounts source ON source.id=t.from_account_id
                   LEFT JOIN accounts target ON target.id=t.to_account_id
                   ORDER BY t.created_at DESC,t.rowid DESC LIMIT 100"""
            ).fetchall()
        return {
            "accounts": [self._account_dict(row) for row in accounts],
            "transactions": [
                {"id": row["id"], "kind": row["kind"],
                 "fromAccountId": row["from_account_id"], "toAccountId": row["to_account_id"],
                 "fromName": row["from_name"], "toName": row["to_name"],
                 "amountCents": row["amount_cents"], "amount": format_money(row["amount_cents"]),
                 "note": row["note"], "createdAt": row["created_at"]}
                for row in transactions
            ],
        }