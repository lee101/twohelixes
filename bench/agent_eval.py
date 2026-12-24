"""End-to-end agent eval: harder chart questions through the real pipeline.

Signs up a throwaway account (or uses --cookie), asks each question against a
sample dataset via POST /v1/query, and records the chart form, traces drawn,
audit findings, warnings and latency. A case passes when a figure comes back
with marks, the audit is clean and the form is one of the acceptable ones.
Failures stay in the report.

  PYTHONPATH=interp .venv-13/bin/python bench/agent_eval.py --base https://twohelixes.com --out /tmp/agent_eval.json
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import time
import urllib.request
from pathlib import Path

CASES = [
    ("orders", "Monthly net revenue by region with a 3-month rolling average", {"line", "area"}),
    ("orders", "Refund rate by channel and region as a heatmap", {"heatmap"}),
    ("web_traffic", "Is bounce rate correlated with conversions across sources?", {"scatter", "bubble"}),
    ("subscriptions", "Retention by signup cohort and months since signup", {"heatmap", "line"}),
    ("support_tickets", "Distribution of first response time by priority", {"box", "histogram", "violin"}),
    ("energy", "Daily energy usage with a linear trend line and the next 30 days forecast", {"line", "scatter", "area"}),
    ("orders", "Waterfall of how each region contributed to the change in net revenue from 2024 to 2025", {"waterfall", "bar", "hbar"}),
    ("ecommerce_funnel", "Conversion funnel from visit to purchase", {"funnel", "bar", "hbar"}),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:7474")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=len(CASES))
    ap.add_argument("--skip", type=int, default=0)
    args = ap.parse_args()
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def post(path: str, body: dict, timeout: float = 240) -> tuple[int, dict]:
        req = urllib.request.Request(args.base + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": "twohelixes-agent-eval/1.0"}, method="POST")
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except ValueError:
                return e.code, {}

    email = f"agent-eval-{int(time.time())}@example.com"
    status, _ = post("/v1/auth/signup", {"email": email, "password": "agent-eval-" + str(time.time_ns())})
    if status >= 300:
        print("signup failed", status)
        return 1
    results = []
    for sample, question, ok_forms in CASES[args.skip: args.skip + args.limit]:
        t = time.time()
        status, body = post("/v1/query", {"q": question, "sample": sample, "mode": "light"})
        for _ in range(3):
            if status != 429:
                break
            time.sleep(65)
            status, body = post("/v1/query", {"q": question, "sample": sample, "mode": "light"})
        fig = body.get("figure") or {}
        traces = fig.get("data") or []
        forms = sorted({str(tr.get("type") or "scatter") for tr in traces})
        chart_type = (body.get("config") or {}).get("chart_type") or (body.get("config") or {}).get("type")
        marks = sum(len(tr.get("x") or tr.get("values") or tr.get("z") or tr.get("y") or []) for tr in traces)
        row = {
            "sample": sample, "question": question, "status": status,
            "chart_type": chart_type, "trace_types": forms, "traces": len(traces), "marks": marks,
            "audit": body.get("audit"), "warnings": body.get("warnings"),
            "error": body.get("error") or body.get("detail"),
            "seconds": round(time.time() - t, 1),
            "title": ((fig.get("layout") or {}).get("title") or {}).get("text") if isinstance((fig.get("layout") or {}).get("title"), dict) else (fig.get("layout") or {}).get("title"),
        }
        row["pass"] = bool(status == 200 and traces and marks and not row["audit"] and (chart_type in ok_forms or set(forms) & ok_forms))
        results.append(row)
        print(json.dumps({k: row[k] for k in ("pass", "sample", "chart_type", "trace_types", "marks", "seconds", "status", "error")}))
    args.out.write_text(json.dumps({"base": args.base, "account": email, "results": results}, indent=2))
    print(f"passed {sum(r['pass'] for r in results)}/{len(results)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
