// Private review readability and byte-bound identity, original and extracted alike.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { pathToFileURL, fileURLToPath } = require('node:url');
const { chromium } = require('../apps/web/node_modules/@playwright/test');
(async () => {
  const review = path.resolve(process.argv[2]), output = path.resolve(process.argv[3]);
  const allowed = path.resolve(process.env.CW_E2E_RUN_ROOT || path.join(process.cwd(), '.runtime/evaluation/real-e2e-20261016')) + path.sep;
  assert(allowed.startsWith(path.join(process.cwd(), '.runtime/evaluation') + path.sep));
  assert(review.startsWith(allowed) && output.startsWith(allowed) && !fs.existsSync(output));
  fs.mkdirSync(output, { recursive: true });
  const sharedPath=path.join(review,'shared-receipt.json'), recordsPath=path.join(review,'records');
  const recordFiles=fs.existsSync(sharedPath)&&fs.existsSync(recordsPath)
    ? fs.readdirSync(recordsPath).filter(n=>/^r\d{4}\.json$/.test(n)).sort().map(n=>path.join(recordsPath,n))
    : null;
  const data=recordFiles
    ? {...JSON.parse(fs.readFileSync(sharedPath,'utf8')),records:recordFiles.map(recordFile=>({recordFile}))}
    : JSON.parse(fs.readFileSync(path.join(review,'review.json'),'utf8'));
  const browser = await chromium.launch({ headless:true });
  const page = await browser.newPage({ viewport:{width:1440,height:1000} });
  let external=0;
  await page.route(/^https?:/, route => { external++; return route.abort(); });
  try {
    await page.goto(pathToFileURL(path.join(review,'review.html')).href,{timeout:120000});
    assert.equal(await page.locator('article').count(),data.records.length);
    const links=await page.locator('a').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')));
    for (const href of links) {
      const u=new URL(href,pathToFileURL(path.join(review,'review.html')));
      assert.equal(u.protocol,'file:');
      const target=fileURLToPath(u);
      assert(target.startsWith(review+path.sep) && fs.existsSync(target));
    }
    const releaseDelta=['release-quality-human-review-delta-1','release-quality-human-review-delta-2'].includes(data.revision);
    // Read every complete record, one at a time. Large reviews must not require
    // keeping all raw traces in V8 merely to verify each actual browser card.
    for (const [index,slot] of data.records.entries()) {
      const record=recordFiles ? JSON.parse(fs.readFileSync(slot.recordFile,'utf8')) : slot;
      if(recordFiles) slot.actual={status:record.actual.status};
      const r=record.actual, card=page.locator(releaseDelta?'#r'+(index+1):'#'+r.arm+'-'+r.case_id);
      assert.equal(await card.locator('.question').textContent(),r.input.model_input.question);
      const answer=typeof r.actual_answer==='object' && r.actual_answer ? r.actual_answer.text : r.actual_answer;
      if (answer) assert.equal(await card.locator('.answer').textContent(),answer);
      else if (record.actual_rejected_raw_final) assert.equal(await card.locator('.answer').textContent(),'[REJECTED RAW MODEL FINAL — NOT ACCEPTED]\n'+record.actual_rejected_raw_final);
      let view;
      if(releaseDelta && await card.locator('.actual-context.lazy-section').count()) {
        const href=await card.locator('.actual-context .detail-link').getAttribute('href');
        const contextPage=await browser.newPage();
        try {
          await contextPage.goto(pathToFileURL(path.join(review,href)).href,{timeout:120000});
          view=JSON.parse(await contextPage.locator('#full-value').textContent());
        } finally {await contextPage.close();}
      } else view=JSON.parse(await card.locator(releaseDelta?'pre.actual-context':'.actual-context').textContent());
      assert.deepStrictEqual(view.actual_sent_requests,record.actual_sent_requests);
      assert.deepStrictEqual(view.actual_judge_requests,record.actual_judge_requests);
      assert.deepStrictEqual(view.previous_sent_requests,record.previous_sent_requests||[]);
      const traces=row=>({native_agent_trace:row.view?row.view.trace:null,turns:(row.turns||[]).map(t=>({task_id:t.task_id,provider:t.provider,component_traces:t.component_traces,context_budget:t.context_budget,metadata:t.metadata,operational:t.readback.operational||null,reliability_events:t.readback.reliability_events}))});
      assert.deepStrictEqual(view.actual_traces,traces(r));
      if(record.previous_execution) assert.deepStrictEqual(view.previous_traces,traces(record.previous_execution));
      const ref=await card.locator('.record-link').getAttribute('href');
      assert.deepStrictEqual(JSON.parse(fs.readFileSync(path.join(review,ref),'utf8')),record);
    }
    const {records,...metadata}=data;
    assert.deepStrictEqual(JSON.parse(fs.readFileSync(path.join(review,'shared-receipt.json'),'utf8')),metadata);
    if(releaseDelta) {
      const {parseCSV,validateRows,toCSV}=require('./review_delta.js');
      const ui=JSON.parse(await page.locator('#review-data').textContent());
      const originalCSV=fs.readFileSync(path.join(review,'human-decisions.csv'),'utf8');
      assert.equal(Object.keys(validateRows(ui,parseCSV(originalCSV))).length,ui.rows.length);
      const filterStatus=data.records.some(r=>r.actual.status==='BLOCKED') ? 'BLOCKED' : data.records[0].actual.status;
      await page.locator('#status').selectOption(filterStatus);
      assert.equal(await page.locator('article:not(.hidden)').count(),data.records.filter(r=>r.actual.status===filterStatus).length);
      await page.locator('#status').selectOption('');
      await page.locator('.human').first().evaluate(e=>e.open=true);
      await page.locator('.decision').first().selectOption('agree');
      await page.locator('.comment').first().fill('AUTOMATED DRAFT CHECK ONLY; no Human submission');
      await page.locator('.comment').first().dispatchEvent('change');
      const downloadPromise=page.waitForEvent('download');
      await page.locator('#export-csv').click();
      const download=await downloadPromise;
      const exported=path.join(output,'automated-draft-not-human.csv');
      await download.saveAs(exported);
      const draftRows=parseCSV(fs.readFileSync(exported,'utf8'));
      assert.equal(draftRows[0].decision,'agree');
      assert(draftRows.every(r=>!r.reviewer_id&&!r.reviewed_at));
      await page.locator('#import').setInputFiles({name:'blank.csv',mimeType:'text/csv',buffer:Buffer.from(originalCSV)});
      await page.waitForFunction(()=>document.querySelector('.decision').value==='');
      await page.locator('#import').setInputFiles(exported);
      await page.waitForFunction(()=>document.querySelector('.decision').value==='agree');
      const bad=draftRows.map((r,i)=>i===0?{...r,answer_sha256:'wrong'}:r);
      await page.locator('#import').setInputFiles({name:'wrong-version.csv',mimeType:'text/csv',buffer:Buffer.from(toCSV(bad))});
      await page.waitForFunction(()=>document.getElementById('saved').textContent.startsWith('导入拒绝'));
      assert.equal(await page.locator('.decision').first().inputValue(),'agree');
      await page.locator('#import').setInputFiles({name:'blank.csv',mimeType:'text/csv',buffer:Buffer.from(originalCSV)});
      await page.waitForFunction(()=>document.querySelector('.decision').value==='');
      await page.locator('.human').first().evaluate(e=>e.open=false);
      const sample=page.locator('.actual-context.lazy-section').first();
      await sample.evaluate(e=>e.open=true);
      await page.waitForFunction(()=>document.querySelector('.actual-context iframe').getAttribute('src'));
      await sample.evaluate(e=>e.open=false);
    }
    await page.screenshot({path:path.join(output,'desktop.png')});
    await page.setViewportSize({width:430,height:900});
    await page.screenshot({path:path.join(output,'mobile.png')});
    assert.equal(external,0);
    fs.writeFileSync(path.join(output,'verification.json'),JSON.stringify({pass:true,cases:data.records.length,links:links.length,external,exactQuestions:true,exactActualAnswers:true,fullRecordIdentity:true}));
    console.log('Actual answers, full denominator, cross-format receipt and relative links PASS');
  } finally { await browser.close(); }
})().catch(e=>{ console.error(e.message); process.exitCode=1; });
