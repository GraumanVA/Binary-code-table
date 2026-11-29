const test = require('node:test');
const assert = require('node:assert/strict');
const { mount } = require('./dom-helper.cjs');

test('the Preparata entries show exact integers once and credit the source', () => {
  const page = mount('#A-64-5');
  for (const [n, expected] of [[64, 33n << 47n], [256, 33n << 235n]]) {
    page.app.choose(n, 5);
    const markup = page.elements.get('detail').innerHTML;
    const [summary, sources] = markup.split('<div class="detail-content">');
    assert.match(summary, /<summary>Exact integers<\/summary>/);
    assert(summary.includes(expected.toLocaleString('en-US')));
    assert.doesNotMatch(sources, /Exact integers|Literature record|PAPER-GRAUMAN/);
    assert.match(sources, /Five-coordinate switching of Preparata codes/);
  }
});

test('filters apply during an invalid range draft, including CSV exports', async () => {
  const page = mount();
  page.elements.get('nEnd').value = '1';
  page.elements.get('nEnd').listeners.change();
  page.elements.get('brouwer').checked = false;
  page.elements.get('brouwer').listeners.change();
  assert.equal(page.app.state.brouwer, false);
  assert.equal(page.app.state.nEnd, 36);
  assert.equal(page.elements.get('nEnd').value, '1');
  assert.equal(page.app.engine.calculate(17, 3, page.app.state).L, 5312n);
  page.app.startExport();
  await page.app.getExport().promise;
  const csv = await page.downloads[0].blob.text();
  assert(!csv.includes('Brouwer 2026'));
  assert(csv.includes('"17","3","5312"'));
});

test('shared links restore filters, parity, ranges, selection and snapshot version', () => {
  const original = mount();
  original.elements.get('brouwer').checked = false;
  original.elements.get('nEnd').value = '200';
  original.elements.get('brouwer').listeners.change();
  original.app.choose(17, 3);
  const route = original.window.location.hash;
  assert(route.includes('brouwer=0'));
  assert(route.includes('v=snapshot-'));
  const reopened = mount(route);
  assert.deepEqual(reopened.app.state, original.app.state);
  assert.equal(reopened.elements.get('brouwer').checked, false);
  assert.equal(reopened.app.engine.calculate(17, 3, reopened.app.state).L, 5312n);
});

test('legacy links work and mismatched snapshot links produce a visible notice', () => {
  const legacy = mount('#A-18-4');
  assert.equal(legacy.app.state.n, 18);
  assert.equal(legacy.app.state.d, 4);
  assert.equal(legacy.app.state.parity, 'even');
  const mismatch = mount('#A-17-3?brouwer=0&v=older-snapshot');
  assert.equal(mismatch.elements.get('snapshotNotice').hidden, false);
  assert(mismatch.elements.get('snapshotNotice').textContent.includes('older-snapshot'));
});

test('the upper-bound derivation links to its parent with the same source filters', () => {
  const page = mount('#A-29-10?grassl=0');
  const strongest = page.elements.get('detail').innerHTML.split('<summary>Weaker source claims</summary>')[0];
  assert.match(strongest, /Upper-bound propagation/);
  assert.match(strongest, /A\(29,10\) ≤ 5,633/);
  assert.match(strongest, /A\(29,10\) = A\(28,9\) by the odd\/even parity identity/);
  assert.match(strongest, /first shortening step/);
  const link = strongest.match(/href="(#A-27-9\?[^"]+)"[^>]*>A\(27,9\)<\/a> ≤ 2,817/);
  assert(link);
  const parent = mount(link[1].replace(/&amp;/g, '&'));
  assert.equal(parent.app.state.grassl, false);
  assert.equal(parent.app.state.n, 27);
  assert.equal(parent.app.state.d, 9);
  assert.equal(parent.app.engine.calculate(27, 9, parent.app.state).U, 2817n);
});

test('parameter lookup opens the requested entry and adjusts the view', () => {
  const page = mount();
  const submit = () => page.elements.get('lookup').listeners.submit({ preventDefault() {} });
  assert(page.elements.get('matrixBody').innerHTML.includes('data-n="30" data-d="19"'));
  page.elements.get('lookupN').value = '513';
  page.elements.get('lookupD').value = '62';
  submit();
  assert.equal(page.app.state.detailOpen, false);
  assert.equal(page.elements.get('lookupNote').hidden, false);
  page.elements.get('lookupN').value = '220';
  submit();
  assert.equal(page.app.state.n, 220);
  assert.equal(page.app.state.d, 62);
  assert.equal(page.app.state.parity, 'even');
  assert.equal(page.elements.get('lookupNote').hidden, true);
  assert.match(page.window.location.hash, /^#A-220-62\?/);
});

test('Grassl can be filtered independently and old links preserve the original combined setting', () => {
  const legacy = mount('#A-30-19?literature=0');
  assert.equal(legacy.app.state.grassl, false);
  assert.equal(legacy.app.state.literature, false);
  legacy.elements.get('grassl').checked = true;
  legacy.elements.get('grassl').listeners.change();
  assert.equal(legacy.app.engine.calculate(30, 19, legacy.app.state).L, 4n);
  const restored = mount(legacy.window.location.hash);
  assert.equal(restored.app.state.grassl, true);
  assert.equal(restored.app.state.literature, false);
});

test('large ranges remain independent and virtual rows reach the end', () => {
  const page = mount();
  for (const [key, value] of [['nStart', 1], ['nEnd', 512], ['dStart', 1], ['dEnd', 512]]) {
    page.elements.get(key).value = value;
  }
  page.elements.get('nEnd').listeners.change();
  assert.equal(page.app.state.nEnd, 512);
  assert.equal(page.app.state.dEnd, 512);
  assert.equal(page.elements.get('matrix').attributes['aria-rowcount'], '513');
  page.app.renderGridRows(true, 512 * 43);
  assert(page.elements.get('matrixBody').innerHTML.includes('data-n="512"'));
  assert(page.elements.get('matrixBody').innerHTML.includes('data-d="511"'));
});

test('opening and closing a cell keeps the bottom of a tall virtual viewport populated', () => {
  const page = mount();
  const scroll = page.elements.get('matrixScroll');
  const matrix = page.elements.get('matrix');
  const rows = () => page.elements.get('matrixBody').innerHTML;
  Object.defineProperty(scroll, 'clientHeight', {
    get: () => rows() || matrix.innerHTML.includes('<tbody id="matrixBody"><tr class="spacer"') ? 1000 : 40,
  });
  page.elements.get('nEnd').value = '200';
  page.elements.get('nEnd').listeners.change();
  scroll.scrollTop = 30 * 43;
  page.app.renderGridRows();
  assert(rows().includes('data-n="63"'), 'bottom row is mounted before opening details');

  matrix.listeners.click({ target: { closest: () => ({ dataset: { n: '45', d: '3' } }) } });
  assert.equal(scroll.scrollTop, 30 * 43);
  assert.match(rows(), /data-n="45" data-d="3" class="cell [^"]+ selected"/);
  assert(rows().includes('data-n="63"'), 'bottom row is mounted with details open');

  page.elements.get('closeDetail').listeners.click();
  assert.equal(scroll.scrollTop, 30 * 43);
  assert(rows().includes('data-n="63"'), 'bottom row is mounted after closing details');
});

test('worker export uses a frozen snapshot, reports progress and can be cancelled', () => {
  let worker;
  class FakeWorker {
    constructor() { worker = this; }
    postMessage(message) { this.message = message; }
    terminate() { this.terminated = true; }
  }
  const page = mount('', { Worker: FakeWorker });
  page.app.startExport();
  assert.equal(page.elements.get('export').disabled, true);
  assert.equal(worker.message.settings.brouwer, true);
  page.elements.get('brouwer').checked = false;
  page.elements.get('brouwer').listeners.change();
  assert.equal(worker.message.settings.brouwer, true);
  worker.onmessage({ data: { type: 'progress', completed: 20, total: 133 } });
  assert.equal(Number(page.elements.get('exportProgress').value), 20);
  page.app.cancelExport();
  assert(worker.terminated);
  assert.equal(page.elements.get('export').disabled, false);
  worker.onmessage({ data: { type: 'complete', blob: new Blob(['stale']), rowCount: 1 } });
  assert.equal(page.downloads.length, 0);
});

test('fallback export cancellation yields without downloading a partial file', async () => {
  const page = mount();
  page.app.startExport();
  const job = page.app.getExport();
  page.app.cancelExport();
  await job.promise;
  assert.equal(page.downloads.length, 0);
  assert.equal(page.elements.get('exportStatus').textContent, 'Export cancelled.');
});

test('compact exact products and corrected authors remain in parameter details', () => {
  const page = mount();
  page.app.choose(70, 3);
  assert(page.elements.get('detail').innerHTML.includes('1,657,009 × 2<sup>43</sup>'));
  page.app.choose(200, 29);
  const details = page.elements.get('detail').innerHTML;
  const [strongest, weaker] = details.split('<summary>Weaker source claims</summary>');
  assert(!strongest.includes('Shekhunova, Bezzateev and Mironchikov (1989)'));
  assert(weaker.includes('Shekhunova, Bezzateev and Mironchikov (1989)'));
  assert(!page.elements.get('detail').innerHTML.includes('%\\bibitem'));
  page.elements.get('grassl').checked = false;
  page.elements.get('grassl').listeners.change();
  assert(page.elements.get('detail').innerHTML.split('<summary>Weaker source claims</summary>')[0]
    .includes('Shekhunova, Bezzateev and Mironchikov (1989)'));
});
