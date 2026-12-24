"""Product-update email: suppression list, one-click unsubscribe, send ledger.

Transactional mail (password reset, welcome) does not go through here. A
broadcast does, and it must carry a working unsubscribe link and the RFC 8058
List-Unsubscribe headers, or it is spam whatever it says. Tokens are HMACs of
the address under the session secret, so a link needs no lookup table and
cannot be forged for someone else's address.

`email_broadcast_log` makes a send idempotent: a rerun of the same campaign
skips everyone already sent to, so an interrupted send can simply be resumed.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import time
from urllib.parse import quote

from twohelixes import config, router, store

SCHEMA = """
CREATE TABLE IF NOT EXISTS email_suppressions (
    email       TEXT PRIMARY KEY,
    reason      TEXT NOT NULL,
    created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS email_broadcast_log (
    campaign    TEXT NOT NULL,
    email       TEXT NOT NULL,
    sent_at     REAL NOT NULL,
    ok          INTEGER NOT NULL,
    PRIMARY KEY (campaign, email)
);
"""

_ready_for = ""


def ensure_schema() -> None:
    global _ready_for
    target = store.dsn() or str(config.data_dir() / "twohelixes.db")
    if _ready_for == target:
        return
    store.connection().executescript(SCHEMA)
    _ready_for = target


def _norm(email: str) -> str:
    return (email or "").strip().lower()


def token(email: str) -> str:
    key = ("unsubscribe:" + config.session_secret()).encode()
    return hmac.new(key, _norm(email).encode(), hashlib.sha256).hexdigest()[:32]


def unsubscribe_url(email: str) -> str:
    site = config.site_url().rstrip("/")
    return f"{site}/email/unsubscribe?e={quote(_norm(email))}&t={token(email)}"


def suppressed(email: str) -> bool:
    ensure_schema()
    return store.one("SELECT 1 FROM email_suppressions WHERE email = ?", (_norm(email),)) is not None


def suppress(email: str, reason: str = "unsubscribe") -> None:
    ensure_schema()
    address = _norm(email)
    with store.transaction() as conn:
        conn.execute(
            "INSERT INTO email_suppressions (email, reason, created_at) VALUES (?, ?, ?)"
            " ON CONFLICT (email) DO NOTHING",
            (address, reason, time.time()),
        )


def already_sent(campaign: str, email: str) -> bool:
    ensure_schema()
    return store.one(
        "SELECT 1 FROM email_broadcast_log WHERE campaign = ? AND email = ? AND ok = 1",
        (campaign, _norm(email)),
    ) is not None


def record_send(campaign: str, email: str, ok: bool) -> None:
    ensure_schema()
    address = _norm(email)
    with store.transaction() as conn:
        conn.execute(
            "DELETE FROM email_broadcast_log WHERE campaign = ? AND email = ?", (campaign, address)
        )
        conn.execute(
            "INSERT INTO email_broadcast_log (campaign, email, sent_at, ok) VALUES (?, ?, ?, ?)",
            (campaign, address, time.time(), 1 if ok else 0),
        )


def _valid(ctx: router.Context) -> str | None:
    email = _norm(ctx.field("e") or "")
    supplied = str(ctx.field("t") or "")
    if not email or not hmac.compare_digest(supplied, token(email)):
        return None
    return email


def _page(message: str) -> router.Result:
    from twohelixes.routes.pages import _page as frame

    body = f"""
<main id="content"><section class="page-head"><div class="shell" style="max-width:40rem">
  <p class="kicker">Email preferences</p>
  <h1>{message}</h1>
  <p class="sub">Account email such as password resets is not affected.
  <a href="/">Back to twoHelixes</a></p>
</div></section></main>"""
    return router.html(frame("Email preferences — twoHelixes", "Email preferences.", body, "/email/unsubscribe"))


@router.get("/email/unsubscribe")
def unsubscribe_page(ctx: router.Context) -> router.Result:
    email = _valid(ctx)
    if email is None:
        return _page("That unsubscribe link is not valid")
    # A GET that changes state is what mail scanners prefetch, so the page asks
    # for one click; the RFC 8058 one-click POST below needs no page at all.
    e, t = html.escape(email), token(email)
    from twohelixes.routes.pages import _page as frame

    body = f"""
<main id="content"><section class="page-head"><div class="shell" style="max-width:40rem">
  <p class="kicker">Email preferences</p>
  <h1>Stop product-update email to {e}?</h1>
  <form method="post" action="/email/unsubscribe?e={quote(email)}&amp;t={t}" style="margin-top:1rem">
    <button class="btn btn-primary" type="submit">Unsubscribe</button>
  </form>
  <p class="sub">Account email such as password resets is not affected.</p>
</div></section></main>"""
    return router.html(frame("Email preferences — twoHelixes", "Email preferences.", body, "/email/unsubscribe"))


@router.post("/email/unsubscribe")
def unsubscribe(ctx: router.Context) -> router.Result:
    email = _valid(ctx)
    if email is None:
        return _page("That unsubscribe link is not valid")
    suppress(email)
    return _page("You are unsubscribed")
