/* Verify actual review identity, readability and extracted relative links. */
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { createRequire } = require('node:module');
const { pathToFileURL, fileURLToPath } = require('node:url');
const requireWeb = createRequire(path.join(process.cwd(), 'apps/web/package.json'));
const { chromium } = requireWeb('@playwright/test');
const [reviewArg, outputArg] = process.argv.slice(2);
const review = path.resolve(reviewArg);
const output = path.resolve(outputArg);
const allowed = path.join(process.cwd(), '.runtime/evaluation/retrieval-20261016') + path.sep;
if (!review.startsWith(allowed) || !output.startsWith(allowed) || fs.existsSync(output)) throw Error('fresh local review paths required');
fs.mkdirSync(output, { recursive: true });
(async () => {
  const data = JSON.parse(fs.readFileSync(path.join(review, 'review.json'), 'utf8'));
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  let external = 0;
  await page.route(/^https?:/, route => { external += 1; return route.abort(); });
  try {
    await page.goto(pathToFileURL(path.join(review, 'review.html')).href, { timeout: 120000 });
    const links = await page.locator('a').evaluateAll(nodes => nodes.map(n => n.getAttribute('href')));
    for (const href of links) {
      const link = new URL(href, pathToFileURL(path.join(review, 'review.html')));
      assert.equal(link.protocol, 'file:');
      const target = fileURLToPath(link);
      assert(target.startsWith(review + path.sep) && fs.existsSync(target));
    }
    assert.equal(await page.locator('details[id]').count(), 33);
    for (const row of data.actual_baseline) {
      const card = page.locator('#' + row.input.case_id);
      await card.locator('summary').click();
      const actual = await card.locator('pre').innerText();
      assert(actual.includes(row.input.model_input.question), row.input.case_id + ': original question');
      assert(actual.includes(row.status));
      if (row.pack) assert(actual.includes(row.pack.prompt_json));
      await card.locator('summary').click();
    }
    const bound = await page.locator('body > details').last().locator('pre').textContent();
    assert.deepStrictEqual(JSON.parse(bound), data);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: path.join(output, 'desktop.png') });
    await page.setViewportSize({ width: 430, height: 900 });
    await page.screenshot({ path: path.join(output, 'mobile.png') });
    assert.equal(external, 0);
    fs.writeFileSync(path.join(output, 'verification.json'), JSON.stringify({ cases: 33, links: links.length, fullStructuredIdentity: true, questionsAndActualPacksReadable: true, external, pass: true }));
    console.log('33 actual case cards, full receipt and portable links PASS');
  } finally { await browser.close(); }
})().catch(error => { fs.writeFileSync(path.join(output, 'failure.txt'), String(error.stack)); process.exitCode = 1; });
