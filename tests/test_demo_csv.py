"""The no-account CSV demo charts with the product pipeline and keeps nothing."""

from __future__ import annotations

import json

import pytest

from twohelixes import router
from twohelixes.charts import defaults
from twohelixes.routes import demo


@pytest.fixture(scope="module", autouse=True)
def _routes() -> None:
    router.build()


def _post(body: dict, ip: str = "203.0.113.9") -> tuple[int, dict]:
    status, _ct, _h, payload = router.handle(
        "POST", "/v1/demo/chart", "", json.dumps(body), json.dumps({"cf-connecting-ip": ip})
    )
    return int(status), json.loads(payload)


def test_sample_draws_a_line_over_time() -> None:
    out = demo.chart_csv(demo.SAMPLE, "How did revenue trend over time by region?")
    assert out["chart_type"] == "line"
    assert out["x"] == "month" and out["y"] == "revenue"
    assert out["svg"].lstrip().startswith("<svg")
    assert out["rows"] == 18


def test_a_ranking_question_is_routed_to_a_bar() -> None:
    out = demo.chart_csv(demo.SAMPLE, "Which region has the most revenue?")
    assert out["chart_type"] == "bar"
    assert out["method"] == "router" and out["x"] == "region"


def test_no_question_falls_back_to_column_heuristics() -> None:
    out = demo.chart_csv("team,score\nA,3\nB,5\nC,2\n")
    assert out["method"] == "heuristic"
    assert out["svg"]


def test_user_column_names_are_escaped_in_the_svg() -> None:
    out = demo.chart_csv('"<script>x</script>",v\na,1\nb,2\n')
    assert "<script>" not in out["svg"]


def test_empty_and_oversized_input_are_refused() -> None:
    with pytest.raises(ValueError):
        demo.chart_csv("   ")
    with pytest.raises(ValueError):
        demo.chart_csv("a,b\n" + "1,2\n" * 60_000)


def test_endpoint_round_trip_and_missing_field() -> None:
    status, body = _post({"csv": demo.SAMPLE, "question": "Share of orders by region"}, "203.0.113.10")
    assert status == 200, body
    assert body["svg"]
    status, body = _post({}, "203.0.113.10")
    assert status == 400


def test_endpoint_is_rate_limited_per_address() -> None:
    ip = "203.0.113.77"
    codes = [_post({"csv": "a,b\nx,1\ny,2\n"}, ip)[0] for _ in range(demo.PER_MINUTE + 1)]
    assert codes[-1] == 429 and codes[0] == 200


def test_try_page_is_public_and_in_the_sitemap() -> None:
    status, ct, _h, body = router.handle("GET", "/try", "", "", "{}")
    assert int(status) == 200 and "text/html" in ct
    assert body.count("<h1") == 1 and 'rel="canonical"' in body and "WebApplication" in body
    _s, _c, _h, sitemap = router.handle("GET", "/sitemap.xml", "", "", "{}")
    assert "/try</loc>" in sitemap
