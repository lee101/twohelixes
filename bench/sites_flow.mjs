// Sign up, add a tracked site, post one event as a real visitor would, and
// screenshot the Sites view waiting and live at phone and desktop widths.
import { chromium } from '/nvme0n1-disk/code/visualbench/node_modules/playwright/index.mjs';
const base = process.argv[2] || 'http://127.0.0.1:7491';
const out = process.argv[3] || 'visualbench/live';
const browser = await chromium.launch({ executablePath: process.env.CHROME || '/home/administrator/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome' });
const errors = [];
for (const [w, h] of [[390, 844], [1440, 900]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h } });
  const page = await ctx.newPage();
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 200)); });
  await page.goto(base + '/app');
  const email = `sites-${w}-${Date.now()}@example.com`;
  const r = await page.evaluate(async (email) => (await fetch('/v1/auth/signup', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ email, password: 'correct-horse-battery-9' }) })).status, email);
  if (r >= 300) throw new Error('signup ' + r);
  await page.goto(base + '/app?view=sites');
  await page.waitForSelector('.sites-form');
  await page.screenshot({ path: `${out}/sites-empty-${w}.png` });
  const domain = `shop${w}.example.com`;
  await page.fill('.sites-form input', domain);
  await page.click('.sites-form button');
  await page.waitForSelector('.site-card');
  await page.waitForFunction(() => document.querySelector('.site-live')?.textContent?.includes('Waiting'), null, { timeout: 15000 });
  await page.screenshot({ path: `${out}/sites-waiting-${w}.png`, fullPage: true });
  const key = await page.evaluate(() => JSON.parse(document.querySelector('.site-snippet code').textContent.match(/__thConfig=(\{.*?\});/)[1]).siteId);
  const now = Date.now();
  const evs = ['/', '/pricing', '/checkout'].map((p, i) => ({ event: 'page_view', messageId: crypto.randomUUID(), ts: now - i * 1000, client_id: 'c1', session_id: 's1', page_location: `https://${domain}${p}`, page_path: p, referrer: 'https://news.ycombinator.com/', engagement_ms: 12000, sample_rate: 1, props: {} }));
  const res = await fetch(base + '/v1/collect', { method: 'POST', headers: { 'content-type': 'text/plain;charset=UTF-8', 'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', origin: `https://${domain}` }, body: JSON.stringify({ site_id: key, events: evs }) });
  console.log('collect', res.status, await res.text());
  await page.waitForFunction(() => document.querySelector('.site-live')?.classList.contains('is-live'), null, { timeout: 20000 });
  await page.screenshot({ path: `${out}/sites-live-${w}.png`, fullPage: true });
  const opts = await page.$$eval('.app-left select option, select.control-input option', os => os.map(o => o.textContent));
  console.log(w, 'ok', opts.filter(t => t.includes('website')).join('|'));
  await ctx.close();
}
await browser.close();
console.log('errors', JSON.stringify(errors));
