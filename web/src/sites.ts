/**
 * Website analytics: add a site, paste one tag, watch the first events land,
 * then ask questions of them. The collector, the site API and the query path
 * all existed before this view; without it there was no way to get a snippet
 * short of calling the API by hand.
 */

import { ApiError, api } from "./api";
import { button, el } from "./chart";

export interface Site {
  id: string;
  domain: string;
  name: string;
  snippet: string;
  dashboard_id: string | null;
  created_at: number;
}

interface RecentEvent {
  event_name: string;
  ts: number;
  page_path: string | null;
  referrer_host: string | null;
  device: string | null;
  country: string | null;
}

interface Totals {
  events: number;
  users: number;
  sessions: number;
  page_views: number;
}

export interface SitesHooks {
  onAsk: (site: Site, question: string) => void;
  onOpenDashboard: (id: string) => void;
  onChange: (sites: Site[]) => void;
}

const POLL_MS = 5000;
const STARTERS = [
  "Which pages get the most views, and how has that changed this week?",
  "Where do visitors come from, by referrer?",
  "Daily users over the last 30 days",
];

function ago(ts: number): string {
  const s = Math.max(0, Math.round(Date.now() / 1000 - ts));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

export class SitesView {
  readonly root = el("section", "sites-view");
  private sites: Site[] = [];
  private list = el("div", "sites-list");
  private status = el("p", "sites-status");
  private timer: number | null = null;
  private cards = new Map<string, { live: HTMLElement; recent: HTMLElement; actions: HTMLElement }>();

  constructor(private hooks: SitesHooks) {
    this.root.setAttribute("aria-label", "Website analytics");
    const head = el("div", "sites-head");
    const h = el("h2");
    h.textContent = "Website analytics";
    const sub = el("p", "sites-sub");
    sub.textContent =
      "Add your site, paste one script tag before </head>, and page views arrive here within seconds. " +
      "Then ask questions of the events like any other data. Visitors who send Do Not Track or Global Privacy Control are not tracked.";
    head.append(h, sub);

    const form = document.createElement("form");
    form.className = "sites-form";
    const input = document.createElement("input");
    input.className = "control-input";
    input.name = "domain";
    input.placeholder = "example.com";
    input.autocomplete = "off";
    input.setAttribute("aria-label", "Site domain");
    input.required = true;
    const add = document.createElement("button");
    add.type = "submit";
    add.className = "btn btn-primary";
    add.textContent = "Add site";
    form.append(input, add);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      void this.create(input.value.trim(), add, input);
    });
    this.status.setAttribute("role", "status");
    this.status.setAttribute("aria-live", "polite");
    this.root.append(head, form, this.status, this.list);
  }

  async load(): Promise<void> {
    try {
      const payload = await api.get<{ sites: Site[] }>("/v1/analytics/sites");
      this.sites = payload.sites ?? [];
      this.status.textContent = "";
    } catch (err) {
      this.status.textContent = err instanceof ApiError && err.status === 401
        ? "Sign in to add a site."
        : "Could not load your sites.";
      this.sites = [];
    }
    this.hooks.onChange(this.sites);
    this.draw();
    void this.poll();
  }

  stop(): void {
    if (this.timer !== null) window.clearTimeout(this.timer);
    this.timer = null;
  }

  private async create(domain: string, add: HTMLButtonElement, input: HTMLInputElement): Promise<void> {
    if (!domain) return;
    add.disabled = true;
    this.status.textContent = "Adding…";
    try {
      const site = await api.post<Site>("/v1/analytics/sites", { domain });
      this.sites = [site, ...this.sites];
      input.value = "";
      this.status.textContent = `Added ${site.domain}. Paste the tag below into every page.`;
      this.hooks.onChange(this.sites);
      this.draw();
      void this.poll();
    } catch (err) {
      const code = err instanceof ApiError ? err.code : "";
      this.status.textContent =
        code === "invalid_domain" ? "That does not look like a domain. Try example.com."
          : code === "site_already_exists" ? "That domain is already registered."
            : err instanceof ApiError && err.status === 401 ? "Sign in to add a site."
              : "Could not add the site.";
    } finally {
      add.disabled = false;
    }
  }

  private draw(): void {
    this.list.replaceChildren();
    this.cards.clear();
    if (!this.sites.length) {
      const empty = el("div", "sites-empty");
      empty.innerHTML =
        "<strong>No sites yet.</strong> Add a domain above to get your tracking tag. " +
        'Single-page apps are covered: route changes are tracked automatically. Custom events are one call: <code>th("track", "sign_up", {plan: "pro"})</code>.';
      this.list.append(empty);
      return;
    }
    for (const site of this.sites) this.list.append(this.card(site));
  }

  private card(site: Site): HTMLElement {
    const card = el("article", "site-card");
    const top = el("div", "site-top");
    const name = el("h3");
    name.textContent = site.domain;
    const live = el("span", "site-live is-waiting");
    live.textContent = "Checking…";
    top.append(name, live);

    const snippetWrap = el("div", "site-snippet");
    const pre = el("pre");
    const code = el("code");
    code.textContent = site.snippet;
    pre.append(code);
    const copy = button("Copy tag", () => {
      void navigator.clipboard?.writeText(site.snippet).then(
        () => { copy.textContent = "Copied"; window.setTimeout(() => (copy.textContent = "Copy tag"), 1600); },
        () => { copy.textContent = "Select and copy"; },
      );
    });
    copy.classList.add("site-copy");
    snippetWrap.append(pre, copy);

    const recent = el("div", "site-recent");
    const actions = el("div", "site-actions");
    card.append(top, snippetWrap, recent, actions);
    this.cards.set(site.id, { live, recent, actions });
    this.drawActions(site, actions, false);
    return card;
  }

  private drawActions(site: Site, actions: HTMLElement, hasEvents: boolean): void {
    actions.replaceChildren();
    if (!hasEvents) {
      const hint = el("p", "site-hint");
      hint.textContent =
        "Waiting for the first event. Open your site in another tab after adding the tag; this card updates on its own.";
      actions.append(hint);
      return;
    }
    const ask = el("div", "site-ask");
    for (const q of STARTERS) {
      ask.append(button(q, () => this.hooks.onAsk(site, q)));
    }
    actions.append(ask);
    if (site.dashboard_id) {
      const open = button("Open dashboard", () => this.hooks.onOpenDashboard(site.dashboard_id!));
      open.className = "btn btn-primary btn-small";
      actions.append(open);
    } else {
      const build = button("Build dashboard", async () => {
        build.disabled = true;
        build.textContent = "Building…";
        try {
          const r = await api.post<{ dashboard_id: string }>(
            `/v1/analytics/sites/${encodeURIComponent(site.id)}/dashboard`,
          );
          site.dashboard_id = r.dashboard_id;
          this.hooks.onOpenDashboard(r.dashboard_id);
        } catch {
          build.disabled = false;
          build.textContent = "Build dashboard";
          this.status.textContent = "The dashboard could not be built yet. Try again once more events arrive.";
        }
      });
      actions.append(build);
    }
  }

  private async poll(): Promise<void> {
    this.stop();
    if (!this.sites.length || !this.root.isConnected) {
      if (this.sites.length) this.timer = window.setTimeout(() => void this.poll(), POLL_MS);
      return;
    }
    let waiting = false;
    await Promise.all(this.sites.slice(0, 10).map(async (site) => {
      const card = this.cards.get(site.id);
      if (!card) return;
      try {
        const id = encodeURIComponent(site.id);
        const [recent, summary] = await Promise.all([
          api.get<{ events: RecentEvent[] }>(`/v1/analytics/events?site_id=${id}&days=30&limit=6`),
          api.get<{ totals: Totals }>(`/v1/analytics/summary?site_id=${id}&days=7&compact=1`),
        ]);
        const events = recent.events ?? [];
        const had = card.live.classList.contains("is-live");
        if (!events.length) {
          waiting = true;
          card.live.className = "site-live is-waiting";
          card.live.textContent = "Waiting for first event";
          card.recent.replaceChildren();
          if (had) this.drawActions(site, card.actions, false);
          return;
        }
        const t = summary.totals;
        card.live.className = "site-live is-live";
        card.live.textContent = `Live · last event ${ago(events[0].ts)}`;
        const stats = el("dl", "site-stats");
        for (const [label, value] of [
          ["Page views", t.page_views], ["Users", t.users], ["Sessions", t.sessions], ["Events", t.events],
        ] as const) {
          const d = el("div");
          const dt = el("dt");
          dt.textContent = `${label} (7d)`;
          const dd = el("dd");
          dd.textContent = Number(value || 0).toLocaleString();
          d.append(dt, dd);
          stats.append(d);
        }
        const ul = el("ul", "site-events");
        for (const e of events) {
          const li = el("li");
          const what = el("b");
          what.textContent = e.event_name;
          const where = el("span");
          where.textContent = [e.page_path, e.referrer_host && `from ${e.referrer_host}`, e.device, e.country]
            .filter(Boolean).join(" · ");
          const when = el("time");
          when.textContent = ago(e.ts);
          li.append(what, where, when);
          ul.append(li);
        }
        card.recent.replaceChildren(stats, ul);
        if (!had) this.drawActions(site, card.actions, true);
      } catch {
        card.live.className = "site-live is-waiting";
        card.live.textContent = "Status unavailable";
      }
    }));
    // Fast while someone is waiting on an install, slow once data flows.
    this.timer = window.setTimeout(() => void this.poll(), waiting ? POLL_MS : POLL_MS * 6);
  }
}
