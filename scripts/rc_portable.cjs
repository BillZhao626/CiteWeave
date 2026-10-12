// Validate rendered receipt links and downloads in each independently located package.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {chromium, expect} = require(process.cwd()+'/apps/web/node_modules/@playwright/test');
(async()=>{
 const base=process.argv[2], output=process.argv[3];
 const browser=await chromium.launch({headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}), errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 try {
  await page.goto(base+'/owner-review.html');
  await expect(page.getByRole('heading',{name:'完整执行审核',exact:true})).toBeVisible();
  const links=await page.locator('a').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')));
  let checked=0;
  for(const link of [...new Set(links)]) {
   if(link.startsWith('#')) {if(!await page.locator('[id="'+link.slice(1)+'"]').count())throw new Error('missing_anchor');continue;}
   if(/^(?:https?:|file:|[A-Za-z]:)/.test(link)||link.startsWith('/'))throw new Error('nonportable_link');
   const response=await page.request.head(base+'/'+link);
   if(!response.ok())throw new Error('receipt_link_failed:'+link);checked++;
  }
  const manifest=await(await page.request.get(base+'/review-manifest.json')).json();
  const data=await(await page.request.get(base+'/review-data.json')).json();
  if(data.tasks.length!==6||data.summary.human_labels!==0)throw new Error('denominator_or_human_changed');
  for(const t of data.tasks)await expect(page.locator('[data-task-key="'+t.key+'"] > h2')).toHaveText(t.key);
  const downloaded=await(await page.request.get(base+'/OWNER_REVIEW_FULL_TEXT.md')).body();
  if(crypto.createHash('sha256').update(downloaded).digest('hex')!==manifest.files['OWNER_REVIEW_FULL_TEXT.md'].sha256)throw new Error('markdown_download_hash');
  if(!downloaded.toString('utf8').includes('rc/repair-two-source'))throw new Error('markdown_content_missing');
  if(errors.length)throw new Error('browser_errors');
  await page.screenshot({path:path.join(output,'portable-review.png'),fullPage:false});
  fs.writeFileSync(path.join(output,'browser-verification.json'),JSON.stringify({passed:true,planned_tasks:6,checked_links:checked,page_errors:errors,markdown_sha256:crypto.createHash('sha256').update(downloaded).digest('hex'),manifest},null,2));
 }finally{await browser.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1;});
