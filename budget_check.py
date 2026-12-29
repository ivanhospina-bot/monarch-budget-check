"""
Standalone weekly Monarch Money budget check for Groceries, Eating Out, and Gas.

Designed to run unattended (GitHub Actions / Azure Function) with NO saved
session file and NO interactive prompts:
  - Logs into Monarch fresh every run using email + password + TOTP secret
    (all read from environment variables / secrets).
  - Emails an HTML summary via Gmail SMTP using an app password.

Required environment variables:
  MONARCH_EMAIL
  MONARCH_PASSWORD
  MONARCH_MFA_SECRET     (TOTP "manual entry" secret key, not a 6-digit code)
  GMAIL_ADDRESS          (sender Gmail address)
  GMAIL_APP_PASSWORD     (Gmail App Password, NOT the regular account password)
  REPORT_TO              (optional, defaults to GMAIL_ADDRESS)
"""
from __future__ import annotations

import asyncio
import os
import smtplib
import sys
from datetime import date, datetime, timedelta
from email.mime.text import MIMEText

from monarchmoney import MonarchMoney

# Weekly caps (USD). Set to None for "track only, no cap".
LIMITS = {
    "groceries": 200.00,
    "eating_out": 100.00,
    "gas": None,
}

CATEGORY_LABELS = {
    "groceries": ("Groceries", "\U0001F6D2"),   # 🛒
    "eating_out": ("Eating Out", "\U0001F37D"),  # 🍽️
    "gas": ("Gas", "\u26FD"),                    # ⛽
}

CATEGORY_KEYWORDS = {
    "groceries": ["grocer"],
    "eating_out": ["restaurant", "dining", "eating out", "fast food", "coffee"],
    "gas": ["gas", "fuel", "petrol"],
}

CATEGORY_EXCLUDE_KEYWORDS = {
    "gas": ["electric", "utility", "utilities"],
}


def week_bounds(today: date) -> tuple[date, date]:
    """Return (Sunday, Saturday) bounds of the current week containing `today`."""
    days_since_sunday = (today.weekday() + 1) % 7
    sunday = today - timedelta(days=days_since_sunday)
    saturday = sunday + timedelta(days=6)
    return sunday, saturday


def bucket_for_category(name: str) -> str | None:
    lowered = name.lower()
    for bucket, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in lowered for kw in keywords):
            if any(ex in lowered for ex in CATEGORY_EXCLUDE_KEYWORDS.get(bucket, [])):
                continue
            return bucket
    return None


def require_env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        print(f"ERROR: missing required environment variable {name}", file=sys.stderr)
        sys.exit(1)
    return val


async def fetch_budget_data():
    email = require_env("MONARCH_EMAIL")
    password = require_env("MONARCH_PASSWORD")
    mfa_secret = require_env("MONARCH_MFA_SECRET")

    mm = MonarchMoney()
    await mm.login(
        email=email,
        password=password,
        save_session=False,
        use_saved_session=False,
        mfa_secret_key=mfa_secret,
    )

    today = date.today()
    start, end = week_bounds(today)

    categories_resp = await mm.get_transaction_categories()
    categories = categories_resp.get("categories", [])

    bucket_category_ids: dict[str, list[str]] = {"groceries": [], "eating_out": [], "gas": []}
    bucket_category_names: dict[str, list[str]] = {"groceries": [], "eating_out": [], "gas": []}
    for cat in categories:
        bucket = bucket_for_category(cat.get("name", ""))
        if bucket:
            bucket_category_ids[bucket].append(cat["id"])
            bucket_category_names[bucket].append(cat["name"])

    totals: dict[str, float] = {}
    line_items: dict[str, list[tuple[str, str, float]]] = {}
    for bucket, cat_ids in bucket_category_ids.items():
        if not cat_ids:
            totals[bucket] = 0.0
            line_items[bucket] = []
            continue
        result = await mm.get_transactions(
            limit=200,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            category_ids=cat_ids,
        )
        txns = result.get("allTransactions", {}).get("results", [])
        expenses = [t for t in txns if t.get("amount", 0) < 0]
        total = sum(abs(t["amount"]) for t in expenses)
        totals[bucket] = total
        items = []
        for t in sorted(expenses, key=lambda t: t["date"]):
            merchant = (t.get("merchant") or {}).get("name") or t.get("plaidName") or "Unknown"
            d = datetime.strptime(t["date"], "%Y-%m-%d").date()
            items.append((f"{d.strftime('%b')}{d.day} ({d.strftime('%a')})", merchant, abs(t["amount"])))
        line_items[bucket] = items

    return start, end, totals, line_items, bucket_category_names


def build_report(start: date, end: date, totals, line_items, bucket_category_names):
    """Build (subject, html_body, overall_status) from the fetched data."""
    overall_status = "OK"
    statuses: dict[str, str] = {}
    for bucket in ("groceries", "eating_out", "gas"):
        spent = totals[bucket]
        limit = LIMITS[bucket]
        if limit is None:
            statuses[bucket] = "WARNING"  # no cap -> treat as "keep an eye on it"
            continue
        if spent > limit:
            statuses[bucket] = "OVER"
            overall_status = "OVER"
        elif spent >= 0.9 * limit:
            statuses[bucket] = "WARNING"
            if overall_status == "OK":
                overall_status = "WARNING"
        else:
            statuses[bucket] = "OK"

    status_emoji = {"OK": "\u2705", "WARNING": "\u26A0\uFE0F", "OVER": "\U0001F6A8"}
    overall_emoji = status_emoji[overall_status if overall_status in status_emoji else "OK"]
    overall_word = {"OK": "All Good", "WARNING": "Nearing Limit", "OVER": "Over Budget"}[overall_status]

    date_range_label = f"{start.strftime('%b %-d') if os.name != 'nt' else start.strftime('%b %#d')} - " \
                        f"{end.strftime('%b %-d') if os.name != 'nt' else end.strftime('%b %#d')}"

    subject = f"{overall_emoji} Weekly Budget Check ({date_range_label}): {overall_word}"

    html_parts = [
        f"<p>Here's how spending looked for <b>{date_range_label}</b>:</p>",
    ]

    for bucket in ("groceries", "eating_out", "gas"):
        label, emoji = CATEGORY_LABELS[bucket]
        spent = totals[bucket]
        limit = LIMITS[bucket]
        s_emoji = status_emoji[statuses[bucket]]
        if limit is None:
            summary = f"<b>{emoji} {label}: ${spent:,.2f} spent (no set limit)</b> {s_emoji}"
        else:
            summary = f"<b>{emoji} {label}: ${spent:,.2f} / ${limit:,.2f} limit</b> {s_emoji}"

        html_parts.append(f"<p style='margin-bottom:2px'>{summary}</p>")

        items = line_items[bucket]
        if items:
            li_html = "".join(
                f"<li>{d} - {merchant} - ${amount:,.2f}</li>" for d, merchant, amount in items
            )
            html_parts.append(f"<ul style='margin-top:4px'>{li_html}</ul>")
        else:
            html_parts.append("<ul style='margin-top:4px'><li>No transactions this week</li></ul>")

    takeaway = {
        "OK": "Great week — everything's comfortably within budget! \U0001F389",
        "WARNING": "Getting close on a couple of categories — worth keeping an eye on the rest of the week.",
        "OVER": "A category or two ran over this week — might be worth a quick look at what drove it.",
    }[overall_status]
    html_parts.append(f"<p>{takeaway}</p>")

    body = "".join(html_parts)
    return subject, body


def send_email(subject: str, html_body: str):
    gmail_address = require_env("GMAIL_ADDRESS")
    gmail_app_password = require_env("GMAIL_APP_PASSWORD")
    report_to = os.environ.get("REPORT_TO") or gmail_address

    msg = MIMEText(html_body, "html")
    msg["Subject"] = subject
    msg["From"] = gmail_address
    msg["To"] = report_to

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(gmail_address, gmail_app_password)
        server.sendmail(gmail_address, [report_to], msg.as_string())


async def main():
    start, end, totals, line_items, bucket_category_names = await fetch_budget_data()
    subject, html_body = build_report(start, end, totals, line_items, bucket_category_names)

    print(f"Subject: {subject}")
    print(html_body)

    send_email(subject, html_body)
    print("Email sent.")


if __name__ == "__main__":
    asyncio.run(main())
