# Ledgerline — Banking Transaction Simulator

A local educational banking simulator with a browser dashboard and a SQLite ledger. It demonstrates object-oriented service code, exact money arithmetic, atomic transfers, rollback, and serialized concurrent writes. All account holders and balances are fictional.

## Requirements

- Python 3.10 or newer
- No package installation is required; the app uses Python's standard library.

## Run the app

From the project folder in VS Code's PowerShell terminal:

    python app.py

Open http://127.0.0.1:8080. Keep the terminal open while using the dashboard; press Ctrl+C to stop it.

## Run the tests

    python -m unittest discover -s tests -v

The tests cover money parsing, deposits, withdrawals, transfer atomicity, rollback on insufficient funds, account creation, and concurrent withdrawals.

## What the simulator does

- Opens Checking and Savings demo accounts.
- Deposits and withdraws funds.
- Transfers between accounts in one SQLite transaction.
- Keeps a timestamped transaction ledger.
- Blocks invalid amounts, same-account transfers, and overdrafts.
- Uses integer cents and SQLite BEGIN IMMEDIATE; rejected operations roll back without adding a ledger row.
- Provides a responsive dashboard with account balances, activity, and an action panel.

## Project structure

    app.py                 Local-only HTTP API and static file server
    banking/service.py     SQLite schema and banking operations
    tests/test_service.py  Standard-library unit and concurrency tests
    web/index.html         Dashboard layout
    web/styles.css         Responsive dashboard styling
    web/app.js             Browser interaction
    data/                  Local SQLite database (ignored by Git)

This project is a classroom simulation, not real banking software. It has no authentication, compliance controls, or production deployment hardening.