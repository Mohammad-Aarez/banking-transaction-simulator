import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from banking.service import BankingError, BankingService, money_to_cents

class BankingServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.service = BankingService(Path(self.temp_dir.name) / "test.sqlite3")
        self.maya, self.elias, self.ava = self.service.snapshot()["accounts"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_amounts_use_integer_cents_and_reject_fractional_cents(self):
        self.assertEqual(money_to_cents("19.99"), 1999)
        for value in ("0", "-1", "1.001", "NaN", "not-money"):
            with self.subTest(value=value), self.assertRaises(BankingError):
                money_to_cents(value)

    def test_deposit_changes_balance_and_writes_ledger_entry(self):
        before = self.maya["balanceCents"]
        result = self.service.deposit(self.maya["id"], "25.40", "Cash deposit")
        snapshot = self.service.snapshot()
        self.assertEqual(result["account"]["balanceCents"], before + 2540)
        self.assertEqual(snapshot["transactions"][0]["kind"], "deposit")
        self.assertEqual(snapshot["transactions"][0]["amountCents"], 2540)

    def test_withdrawal_updates_balance_and_ledger(self):
        before = self.ava["balanceCents"]
        self.service.withdraw(self.ava["id"], "20.25", "ATM")
        snapshot = self.service.snapshot()
        account = next(item for item in snapshot["accounts"] if item["id"] == self.ava["id"])
        self.assertEqual(account["balanceCents"], before - 2025)
        self.assertEqual(snapshot["transactions"][0]["kind"], "withdrawal")

    def test_insufficient_withdrawal_leaves_balance_and_history_unchanged(self):
        before = self.service.snapshot()
        with self.assertRaisesRegex(BankingError, "Insufficient funds"):
            self.service.withdraw(self.ava["id"], "999999.00")
        self.assertEqual(self.service.snapshot(), before)

    def test_transfer_moves_same_amount_and_records_one_atomic_entry(self):
        source_before = self.maya["balanceCents"]
        target_before = self.elias["balanceCents"]
        self.service.transfer(self.maya["id"], self.elias["id"], "100.15", "Shared rent")
        after = self.service.snapshot()
        balances = {account["id"]: account["balanceCents"] for account in after["accounts"]}
        self.assertEqual(balances[self.maya["id"]], source_before - 10015)
        self.assertEqual(balances[self.elias["id"]], target_before + 10015)
        self.assertEqual(after["transactions"][0]["kind"], "transfer")
        self.assertEqual(after["transactions"][0]["amountCents"], 10015)

    def test_failed_transfer_rolls_back_every_change(self):
        before = self.service.snapshot()
        with self.assertRaisesRegex(BankingError, "rolled back"):
            self.service.transfer(self.ava["id"], self.elias["id"], "999999.00")
        self.assertEqual(self.service.snapshot(), before)

    def test_same_account_transfer_is_rejected(self):
        with self.assertRaisesRegex(BankingError, "different accounts"):
            self.service.transfer(self.maya["id"], self.maya["id"], "1.00")

    def test_account_creation_starts_with_zero_balance(self):
        account = self.service.create_account("Noor Ali", "Savings")
        self.assertEqual(account["balanceCents"], 0)
        self.assertEqual(account["kind"], "Savings")

    def test_concurrent_withdrawals_never_overdraw_or_duplicate_success(self):
        account = self.service.create_account("Shared Test", "Checking")
        self.service.deposit(account["id"], "200.00")
        def withdraw_once(_):
            try:
                self.service.withdraw(account["id"], "10.00")
                return True
            except BankingError:
                return False
        with ThreadPoolExecutor(max_workers=12) as pool:
            outcomes = list(pool.map(withdraw_once, range(30)))
        self.assertEqual(sum(outcomes), 20)
        self.assertEqual(self.service.get_account(account["id"])["balanceCents"], 0)
        withdrawals = [tx for tx in self.service.snapshot()["transactions"] if tx["kind"] == "withdrawal"]
        self.assertEqual(len(withdrawals), 20)

if __name__ == "__main__":
    unittest.main()