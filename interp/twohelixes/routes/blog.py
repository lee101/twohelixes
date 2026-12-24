"""Field-notes posts.

Each post is a function returning its article body, plus one `Post` record
that drives the index card, the BlogPosting structured data and the sitemap -
so a post added here is listed everywhere without anyone remembering to.
Every claim in these posts is checkable against the repository.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from typing import Callable

from twohelixes import config, router


@dataclass(frozen=True)
class Post:
    slug: str
    kicker: str
    date: str
    date_label: str
    title: str
    summary: str
    body: Callable[[str], str]

    @property
    def path(self) -> str:
        return f"/blog/{self.slug}"


def _agentic(mode: str) -> str:
    return """
<h2>Two kinds of agent, two different jobs</h2>
<p class="sub">There are agents <em>inside</em> twoHelixes, answering
questions, and coding agents <em>outside</em> it that work on the product
itself. They follow the same rule: an agent may propose anything, but only
measured evidence decides whether the work ships.</p>

<h2 style="margin-top:2rem">Inside: a pipeline that cannot dead-end</h2>
<p class="sub">A question goes through discovery, joining, shaping, chart
selection and rendering. Each stage is a small agent with a narrow
contract, and each one degrades instead of aborting:</p>
<ul class="sub">
  <li><b>Route before you reason.</b> A lexical gate decides the chart form
  when a question names it outright (&ldquo;is X correlated with Y&rdquo;), so
  no model is called at all. Every rule is written to abstain when unsure,
  because a wrong chart costs more than a two-hundredth of a cent.</li>
  <li><b>Cheap first, escalate on failure.</b> Small structured decisions go to
  a fast low-cost model. When that call fails, the request escalates to the
  caller's model rather than returning nothing. A cheaper tier should never
  mean that you sometimes get no answer.</li>
  <li><b>Salvage, not apology.</b> If anything escapes a stage, the run charts
  the largest source frame and says what it approximated. A failed join
  charts the largest table alone. The last fallback is a table, which any
  frame can produce.</li>
  <li><b>One shared deadline.</b> Three stages retrying independently can
  outlive the proxy timeout, and a chart nobody is still waiting for is the
  same as no chart.</li>
  <li><b>The trace proves the work.</b> Each stage streams its thoughts, code
  and output while it runs, then folds to one line when the chart arrives.
  When a run fails, the trace stays open at the stage that failed.</li>
</ul>
<p class="sub">Longer work, such as deep research, runs on a per-minute
meter stored in the database, not in a worker's memory. It survives restarts. A research run that produces
nothing is refunded in full.</p>

<h2 style="margin-top:2rem">A runtime that tunes itself, carefully</h2>
<p class="sub">Numeric loops the agent writes can be compiled to native code.
Instead of trusting one timing, the runtime races the compiled and
interpreted versions. It stops early when one side is four times faster and
otherwise takes the median of three. The verdict is cached beside the
compiled library, so no other worker repeats the race. A variant that
disagrees with CPython, or runs slower than it, is retired. On a drawdown loop
over 400,000 floats this took one call from 197 ms to 0.7 ms. If the
accelerated run raises anything, the step is repeated once in plain Python
from a clean namespace, because the agent must never see an error that its
own code would not produce.</p>

<h2 style="margin-top:2rem">Outside: coding agents that improve the product</h2>
<p class="sub">Many changes to twoHelixes are now proposed by coding agents
that work in the repository on the same machine as production. What keeps
that safe is not trust in the agent but a fixed loop that every change has to
pass:</p>
<ol class="sub">
  <li><b>Find the gap with evidence.</b> Agents read screenshots, logs and
  quality reports before writing code. One recent change started from the
  finding that the website-analytics API had no screen in the app at all, so
  the only way to get a tracking tag was to call the API by hand. That became
  the Sites view.</li>
  <li><b>Measure before adopting.</b> A technique is tried on real inputs
  first, and failures stay in the report. Static embeddings resolve which
  column a question means, measured at 0.27 against 0.03 for the next
  candidate. Embeddings are not used to classify intent, because the same
  measurement showed no threshold that separates the intents.</li>
  <li><b>Benchmarks that look at pixels.</b> The chart benchmark draws all 19
  chart forms through both renderers and counts the marks the browser actually
  drew. The visual benchmark puts every form inside the real chart card, at
  phone and desktop widths, in both themes. A benchmark that only ran the
  exporter would pass while two thirds of the forms drew nothing in the UI.
  That has happened here before.</li>
  <li><b>End-to-end, then reload.</b> End-to-end tests run the built binary
  with its own database. Every dashboard configuration is asserted twice,
  once before and once after a reload, because a control that redraws locally
  and never saves looks perfect in a screenshot.</li>
  <li><b>Ship one batch with a rollback.</b> Each deploy records its rollback
  first and is checked against the live site afterwards. If anything
  regresses, the deploy is rolled back.</li>
</ol>
<p class="sub">Agents make confident mistakes, so the useful question is never
whether an agent is right. It is what evidence would show that it is wrong,
and whether the loop collects that evidence before a customer sees the
result.</p>
"""


def _sandbox(mode: str) -> str:
    return """
<p class="lead-in">A data agent that cannot run code is a chatbot. One that
runs code carelessly is a liability. This post explains how twoHelixes runs
model-written Python, SQL and HTML: what each layer actually enforces, and
the limits we have not closed yet.</p>

<h2>Layer one: decide what the code may say</h2>
<p class="sub">Before agent-written Python runs, it is parsed into a syntax
tree and checked. Process control and filesystem destruction are refused by
name: <code>os.system</code>, <code>os.remove</code>,
<code>shutil.rmtree</code>, <code>subprocess</code>, <code>ctypes</code> and
<code>multiprocessing</code>, along with <code>compile</code>,
<code>exit</code> and <code>quit</code>.</p>
<p class="sub">The more important refusals are about secrets. Agent code runs
inside a server process whose environment holds API keys and database
credentials, and the data being analysed can contain text written to steer a
model. So the check refuses the steps that turn &ldquo;write pandas&rdquo;
into &ldquo;read a key and send it somewhere&rdquo;. It blocks
<code>os.environ</code> and <code>getenv</code>, the server's own modules,
<code>open</code>, and string literals that point at system paths such as
<code>/proc</code> or <code>/etc</code>. It refuses network modules
(<code>requests</code>, <code>httpx</code>, <code>urllib</code>,
<code>socket</code>) and <code>importlib</code>. It also refuses the indirect
routes to all of these: dunder walks such as <code>__subclasses__</code> and
<code>__globals__</code>, <code>vars()</code> and <code>globals()</code>, and
<code>getattr</code> with a computed attribute name. The test suite tries
each of those escapes and requires every one to be refused, alongside
ordinary analysis code that must still run. The namespace arrives pre-loaded with pandas, polars,
numpy, scipy, statsmodels, scikit-learn and Plotly, so the agent rarely needs
to import anything. The namespace is built once per worker and copied for each
run, which also means one run cannot leave state behind for the next.</p>

<h2 style="margin-top:2rem">Layer two: a watchdog that actually fires</h2>
<p class="sub">Every run has a deadline. When it passes, the watchdog raises
a <code>Timeout</code> into the running thread with
<code>PyThreadState_SetAsyncExc</code>, and clears any exception that had not
landed by the time the run returned. An earlier version only set a flag that
nothing read, so a runaway loop could hold a request open indefinitely. One
caveat matters here: that exception is checked between bytecodes, so it
cannot interrupt a blocking call. That is why nothing slow is allowed inside
a database transaction. A thread stuck in a socket read would otherwise keep
the write lock.</p>

<h2 style="margin-top:2rem">Layer three: the process around it</h2>
<p class="sub">The server runs as a dedicated unprivileged system user under
systemd with <code>NoNewPrivileges</code>, a private <code>/tmp</code>,
<code>ProtectHome</code>, <code>ProtectSystem=full</code> and protected kernel
tunables. It has hard memory and task ceilings, so a runaway allocation is
contained by the operating system rather than by hope. Hosted notebooks run
as a separate process that receives an explicit allowlist of environment
variables (<code>PATH</code>, <code>HOME</code>, locale and certificate
paths) and nothing else. API keys and database credentials never reach a
notebook cell.</p>

<h2 style="margin-top:2rem">Layer four: SQL is checked, not trusted</h2>
<p class="sub">Generated SQL is checked as read-only before it reaches a
driver, and it is row-bounded. The in-browser reshaping engine only ever runs
SQL that its own compiler produced from a typed step plan. Model-written or
user-written SQL never reaches that worker. Every SQL literal in the server
is prepared against the live Postgres schema in the test suite, so a renamed
column fails a build instead of a request.</p>

<h2 style="margin-top:2rem">Layer five: generated pages get an opaque origin</h2>
<p class="sub">The coding agent produces single-file HTML pages. They render
in an iframe with <code>sandbox="allow-scripts"</code> and deliberately
without <code>allow-same-origin</code>. That gives the page an opaque origin,
so its scripts cannot read twoHelixes cookies or call the API as you. The
server sends the same restriction as a Content-Security-Policy header, so it
holds even when the page is opened directly.</p>

<h2 style="margin-top:2rem">What this is not</h2>
<p class="sub">The interpreter for interactive questions runs inside the
worker process for speed. A cold <code>import pandas</code> per request would
cost more than the model call. The syntax checks are guard rails against an
agent damaging its host, not a proof that hostile code cannot escape. The
operating-system layer is what bounds the damage. Running arbitrary untrusted
code from many tenants needs per-run process isolation with its own
filesystem and network policy. We treat that as the next step, not something
already done, and this page will say so until it ships.</p>
"""


def _dataviz(mode: str) -> str:
    from twohelixes.routes import showcase

    channels = showcase.chart_svg("channels", mode, 480, 320)
    revenue = showcase.chart_svg("revenue", mode, 480, 320)
    return f"""
<p class="lead-in">Every chart twoHelixes draws passes through the same
defaults and is audited again after it is built. These are the rules behind
those defaults. They are short enough to adopt anywhere, and none of them is
a matter of taste.</p>

<h2>1. Colour is assigned in fixed order, never cycled</h2>
<p class="sub">The first series always gets the first hue, and the eighth
gets the eighth. A ninth series is folded into a neutral
&ldquo;Other&rdquo;. It never wraps back to the first colour, because two
series sharing a hue is a lie the reader cannot detect.</p>

<h2 style="margin-top:2rem">2. Scatter, bubble and map charts stop at three series</h2>
<p class="sub">On a scatter plot any two series can sit side by side. The
full eight-colour palette cannot keep every pair distinguishable under
colour-vision deficiency, so these forms cap at three series and say so.</p>

<h2 style="margin-top:2rem">3. No dual axes</h2>
<p class="sub">Two y-axes let whoever chooses the scales draw any crossing
they like. Secondary-axis assignments are removed. Two measures on different
scales become two charts, or one indexed chart.</p>

<h2 style="margin-top:2rem">4. Sequential is one hue; diverging is two around a gray</h2>
<p class="sub">Magnitude goes from light to dark in a single hue. Signed
data uses two hues that meet at a neutral midpoint, so zero looks like
zero.</p>

<h2 style="margin-top:2rem">5. Low-contrast colours must carry labels</h2>
<p class="sub">Three light-mode palette slots fall below 3:1 contrast
against the page. A chart that uses them must ship direct labels or a
legend. Every colour was validated in both light and dark mode for lightness
band, chroma, colour-vision separation and contrast.</p>

<figure class="figure">{channels}
<figcaption>Rendered live by the production chart defaults: one measure in
the first palette slot, a zero baseline and no secondary axis.</figcaption></figure>

<h2 style="margin-top:2rem">6. Thin lines, never bars, and say so</h2>
<p class="sub">500,000 points on a line chart amounts to 9.8&nbsp;MB of JSON
drawn into about 900 pixels. Oversized line and scatter traces are reduced
with largest-triangle-three-buckets sampling, which keeps the spikes.
Measured on that series, the result was 4,000 points and 78&nbsp;KB, with the
outlier spike still in it. The chart always notes what it did: &ldquo;Drew 4,000
of 500,000 points, sampled preserving peaks.&rdquo; Bars are never thinned,
because a bar per category <em>is</em> the chart.</p>

<h2 style="margin-top:2rem">7. Titles follow the data</h2>
<p class="sub">When someone changes the x-axis, a title that says &ldquo;by
region&rdquo; is now wrong. Titles naming a dropped measure, or a grouping
that is no longer on the axis, are rewritten. Prose a person wrote is left
alone, and so is any title they locked.</p>

<h2 style="margin-top:2rem">8. Dashboard tiles drop their own titles</h2>
<p class="sub">A tile already has a caption. A second heading inside a
260-pixel box wastes the room the plot needs, and goes stale the moment a
channel changes. Tiles also hide the toolbar, because a tile is for reading,
not editing.</p>

<h2 style="margin-top:2rem">9. Theme belongs to the viewer</h2>
<p class="sub">A tile saved in daylight should not come back as a white
plate on a dark dashboard. Theme-owned layout keys are stripped and
re-applied for whoever is looking. Charts embedded on our own pages use CSS
custom properties, so one copy reads correctly in both themes without
JavaScript.</p>

<figure class="figure">{revenue}
<figcaption>The same exporter serves customers and this page. Switch your
system theme to see it re-colour.</figcaption></figure>

<h2 style="margin-top:2rem">10. Always a chart</h2>
<p class="sub">If the chosen form cannot be built, the pipeline steps down:
first to the form the column types imply, then to a table. An empty shaped
result falls back to the unshaped frame, with a note. A question should never
end in an error message when the data could still be shown.</p>

<p class="sub" style="margin-top:2rem">These are enforced in code. A finished
figure is re-read by an audit that reports anything that slipped through,
and the test suite requires that audit to come back empty for every example
chart, in both themes.</p>
"""


POSTS: tuple[Post, ...] = (
    Post(
        slug="agentic-patterns",
        kicker="Agents",
        date="2026-12-24",
        date_label="24 December 2026",
        title="Agents that propose, evidence that decides",
        summary=(
            "The agentic patterns inside the twoHelixes pipeline, and the loop "
            "coding agents follow to improve the product: benchmarks that count "
            "pixels, reload-twice end-to-end tests and rollback-first deploys."
        ),
        body=_agentic,
    ),
    Post(
        slug="sandboxed-code-execution",
        kicker="Security",
        date="2026-12-24",
        date_label="24 December 2026",
        title="Running model-written code without trusting it",
        summary=(
            "Five layers between an agent's Python, SQL and HTML and your data: "
            "what each one enforces, and the limit we have not closed yet."
        ),
        body=_sandbox,
    ),
    Post(
        slug="data-visualization-best-practices",
        kicker="Charts",
        date="2026-12-24",
        date_label="24 December 2026",
        title="Ten chart rules we enforce in code",
        summary=(
            "Fixed colour order, no dual axes, three-series scatter, labelled "
            "low-contrast hues, honest downsampling and titles that follow the "
            "data: the defaults behind every twoHelixes chart."
        ),
        body=_dataviz,
    ),
)

BY_SLUG = {post.slug: post for post in POSTS}


def index_cards() -> str:
    return "".join(
        f"""
  <a class="card" href="{post.path}">
    <p class="kicker">{html.escape(post.kicker)} · {html.escape(post.date_label)}</p>
    <h2 style="font-size:1.35rem">{html.escape(post.title)}</h2>
    <p>{html.escape(post.summary)}</p>
  </a>"""
        for post in sorted(POSTS, key=lambda p: p.date, reverse=True)
    )


def _render(post: Post, mode: str) -> router.Result:
    from twohelixes.routes.pages import _page, _public_html

    site = config.site_url().rstrip("/")
    schema = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "BlogPosting",
            "headline": post.title,
            "description": post.summary,
            "datePublished": post.date,
            "dateModified": post.date,
            "author": {"@type": "Person", "name": "Lee Penkman"},
            "publisher": {"@type": "Organization", "name": "twoHelixes"},
            "mainEntityOfPage": site + post.path,
        },
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    others = "".join(
        f'<li><a href="{p.path}">{html.escape(p.title)}</a></li>'
        for p in POSTS
        if p.slug != post.slug
    )
    body = f"""
<main id="content">
<article class="post">
<section class="page-head"><div class="shell" style="max-width:52rem">
  <p class="kicker"><a href="/blog">Field notes</a> · {html.escape(post.kicker)} · {html.escape(post.date_label)}</p>
  <h1>{html.escape(post.title)}</h1>
  <p class="sub">{html.escape(post.summary)}</p>
</div></section>
<section><div class="shell" style="max-width:52rem">
{post.body(mode)}
  <h2 style="margin-top:2.5rem">Read next</h2>
  <ul class="sub">{others}<li><a href="/blog/open-product-analytics">Product analytics should end in a question</a></li></ul>
  <div class="actions" style="margin-top:1.5rem"><a class="btn btn-primary" href="/app">Ask a question of the sample data</a>
  <a class="btn btn-ghost" href="/blog">All field notes</a></div>
</div></section>
</article>
</main>"""
    return _public_html(
        _page(
            f"{post.title} — twoHelixes",
            post.summary,
            body,
            post.path,
            head=f'<script type="application/ld+json">{schema}</script>',
        )
    )


@router.get("/blog/{slug}")
def post_page(ctx: router.Context) -> router.Result:
    post = BY_SLUG.get(ctx.params["slug"])
    if post is None:
        if ctx.params["slug"] == "open-product-analytics":
            from twohelixes.routes.pages import open_product_analytics_blog

            return open_product_analytics_blog(ctx)
        return router.error(404, "not_found")
    mode = "dark" if (ctx.q("mode", "light") or "").strip().lower() == "dark" else "light"
    return _render(post, mode)
