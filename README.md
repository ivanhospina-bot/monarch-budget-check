# Monarch Budget Check

Automated weekly email summary of spending in **Groceries**, **Eating Out**, and
**Gas** against set limits, pulled from Monarch Money and sent via Gmail.

Runs on a schedule via GitHub Actions — no laptop required, no servers to
manage, free on GitHub's included Actions minutes.

## How it works

`budget_check.py`:
1. Logs into Monarch Money fresh each run (email + password + TOTP secret —
   no saved session, no manual MFA step).
2. Pulls this week's (Sun–Sat) transactions for Groceries, Eating Out, and Gas.
3. Builds an HTML summary (status emoji per category + full transaction list).
4. Emails it via Gmail SMTP using an App Password.

## One-time setup

### 1. Monarch credentials
Your Monarch account needs:
- A **password** set (Settings → Security → Edit password) — works alongside
  "Sign in with Google", doesn't replace it.
- **MFA enabled via an authenticator app**, with the **manual entry secret key**
  saved (shown once during setup, under "Can't scan?").

### 2. Gmail App Password
Google Account → Security → 2-Step Verification (must be on) → App passwords →
create one for this project. Use this instead of your real Gmail password.

### 3. GitHub repo secrets
In this repo: **Settings → Secrets and variables → Actions → New repository
secret**. Add each of these:

| Secret name | Value |
|---|---|
| `MONARCH_EMAIL` | Your Monarch login email |
| `MONARCH_PASSWORD` | The Monarch password you set in step 1 |
| `MONARCH_MFA_SECRET` | The TOTP manual-entry secret key |
| `GMAIL_ADDRESS` | Sending Gmail address |
| `GMAIL_APP_PASSWORD` | The App Password from step 2 |
| `REPORT_TO` | Where the report should be emailed (can be the same Gmail address) |

### 4. Schedule
Defined in `.github/workflows/budget-check.yml` — defaults to **Tuesday and
Saturday, 8 AM Central**. Edit the `cron` line to change it.

## Manual test run

From the repo's **Actions** tab → "Weekly Monarch Budget Check" → **Run
workflow** — triggers it immediately without waiting for the schedule.

## Adjusting budget limits

Edit the `LIMITS` dict at the top of `budget_check.py`:

```python
LIMITS = {
    "groceries": 200.00,
    "eating_out": 100.00,
    "gas": None,  # None = track only, no cap
}
```
