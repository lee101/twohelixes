// Live-site screenshots at the fleet's four viewports, plus console errors and LCP/CLS.
import { chromium } from '/nvme0n1-disk/code/visualbench/node_modules/playwright/index.mjs';
const base = process.argv[2] || 'https://twohelixes.com';
const out = process.argv[3] || 'visualbench/live';
const pages = (process.argv[4] || '/,/pricing,/features,/datasets,/app,/docs/analytics-parity,/alternatives,/use-cases').split(',');
const sizes = [[320,568],[390,844],[820,1180],[1366,800],[1440,900]];
const browser = await chromium.launch({ executablePath: process.env.CHROME || '/home/administrator/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome' });
const report = [];
for (const [w,h] of sizes) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  for (const p of pages) {
    const page = await ctx.newPage();
    const errors = [];
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0,200)); });
    page.on('pageerror', e => errors.push(String(e).slice(0,200)));
    await page.addInitScript(() => {
      window.__lcp = 0; window.__cls = 0;
      new PerformanceObserver(l => { for (const e of l.getEntries()) window.__lcp = e.startTime; }).observe({ type: 'largest-contentful-paint', buffered: true });
      new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({ type: 'layout-shift', buffered: true });
    });
    const t = Date.now();
    let status = 0;
    try { const r = await page.goto(base + p, { waitUntil: 'networkidle', timeout: 30000 }); status = r.status(); } catch (e) { errors.push('goto ' + e.message.slice(0,100)); }
    await page.waitForTimeout(600);
    const m = await page.evaluate(() => ({ lcp: Math.round(window.__lcp), cls: +window.__cls.toFixed(3), overflow: document.documentElement.scrollWidth - innerWidth })).catch(() => ({}));
    const name = (p === '/' ? 'home' : p.replace(/^\//,'').replace(/\//g,'_')) + `-${w}x${h}.png`;
    await page.screenshot({ path: `${out}/${name}`, fullPage: false });
    report.push({ p, w, status, ms: Date.now() - t, ...m, errors });
    await page.close();
  }
  await ctx.close();
}
await browser.close();
for (const r of report) console.log(JSON.stringify(r));
