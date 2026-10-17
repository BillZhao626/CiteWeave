const assert = require('node:assert/strict');
const {test} = require('node:test');
const {parseCSV, validateRows, toCSV} = require('../scripts/review_delta.js');

const original = {receipt_sha256:'receipt', position_id:'position', case_id:'case',
  execution_sha256:'execution', answer_sha256:'answer', gold_sha256:'gold',
  item_kind:'aspect', item_id:'required-1', ai_status:'PARTIAL',
  ai_reason:'实际遗漏条件，引用不能支持全部结论。', decision:'', custom_status:'',
  comment:'', reviewer_id:'', reviewed_at:'', key:'key-1'};
const data = {receipt_sha256:'receipt', rows:[original]};

test('CSV roundtrip preserves Chinese, quoted commas and multiline review without inventing identity', () => {
  const row = {...original, decision:'custom', custom_status:'UNSURE', comment:'条件,仍待审\n原文含"引号"'};
  const parsed = parseCSV(toCSV([row]));
  const result = validateRows(data, parsed);
  assert.equal(result['key-1'].comment, row.comment);
  assert.equal(result['key-1'].reviewer_id, '');
  assert.equal(result['key-1'].reviewed_at, '');
  assert.equal(original.decision, '');
});

test('cross-version and modified AI suggestions cannot be imported', () => {
  for (const field of ['receipt_sha256','position_id','case_id','execution_sha256',
    'answer_sha256','gold_sha256','item_kind','item_id','ai_status','ai_reason']) {
    assert.throws(() => validateRows(data, [{...original, [field]:'different'}]));
  }
});

test('duplicate, missing and invalid review units are rejected atomically', () => {
  assert.throws(() => validateRows(data, []));
  assert.throws(() => validateRows(data, [original, original]));
  assert.throws(() => validateRows(data, [{...original, decision:'custom'}]));
  assert.throws(() => validateRows(data, [{...original, decision:'PASS'}]));
  assert.throws(() => validateRows(data, [{...original, comment:{}}]));
  const two = {rows:[original, {...original, item_id:'required-2', key:'key-2'}]};
  assert.throws(() => validateRows(two, [original, original]), /重复/);
});

test('malformed CSV never becomes an incomplete review', () => {
  assert.throws(() => parseCSV('"unclosed'));
  assert.throws(() => parseCSV('a,a\n1,2'));
  assert.throws(() => parseCSV(toCSV([original]).replace('"receipt","position"', '"receipt"bad,"position"')));
});

test('claim roles and Gold choices retain distinct meanings instead of becoming PASS', () => {
  for (const [kind,status] of [['claim_role','CRITICAL'], ['gold_candidate','APPROVE']]) {
    const row={...original,item_kind:kind,decision:'custom',custom_status:status};
    const result=validateRows({rows:[{...original,item_kind:kind}]},parseCSV(toCSV([row])));
    assert.equal(result['key-1'].custom_status,status);
    assert.throws(()=>validateRows({rows:[{...original,item_kind:kind}]},[{...row,custom_status:'PASS'}]));
  }
});
