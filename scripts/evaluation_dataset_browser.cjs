/* Offline portable review verification; synthetic download is never imported as Human. */
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');
const { pathToFileURL, fileURLToPath } = require('node:url');
const root = process.cwd();
const requireWeb = createRequire(path.join(root, 'apps/web/package.json'));
const { chromium } = requireWeb('@playwright/test');
const [reviewArg, outputArg] = process.argv.slice(2);
const review = path.resolve(reviewArg);
const output = path.resolve(outputArg);
const allowed = path.join(root, '.runtime', 'evaluation', 'recovery-20261015') + path.sep;
if (!review.startsWith(allowed) || !output.startsWith(allowed) || fs.existsSync(output)) throw Error('fresh owned review paths required');
fs.mkdirSync(output, { recursive: true });
(async () => {
  const data = JSON.parse(fs.readFileSync(path.join(review, 'review-data.json'), 'utf8'));
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
  let external = 0;
  await page.route(/^https?:/, route => { external += 1; return route.abort(); });
  const ids = [];
  let links = 0;
  try {
    const concise = data.review_plan?.precision_review?.checklist;
    for (const filename of ['owner-review.html', ...(concise ? ['human-checklist.html'] : []), ...fs.readdirSync(review).filter(x => /^batch-\d+\.html$/.test(x)).sort()]) {
      await page.goto(pathToFileURL(path.join(review, filename)).href);
      const hrefs = await page.locator('a').evaluateAll(nodes => nodes.map(n => n.getAttribute('href')));
      for (const href of hrefs) {
        const link = new URL(href, pathToFileURL(path.join(review, filename)));
        if (link.protocol !== 'file:') throw Error('nonlocal review link');
        const target = fileURLToPath(link);
        if (!target.startsWith(review + path.sep) || !fs.existsSync(target)) throw Error('nonportable link: ' + href);
        if (link.hash) {
          const text = fs.readFileSync(target, 'utf8');
          const anchor = decodeURIComponent(link.hash.slice(1));
          if (!text.includes("id='" + anchor + "'") && !text.includes('id="' + anchor + '"')) throw Error('missing anchor: ' + href);
        }
        links += 1;
      }
      if (filename.startsWith('batch-')) {
        const bound = JSON.parse(await page.locator('#bound-review-data').textContent());
        if (bound.dataset_sha256 !== data.dataset_sha256) throw Error('dataset identity mismatch');
        const articles = page.locator('article');
        if (await articles.count() !== bound.rows.length) throw Error('case denominator mismatch');
        for (let i = 0; i < bound.rows.length; i += 1) {
          const row = bound.rows[i];
          const article = articles.nth(i);
          if (await article.getAttribute('data-case-id') !== row.case.task.id) throw Error('case identity mismatch');
          const visible = await article.innerText();
          if (!visible.includes(row.case.task.question) || !visible.includes(row.case.gold.reference)) throw Error('question/Gold not readable');
          const values = await article.locator('pre').evaluateAll(nodes => nodes.map(n => { try { return JSON.parse(n.textContent); } catch { return null; } }));
          if (!values.some(v => JSON.stringify(v) === JSON.stringify(row.evidence))) throw Error('evidence display mismatch');
          if (row.execution.status !== 'NOT_RUN' || row.execution.raw_answer !== null) throw Error('invented execution');
          ids.push(row.case.task.id);
        }
      }
      if (filename === 'human-checklist.html') {
        const cards = page.locator('article');
        if (await cards.count() !== concise.length) throw Error('concise membership mismatch');
        for (let i = 0; i < concise.length; i += 1) {
          const card = cards.nth(i), row = concise[i];
          if (await card.getAttribute('data-case-id') !== row.case_id) throw Error('concise case mismatch');
          const visible = await card.innerText();
          for (const text of [row.question, ...row.required, row.advice, row.dispute]) {
            if (!visible.includes(text)) throw Error('concise readable field mismatch');
          }
          await card.locator('summary').click();
          const expected = row.evidence.flatMap(g => g.alternatives.flatMap(a => a.map(e => e.quote)));
          const quotes = card.locator('blockquote');
          if (await quotes.count() !== expected.length) throw Error('concise evidence count');
          for (let n = 0; n < expected.length; n += 1) {
            if (await quotes.nth(n).innerText() !== expected[n]) throw Error('concise exact quote mismatch');
          }
          await card.locator('summary').click();
        }
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({ path: path.join(output, 'concise-desktop.png') });
        await page.setViewportSize({ width: 390, height: 844 });
        if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) throw Error('concise mobile overflow');
        await page.screenshot({ path: path.join(output, 'concise-mobile.png') });
        await page.setViewportSize({ width: 1440, height: 1000 });
      }
      if (filename === 'owner-review.html') {
        if (data.policy_review) {
          const bound = JSON.parse(await page.locator('#bound-policy-review').textContent());
          if (JSON.stringify(bound) !== JSON.stringify(data.policy_review)) throw Error('policy projection mismatch');
          const expected = data.policy_review.rows.filter(r => r.differences.length || r.semantic_dispute || r.execution_contract_changed).length;
          if (await page.locator('.impact:visible').count() !== expected) throw Error('changed-only filter mismatch');
          await page.locator('#impact-filter').selectOption('telecom');
          if (await page.locator('.impact:visible').count() !== data.policy_review.summary.telecom_views) throw Error('telecom filter mismatch');
          await page.locator('#impact-filter').selectOption('all');
          if (await page.locator('.impact:visible').count() !== data.planned_case_ids.length) throw Error('all filter mismatch');
          await page.locator('#impact-filter').selectOption('changed');
        }
        await page.screenshot({ path: path.join(output, 'index-desktop.png'), fullPage: !data.policy_review });
        await page.setViewportSize({ width: 390, height: 844 });
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
        await page.screenshot({ path: path.join(output, 'index-mobile.png'), fullPage: !data.policy_review });
        if (overflow) throw Error('mobile index horizontal overflow');
        await page.setViewportSize({ width: 1440, height: 1000 });
      }
    }
    if (new Set(ids).size !== data.planned_case_ids.length || ids.length !== data.planned_case_ids.length) throw Error('planned membership mismatch');
    const batches = fs.readdirSync(review).filter(x => /^batch-\d+\.html$/.test(x)).sort();
    await page.goto(pathToFileURL(path.join(review, batches[0])).href);
    await page.screenshot({ path: path.join(output, 'batch-first.png') });
    const templates = JSON.parse(await page.locator('#decisions').inputValue());
    if (templates.some(x => x.decision !== null || x.reviewer_id !== null || x.timestamp !== null)) throw Error('prefilled Human approval');
    const one = { ...templates[0], decision: 'UNSURE', comment: 'SYNTHETIC_BROWSER_DOWNLOAD_ONLY_NOT_HUMAN', source_record: 'SYNTHETIC_BROWSER_FIXTURE_NOT_IMPORTED' };
    await page.locator('#decisions').fill(JSON.stringify([one]));
    const pending = page.waitForEvent('download');
    await page.locator('#download').click();
    const download = await pending;
    await download.saveAs(path.join(output, 'SYNTHETIC-download-only.json'));
    const downloaded = JSON.parse(fs.readFileSync(path.join(output, 'SYNTHETIC-download-only.json'), 'utf8'));
    if (JSON.stringify(downloaded) !== JSON.stringify([one])) throw Error('download changed identity');
    if (external !== 0) throw Error('external request attempted');
    const result = { status: 'PASS', cases: ids.length, batches: batches.length, local_links: links, external_requests: external, source_and_candidate_display: true, editable_download: true, actual_human_decisions: 0, imported_actual_decisions: 0 };
    fs.writeFileSync(path.join(output, 'verification.json'), JSON.stringify(result, null, 2));
    console.log(JSON.stringify(result));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
