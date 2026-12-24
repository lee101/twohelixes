"""Field-notes posts and the product-update unsubscribe path."""

from __future__ import annotations

import importlib.util
import time
from pathlib import Path

import pytest

from twohelixes import router, store
from twohelixes.charts import defaults  # noqa: F401
from twohelixes.routes import blog, email_prefs


@pytest.fixture(scope="module", autouse=True)
def _routes() -> None:
    router.build()
    store.init()
    email_prefs.ensure_schema()


def _req(method: str, path: str, query: str = "") -> tuple[int, str]:
    status, _ct, _h, body = router.handle(method, path, query, "", "{}")
    return int(status), body


@pytest.mark.parametrize("post", blog.POSTS, ids=lambda p: p.slug)
def test_post_renders_and_is_listed(post: blog.Post) -> None:
    status, body = _req("GET", post.path)
    assert status == 200
    assert '"@type":"BlogPosting"' in body
    assert post.title.replace("'", "&#x27;") in body
    _, index = _req("GET", "/blog")
    assert post.path in index
    _, sitemap = _req("GET", "/sitemap.xml")
    assert post.path in sitemap


def test_existing_post_and_unknown_slug() -> None:
    assert _req("GET", "/blog/open-product-analytics")[0] == 200
    assert _req("GET", "/blog/does-not-exist")[0] == 404


def test_dataviz_post_embeds_live_charts() -> None:
    _, body = _req("GET", "/blog/data-visualization-best-practices")
    assert body.count("<svg") >= 4


def test_unsubscribe_requires_valid_token_and_suppresses() -> None:
    email = f"reader-{time.time_ns()}@realdomain.co"
    bad = f"e={email}&t=deadbeef"
    assert "not valid" in _req("POST", "/email/unsubscribe", bad)[1]
    assert not email_prefs.suppressed(email)
    good = f"e={email}&t={email_prefs.token(email)}"
    page = _req("GET", "/email/unsubscribe", good)[1]
    assert "Unsubscribe" in page and not email_prefs.suppressed(email)
    assert "unsubscribed" in _req("POST", "/email/unsubscribe", good)[1]
    assert email_prefs.suppressed(email)
    _req("POST", "/email/unsubscribe", good)
    assert email_prefs.suppressed(email)


def test_token_is_case_insensitive_and_address_bound() -> None:
    assert email_prefs.token("A@B.co") == email_prefs.token("a@b.co")
    assert email_prefs.token("a@b.co") != email_prefs.token("c@b.co")


def test_broadcast_log_is_idempotent() -> None:
    email = f"log-{time.time_ns()}@realdomain.co"
    assert not email_prefs.already_sent("t", email)
    email_prefs.record_send("t", email, False)
    assert not email_prefs.already_sent("t", email)
    email_prefs.record_send("t", email, True)
    assert email_prefs.already_sent("t", email)


def test_recipient_filter_drops_test_accounts() -> None:
    path = Path(__file__).resolve().parents[1] / "scripts" / "send-update-email.py"
    spec = importlib.util.spec_from_file_location("send_update", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.eligible("ana@company.io")
    for e in ("sites-390-1@example.com", "visualbench@twohelixes.com", "x@y", "a@foo.test"):
        assert not mod.eligible(e)
    body = mod.send.render("update-2026-12-charts.html", email="a@b.co", unsubscribe_url="U", campaign="c")
    assert "{{" not in body and 'href="U"' in body
