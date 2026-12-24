#!/usr/bin/env python3
"""Send a product-update email to account holders.

Dry run by default: prints who would receive it. Sends only with --to (one
address, for a test) or with --all plus --confirm <campaign>, so a broadcast
cannot be started by a stray flag. Skips suppressed addresses, test and bot
accounts, and anyone this campaign already reached, so a rerun resumes.

  PYTHONPATH=interp .venv-13/bin/python scripts/send-update-email.py --campaign update-2026-12-charts
  ... --to you@example.org
  ... --all --confirm update-2026-12-charts
"""

from __future__ import annotations

import argparse
import re
import sys
import time

from twohelixes import store
from twohelixes.emails import send
from twohelixes.routes import email_prefs

SUBJECTS = {"update-2026-12-charts": "Ten chart rules we enforce in code"}
VALID = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
TEST_DOMAINS = {"example.com", "example.org", "example.net", "test.com", "localhost", "mailinator.com"}
TEST_PREFIXES = ("visualbench", "e2e", "sites-", "test-", "test+", "bench", "probe", "smoke")


def eligible(email: str) -> bool:
    e = email.strip().lower()
    if not VALID.match(e):
        return False
    local, domain = e.rsplit("@", 1)
    if domain in TEST_DOMAINS or domain.endswith(".test") or domain.endswith(".invalid"):
        return False
    return not local.startswith(TEST_PREFIXES)


def recipients() -> list[str]:
    rows = store.query("SELECT email FROM users WHERE email IS NOT NULL ORDER BY created_at")
    seen: set[str] = set()
    out: list[str] = []
    for row in rows:
        e = str(row["email"]).strip().lower()
        if e and e not in seen and eligible(e):
            seen.add(e)
            out.append(e)
    return out


def send_one(campaign: str, email: str) -> bool:
    url = email_prefs.unsubscribe_url(email)
    body = send.render(f"{campaign}.html", email=email, unsubscribe_url=url, campaign=campaign)
    return send.send_html(
        email,
        SUBJECTS[campaign],
        body,
        headers={"List-Unsubscribe": f"<{url}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--campaign", required=True, choices=sorted(SUBJECTS))
    ap.add_argument("--to")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--confirm", default="")
    ap.add_argument("--rate", type=float, default=4.0, help="messages per second")
    args = ap.parse_args()
    store.init()
    email_prefs.ensure_schema()

    if args.to:
        ok = send_one(args.campaign, args.to)
        print("test", "sent" if ok else "FAILED (smtp unset or rejected)")
        return 0 if ok else 1

    todo = [e for e in recipients() if not email_prefs.suppressed(e)]
    pending = [e for e in todo if not email_prefs.already_sent(args.campaign, e)]
    print(f"eligible={len(todo)} pending={len(pending)} already_sent={len(todo) - len(pending)}")
    if not args.all:
        domains: dict[str, int] = {}
        for e in pending:
            d = e.rsplit("@", 1)[1]
            domains[d] = domains.get(d, 0) + 1
        print("top domains:", sorted(domains.items(), key=lambda kv: -kv[1])[:10])
        print("dry run; nothing sent")
        return 0
    if args.confirm != args.campaign:
        print("refusing: pass --confirm", args.campaign)
        return 2
    sent = failed = 0
    for e in pending:
        ok = send_one(args.campaign, e)
        email_prefs.record_send(args.campaign, e, ok)
        sent += ok
        failed += not ok
        time.sleep(1.0 / max(args.rate, 0.1))
    print(f"sent={sent} failed={failed}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
