"""The no-account CSV demo: paste rows, get the product's chart back.

It runs the same ingest (`ingest_path`, model fallback off), the same
rule-based chart router and column heuristics, and the same defaults and SVG
renderer as the app. It never calls a language model, so the page says so,
and nothing is stored: the bytes go to a temporary directory that is removed
before the response is built.
"""

from __future__ import annotations

import html
import tempfile
from pathlib import Path
from typing import Any

from twohelixes import config, router

MAX_BYTES = 200_000
MAX_ROWS = 5_000
MAX_COLUMNS = 40
PER_MINUTE = 20
PER_DAY = 300

SAMPLE = """month,region,revenue,orders
2024-01,North,12400,310
2024-02,North,13150,322
2024-03,North,14980,351
2024-04,North,15320,360
2024-05,North,16010,377
2024-06,North,17240,398
2024-01,South,9100,240
2024-02,South,8720,229
2024-03,South,10100,258
2024-04,South,10950,270
2024-05,South,11480,281
2024-06,South,12020,295
2024-01,West,6400,180
2024-02,West,7050,191
2024-03,West,7720,204
2024-04,West,8110,215
2024-05,West,8950,231
2024-06,West,9480,244
"""

SUGGESTIONS = (
    "How did revenue trend over time by region?",
    "Which region has the most revenue?",
    "Is revenue correlated with orders?",
    "Share of orders by region",
)


def _limited(ctx: router.Context) -> router.Result | None:
    from twohelixes import ratelimit

    decision = ratelimit._claim(  # noqa: SLF001 - same atomic claim as public reads
        f"ip:{ctx.client_ip}",
        [("demo_chart_minute", 60, PER_MINUTE), ("demo_chart_day", 86400, PER_DAY)],
    )
    if decision is None:
        return None
    return router.json_result(
        {
            "error": "rate_limited",
            "detail": "The demo allows a few charts a minute per address. "
            "Sign in for your own workspace.",
            "retry_after": decision.retry_after,
        },
        status=429,
        **{"Retry-After": str(decision.retry_after)},
    )


def chart_csv(text: str, question: str = "", mode: str = "light") -> dict[str, Any]:
    """Chart pasted CSV with the product pipeline. Raises ValueError for bad input."""
    from twohelixes.charts import defaults, svg
    from twohelixes.ingest import ingest_path
    from twohelixes.pipeline import figures, route

    data = text.encode("utf-8")
    if not text.strip():
        raise ValueError("Paste some CSV rows first.")
    if len(data) > MAX_BYTES:
        raise ValueError(f"The demo takes up to {MAX_BYTES // 1000} KB. Sign in to upload larger files.")

    with tempfile.TemporaryDirectory(prefix="th-demo-") as folder:
        path = Path(folder) / "pasted.csv"
        path.write_bytes(data)
        frame = ingest_path(path, allow_agent=False).frame

    if frame is None or frame.empty or frame.shape[1] < 1:
        raise ValueError("No table found. Use one header row and comma, tab or semicolon separators.")
    if frame.shape[1] > MAX_COLUMNS:
        raise ValueError(f"The demo charts up to {MAX_COLUMNS} columns.")
    truncated = len(frame) > MAX_ROWS
    if truncated:
        frame = frame.head(MAX_ROWS)

    question = " ".join(question.split())[:300]
    routed = route.classify(question, frame) if question else None
    proposed = routed.config if routed is not None else figures.heuristic_config(frame, question)
    chart = figures.validate_config(dict(proposed), frame)
    spec, warnings = figures.build(frame, chart, mode=mode)
    figure = defaults.apply(spec, mode=mode, chart_type=str(chart["chart_type"]))
    markup = svg.render(figure, width=760, height=440, mode=mode, transparent=True, theme_vars=True)

    if truncated:
        warnings = [*warnings, f"Charted the first {MAX_ROWS:,} rows."]
    return {
        "svg": markup,
        "chart_type": str(chart["chart_type"]),
        "title": str(chart.get("title") or ""),
        "x": chart.get("x"),
        "y": chart.get("y"),
        "color": chart.get("color"),
        "agg": chart.get("agg"),
        "method": "router" if routed is not None else "heuristic",
        "family": routed.family if routed is not None else None,
        "rows": int(len(frame)),
        "columns": [str(c) for c in frame.columns],
        "warnings": [str(w) for w in warnings],
    }


@router.post("/v1/demo/chart")
def demo_chart(ctx: router.Context) -> router.Result:
    if len(ctx.raw_body or "") > MAX_BYTES * 2:
        return router.error(413, "too_large", f"The demo takes up to {MAX_BYTES // 1000} KB.")
    text = ctx.field("csv")
    if not isinstance(text, str):
        return router.error(400, "missing_csv", "Send {\"csv\": \"...\"}.")
    limited = _limited(ctx)
    if limited is not None:
        return limited
    question = ctx.field("question") or ""
    mode = "dark" if str(ctx.field("mode") or "") == "dark" else "light"
    try:
        out = chart_csv(text, str(question), mode)
    except ValueError as exc:
        return router.error(400, "bad_csv", str(exc))
    except Exception as exc:  # noqa: BLE001 - a malformed paste must not 500
        return router.error(422, "could_not_chart", f"Could not chart this data: {exc}")
    return router.json_result(out, **{"Cache-Control": "no-store"})


SCRIPT = """
(function(){
  var f=document.getElementById('demo-form'),ta=document.getElementById('demo-csv'),
      q=document.getElementById('demo-q'),file=document.getElementById('demo-file'),
      out=document.getElementById('demo-chart'),st=document.getElementById('demo-status'),
      meta=document.getElementById('demo-meta'),btn=document.getElementById('demo-go');
  var MAX=%(max)d;
  function say(t){st.textContent=t;}
  file.addEventListener('change',function(){
    var x=file.files&&file.files[0]; if(!x)return;
    if(x.size>MAX){say('That file is '+Math.round(x.size/1000)+' KB; the demo takes up to '+(MAX/1000)+' KB.');file.value='';return;}
    x.text().then(function(t){ta.value=t;say('Loaded '+x.name+'. Press Draw chart.');});
  });
  document.querySelectorAll('[data-q]').forEach(function(b){
    b.addEventListener('click',function(){q.value=b.getAttribute('data-q');f.requestSubmit();});
  });
  f.addEventListener('submit',function(e){
    e.preventDefault(); btn.disabled=true; say('Drawing…');
    var dark=document.documentElement.getAttribute('data-theme')==='dark';
    fetch('/v1/demo/chart',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({csv:ta.value,question:q.value,mode:dark?'dark':'light'})})
    .then(function(r){return r.json().then(function(j){return [r.status,j];});})
    .then(function(p){
      var s=p[0],j=p[1]; btn.disabled=false;
      if(s!==200){out.innerHTML='';meta.textContent='';say(j.detail||j.error||'Could not draw that.');return;}
      out.innerHTML=j.svg;
      var svg=out.querySelector('svg'); if(svg){svg.setAttribute('role','img');svg.setAttribute('aria-label',(j.title||j.chart_type)+' chart');}
      var how=j.method==='router'?'matched your question ('+j.family+')':'picked from the column types';
      var parts=[j.chart_type+' chart',j.x?'x: '+j.x:'',j.y?'y: '+j.y+(j.agg?' ('+j.agg+')':''):'',j.color?'colour: '+j.color:'',j.rows+' rows'].filter(Boolean);
      meta.textContent=parts.join(' · ')+' — '+how+'.'+(j.warnings&&j.warnings.length?' '+j.warnings.join(' '):'');
      say('Chart ready: '+(j.title||j.chart_type)+'.');
      if(window.thTrack)try{window.thTrack('demo_chart',{type:j.chart_type});}catch(_){}
    }).catch(function(){btn.disabled=false;say('Network error. Try again.');});
  });
  f.requestSubmit();
})();
"""


@router.get("/try")
def try_page(ctx: router.Context) -> router.Result:
    from twohelixes.routes import growth

    site = config.site_url().rstrip("/")
    free = config.PLAN_ALLOWANCES["free"]["chat_query"]
    chips = "".join(
        f'<button type="button" class="btn btn-ghost demo-chip" data-q="{html.escape(s)}">{html.escape(s)}</button>'
        for s in SUGGESTIONS
    )
    body = f"""<main id="content"><section class="page-head"><div class="shell">
<p class="kicker">Free demo &middot; no account</p>
<h1>Paste a CSV, get a chart</h1>
<p class="sub">The same ingest, chart router and rendering the app uses. This page
never calls an AI model and keeps nothing: rows are parsed in memory and
discarded. Ask a question to steer the chart, or leave it blank.</p>
</div></section>
<section><div class="shell demo-grid">
<form id="demo-form" class="demo-input" novalidate>
  <label for="demo-csv"><b>CSV rows</b> <span class="sub">(header row first, up to {MAX_BYTES // 1000} KB)</span></label>
  <textarea id="demo-csv" name="csv" rows="14" spellcheck="false" autocomplete="off">{html.escape(SAMPLE)}</textarea>
  <label for="demo-file" class="demo-file">Or load a .csv / .tsv file from your device</label>
  <input id="demo-file" type="file" accept=".csv,.tsv,.txt,text/csv,text/tab-separated-values">
  <label for="demo-q"><b>Question</b> <span class="sub">(optional)</span></label>
  <input id="demo-q" name="question" type="text" maxlength="300"
    placeholder="e.g. Which region has the most revenue?">
  <div class="demo-chips" role="group" aria-label="Example questions">{chips}</div>
  <button id="demo-go" class="btn btn-primary" type="submit">Draw chart</button>
</form>
<div class="demo-output">
  <p id="demo-status" role="status" aria-live="polite" class="sub">Loading the sample&hellip;</p>
  <figure id="demo-chart" class="demo-chart"></figure>
  <p id="demo-meta" class="sub"></p>
  <div class="demo-next">
    <h2>Want the questions answered for you?</h2>
    <p>The app writes the SQL and Python, joins files and databases, and
    streams its reasoning. Free accounts get {free} AI charts a month, no card.</p>
    <p><a class="btn btn-primary" href="/app" data-action="signin" data-conversion="try-signup">Start free</a>
    <a class="btn btn-ghost" href="/pricing">See pricing</a></p>
  </div>
</div>
</div></section>
<section class="band"><div class="shell">
<h2>What this demo does and does not do</h2>
<ul class="rules">
<li>Charts line, bar, scatter, pie and other forms with the product&rsquo;s
accessible palette and the audit every product chart passes.</li>
<li>Picks the chart with rules: a question about time gets a line, a ranking a
bar, a correlation a scatter. Ambiguous questions fall back to the column types.</li>
<li>Does not reshape, join or clean beyond header and type detection &mdash; that
is what the AI analyst in the app is for.</li>
<li>Comparing tools? See <a href="/alternatives/mixpanel">Mixpanel</a> and
<a href="/alternatives/google-analytics">Google Analytics</a> comparisons.</li>
</ul>
</div></section></main>
<style>
.demo-grid{{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:var(--s5,32px);align-items:start}}
.demo-input{{display:flex;flex-direction:column;gap:10px}}
.demo-input textarea,.demo-input input[type=text]{{width:100%;font:13px/1.45 ui-monospace,SFMono-Regular,Menlo,monospace;padding:10px;border:1px solid var(--line,#c9ccd3);border-radius:8px;background:var(--surface,#fff);color:inherit;box-sizing:border-box}}
.demo-input input[type=text]{{font-family:inherit;font-size:15px}}
.demo-chips{{display:flex;flex-wrap:wrap;gap:6px}}
.demo-chip{{font-size:13px;padding:6px 10px;min-height:36px}}
.demo-file{{font-size:14px}}
.demo-chart{{margin:0;min-height:120px;border:1px solid var(--line,#c9ccd3);border-radius:12px;padding:8px;overflow:hidden}}
.demo-chart svg{{width:100%;height:auto;display:block}}
.demo-next{{margin-top:var(--s4,24px)}}
.demo-next h2{{font-size:1.25rem}}
@media (max-width:860px){{.demo-grid{{grid-template-columns:1fr}}}}
</style>
<script>{SCRIPT % {"max": MAX_BYTES}}</script>"""
    ld = {
        "@type": "WebApplication",
        "name": "twoHelixes CSV to chart",
        "url": f"{site}/try",
        "applicationCategory": "BusinessApplication",
        "operatingSystem": "Any (web browser)",
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "description": "Paste CSV rows and get an accessible chart, no account needed.",
    }
    return growth._page(  # noqa: SLF001 - shared marketing frame
        "Free CSV to chart maker, no signup — twoHelixes",
        "Paste CSV rows or load a file and get a clean, accessible chart in seconds. "
        "No account, no AI call, nothing stored.",
        "/try", body, [("Home", "/"), ("CSV demo", "/try")], extra=ld,
    )

