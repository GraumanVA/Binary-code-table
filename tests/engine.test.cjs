const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createEngine, claimsByStrength } = require('../src/bounds.js');
const { createCalculator, oddPartner } = require('../src/math.js');
const { createFormatters } = require('../src/format.js');
const data = JSON.parse(fs.readFileSync(path.join(__dirname, '../build/coding_bounds_seed.json'), 'utf8'));

test('a Delsarte certificate closes an interval and follows the theorem filter', () => {
  const engine = createEngine(data);
  const result = engine.calculate(29, 3);
  assert.equal(result.L, 16777216n);
  assert.equal(result.U, result.L);
  assert.equal(engine.calculate(30, 4).U, result.U);
  const claim = claimsByStrength(result).find(item => item.upperRefinement?.kind === 'delsarte');
  assert.match(createFormatters(data).displayClaim(claim), /binary Krawtchouk polynomial/);
  const filtered = engine.calculate(29, 3, { theorems: false });
  assert(!filtered.cs.some(item => item.upperRefinement?.kind === 'delsarte'));
});

test('strengthened LP and Schrijver certificates display with their sources', () => {
  const engine = createEngine(data);
  const format = createFormatters(data);
  for (const [n, d, upper, kind, explanation] of [
    [29, 6, 581825n, 'strengthened-lp', /exclude code sizes 581,827, 581,826/],
    [30, 8, 103109n, 'strengthened-lp', /large-distance inequalities/],
    [29, 14, 67n, 'schrijver', /rank-one tests of Schrijver/],
  ]) {
    const result = engine.calculate(n, d);
    assert(result.U <= upper);
    const source = claimsByStrength(result).find(claim => claim.upperRefinement?.kind === kind);
    assert.match(format.displayClaim(source), explanation);
    assert.equal(engine.calculate(n - 1, d - 1).U, result.U);
    assert(!engine.calculate(n, d, { theorems: false }).cs.some(claim => claim.upperRefinement?.kind === kind));
  }
});

test('long-code constructions and refinements reach the public bounds engine', () => {
  const engine = createEngine(data);
  const format = createFormatters(data);
  const kerdock = engine.calculate(256, 120);
  assert(kerdock.L >= 65536n && kerdock.U <= 69632n);
  const kerdockClaim = kerdock.cs.find(item => item.method === 'kerdock');
  assert.match(format.displayClaim(kerdockClaim), /size 2\^16/);
  assert(engine.calculate(511, 35).L >= 2n ** 367n);
  assert(engine.calculate(496, 184).L >= 2n ** 45n);
  assert(engine.calculate(320, 96).L >= 2n ** 46n);
  assert(engine.calculate(277, 113).L >= 2n ** 21n);
  assert(engine.calculate(512, 246).U <= 49607n);
  const johnson = engine.calculate(36, 4);
  assert(johnson.U <= 948239532n);
  const johnsonClaim = johnson.cs.find(item => item.upperRefinement?.constantWeightRecursions);
  assert.match(format.displayClaim(johnsonClaim), /Both Johnson shortening recursions/);
});

test('a shared-message witness respects its source filter even after padding', () => {
  const engine = createEngine({ litsyn: [], brouwer: [], editorial_exclusions: [], lower_families: [
    [5, 3, '4', 'shared-message', { length: 6, distance: 4, dimension: 2,
      factors: [[3, 2, 2, 'G', false], [3, 2, 2, 'T', false]], references: [] }],
  ] });
  for (const n of [5, 6]) {
    assert.equal(engine.calculate(n, 3, { theorems: true, grassl: true }).L, 4n);
    assert.equal(engine.calculate(n, 3, { theorems: true, grassl: false }).L, 2n);
  }
});

test('a mixed source claim keeps only its winning side and preserves other ties', () => {
  const shared = { source: 'P', originN: 17, originD: 3, lower: 6000n, upper: 6551n,
    record: { id: 'PAPER-TEST', lower_references: ['milshtein2026'], upper_references: ['tseng2023'] } };
  const first = { lower: 6144n, upper: null };
  const second = { lower: 6144n, upper: null };
  const result = { L: 6144n, U: 6551n, cs: [shared, first, second] };
  const strongest = claimsByStrength(result);
  assert.deepEqual(strongest, [{ ...shared, lower: null }, first, second]);
  assert.deepEqual(claimsByStrength(result, false), [{ ...shared, upper: null }]);
  const markup = createFormatters(data).displayClaim(strongest[0]);
  assert(!markup.includes('6,000') && !markup.includes('Lower bound'));
  assert(markup.includes('6,551') && markup.includes('Upper bound'));
});

test('all sourced distances and derived lengths are consistent and parity-equivalent', () => {
  const engine = createEngine(data);
  const exclusions = new Set(data.editorial_exclusions.map(row => row.claim_id));
  const sources = [...data.litsyn, ...data.brouwer, ...data.grassl, ...data.literature_claims]
    .filter(row => row.active !== false && !exclusions.has(row.id));
  const sourcedPairs = sources.map(row => oddPartner(row.n, row.d));
  for (const [n, d] of data.products) sourcedPairs.push({ n, d });
  for (const [n, d] of data.constructions) sourcedPairs.push({ n, d });
  function checkPair(n, d) {
    if (n === 0) {
      assert(!engine.calculate(1, 2).conflict);
      return;
    }
    const result = engine.calculate(n, d);
    assert(!result.conflict, `${n},${d}`);
    assert(result.cs.every(claim => !claim.record || !exclusions.has(claim.record.id)));
    if (n < 512) {
      const partner = engine.calculate(n + 1, d + 1);
      assert.equal(result.L, partner.L, `${n},${d} lower`);
      assert.equal(result.U, partner.U, `${n},${d} upper`);
    }
  }
  for (const d of new Set(sourcedPairs.map(row => row.d))) {
    for (let n = d; n <= 512; n++) checkPair(n, d);
  }
  for (const { n, d } of sourcedPairs) {
    if (n < d) checkPair(n, d);
  }
});

test('parity closure works with every combination of enabled sources', () => {
  const engine = createEngine(data);
  for (let mask = 0; mask < 8; mask++) {
    const settings = { litsyn: Boolean(mask & 1), brouwer: Boolean(mask & 2), theorems: Boolean(mask & 4) };
    for (const [n, d] of [[17, 3], [32, 19], [35, 21], [511, 29]]) {
      const a = engine.calculate(n, d, settings), b = engine.calculate(n + 1, d + 1, settings);
      assert.equal(a.L, b.L);
      assert.equal(a.U, b.U);
    }
  }
  const result = engine.calculate(32, 19);
  assert.equal(result.U, 4n);
  assert.deepEqual(result.cs.find(claim => claim.source === 'T').upperProof,
    { n: 33, d: 20, rule: 'Plotkin bound' });
});

test('upper propagation composes padding, puncturing and shortening and respects the source filter', () => {
  const engine = createEngine({ litsyn: [], brouwer: [], editorial_exclusions: [], literature_claims: [
    { n: 8, d: 3, upper: '20' },
    { n: 11, d: 5, upper: '100' },
    { n: 8, d: 3, upper: '19', active: false },
  ] });
  const cases = [
    [7, 3, 20n, 0, 0, 1],
    [9, 3, 40n, 0, 1, 0],
    [1, 5, 20n, 2, 0, 9],
    [10, 5, 20n, 2, 0, 0],
    [11, 5, 40n, 2, 1, 0],
    [12, 6, 40n, 2, 1, 0],
  ];
  for (const [n, d, expected, puncture, shorten, pad] of cases) {
    const result = engine.calculate(n, d, { literature: true });
    const claim = claimsByStrength(result).find(item => item.source === 'U');
    assert.equal(result.U, expected);
    assert.deepEqual(claim.parent, { n: 8, d: 3, upper: 20n });
    assert.deepEqual([claim.puncture, claim.shorten, claim.pad], [puncture, shorten, pad]);
    assert.deepEqual(claim.parity, d % 2 ? null : { n: n - 1, d: d - 1 });
    assert.equal(engine.calculate(n, d, { literature: false }).U, null);
  }
  assert.equal(engine.calculate(8, 3, { literature: true }).cs.some(claim => claim.source === 'U'), false);
});

test('an improving tensor product credits both factors and its parity derivation', () => {
  const productData = { ...data, constructions: [], lower_families: [] };
  const engine = createEngine(productData);
  const prior = createEngine({ ...productData, products: [] });
  const result = engine.calculate(512, 64);
  assert.equal(result.L, 2n ** 139n);
  assert(result.L > prior.calculate(512, 64).L);
  assert.equal(result.U, prior.calculate(512, 64).U);
  const claim = result.cs.find(item => item.source === 'X');
  assert.deepEqual(claim.trace.map(({ n, k, d }) => [n, k, d]), [[2, 1, 2], [256, 139, 32]]);
  const formatter = createFormatters(data);
  const details = formatter.displayClaim(claim);
  assert(details.includes('[2, 1, 2]'));
  assert(details.includes('[256, 139, 32]'));
  assert(details.includes('10.1109/TIT.1954.1057464'));
  const partner = engine.calculate(511, 63);
  assert.equal(partner.L, result.L);
  assert(formatter.displayClaim(partner.cs.find(item => item.source === 'X')).includes('Puncture one coordinate'));
  const withoutGrassl = engine.calculate(512, 64, { litsyn: true, grassl: false, theorems: true });
  assert(withoutGrassl.cs.filter(item => item.source === 'X')
    .every(item => item.trace.flat(Infinity).every(factor => factor.source !== 'G')));
  const tied = createEngine({ ...productData, literature_claims: [{ n: 512, d: 64, lower: String(result.L) }] });
  assert(!tied.calculate(512, 64).cs.some(item => item.source === 'X'));
});

test('the released table displays multi-factor and nonlinear construction witnesses', () => {
  const engine = createEngine({ ...data, constructions: [] });
  const formatter = createFormatters(data);
  const winner = (n, d) => engine.calculate(n, d).cs.find(claim => claim.source === 'X');
  const tripleProduct = createEngine({ ...data, grassl: [], litsyn: [], brouwer: [],
    product_factors: [{ n: 3, d: 2, k: 2, source: 'T' }],
    products: [[26, 7, 8, [0, 0, 0], 'tensor']] });
  const tensor = tripleProduct.calculate(27, 8).cs.find(claim => claim.source === 'X');
  assert.equal(tensor.lower, 256n);
  const details = formatter.displayClaim(tensor);
  assert.equal((details.match(/<li>/g) || []).length, 3);
  const concatenated = winner(67, 39);
  assert.equal(concatenated.kind, 'concatenation');
  assert.equal(concatenated.lower, 6n);
  assert.equal(concatenated.trace.flat(Infinity).filter(factor => typeof factor === 'object').length, 3);
  const nonlinearDetails = formatter.displayClaim(concatenated);
  assert(nonlinearDetails.includes('Outer code'));
  assert(nonlinearDetails.includes('(17, 6, 10)'));
  const factors = [{ n: 3, d: 2, size: '3', source: 'L' }, { n: 3, d: 2, size: '3', source: 'B' }];
  const rankOne = createEngine({ ...data, grassl: [], litsyn: [], brouwer: [], product_factors: factors,
    products: [[8, 3, '5', ['rank-one', 0, 1], 'rank-one']] });
  const rankClaim = rankOne.calculate(9, 4).cs.find(claim => claim.source === 'X');
  assert.equal(rankClaim.lower, 5n);
  assert(formatter.displayClaim(rankClaim).includes('Rank-one tensor product'));
});

test('standard constructions improve the table with reusable and filterable evidence', () => {
  const engine = createEngine(data);
  const prior = createEngine({ ...data, constructions: [] });
  const result = engine.calculate(32, 3);
  const claim = result.cs.find(item => item.source === 'D');
  assert.equal(result.L, 100663296n);
  assert.equal(prior.calculate(32, 3).L, 89128960n);
  assert.deepEqual(claim.parents, [[16, 2, '32768'], [16, 3, '3072']]);
  const markup = createFormatters(data).displayClaim(claim);
  assert(markup.includes('Plotkin (u, u + v) construction'));
  assert(markup.includes('#A-16-2') && markup.includes('#A-16-3'));
  assert.equal(engine.calculate(33, 4).L, result.L);
  assert(!engine.calculate(32, 3, { theorems: false, brouwer: false, litsyn: false, grassl: false })
    .cs.some(item => item.source === 'D'));
  for (const method of ['gilbert', 'puncturing', 'shortening', 'direct-sum', 'plotkin']) {
    assert(data.constructions.some(row => row[3] === method), `missing ${method}`);
  }
});

test('Grassl supports the lower bound on both sides of parity and credits the construction', () => {
  const engine = createEngine(data);
  const baseline = createEngine({ ...data, grassl: [] });
  for (const [n, d, lower] of [[30, 19, 4n], [40, 13, 8192n], [256, 169, 4n]]) {
    for (const [length, distance] of [[n, d], [n + 1, d + 1]]) {
      const result = engine.calculate(length, distance);
      const previous = baseline.calculate(length, distance);
      assert.equal(result.L, lower);
      assert(result.L >= previous.L);
      assert(result.cs.some(claim => claim.source === 'G' && claim.lower === lower));
      assert.equal(result.U, previous.U);
    }
  }
  const disabled = { litsyn: true, brouwer: true, theorems: true, literature: false };
  assert.equal(engine.calculate(30, 19, disabled).L, baseline.calculate(30, 19, disabled).L);
  assert(!engine.calculate(30, 19, disabled).cs.some(claim => claim.source === 'G'));
  const witness = engine.calculate(31, 20).cs.find(claim => claim.source === 'G');
  const format = createFormatters(data);
  assert.equal(format.boundAttributions([witness], 'lower'), 'Cordaro and Wagner (1967)');
  const details = format.displayClaim(witness);
  assert(details.includes('[30, 2, 20]'));
  assert(details.includes('q=2&amp;n=30&amp;k=2'));
  assert(details.includes('10.1109/TIT.1967.1053987'));
  assert(details.includes('odd/even parity identity'));

  const kurz = engine.calculate(45, 19).cs.find(claim => claim.source === 'G');
  assert.equal(format.boundAttributions([kurz], 'lower'), 'Kurz (2021)');
  const kurzDetails = format.displayClaim(kurz);
  assert(kurzDetails.includes('https://doi.org/10.3934/amc.2020074'));
  assert(kurzDetails.includes('q=2&amp;n=45&amp;k=9'));
  assert(kurzDetails.includes('Puncturing the [46,9,20] code'));
});

test('zero padding repairs the archive gap and keeps its source and parity derivation', () => {
  const engine = createEngine(data);
  const archiveOnly = { litsyn: true, brouwer: false, grassl: false, literature: false, theorems: true };
  const before = engine.calculate(61, 25, archiveOnly);
  const result = engine.calculate(62, 25, archiveOnly);
  assert.equal(before.L, 4096n);
  assert.equal(result.L, before.L);
  const padded = result.cs.find(claim => claim.padding);
  assert.equal(padded.record.id, 'LIT-61-25');
  assert.equal(padded.upper, null);
  assert(result.cs.some(claim => claim.source === 'L' && !claim.padding));

  const partner = engine.calculate(63, 26, archiveOnly);
  assert.equal(partner.L, result.L);
  const format = createFormatters(data);
  const partnerClaim = partner.cs.find(claim => claim.padding);
  const markup = format.displayClaim(partnerClaim);
  assert(markup.includes('odd/even parity identity'));
  assert(markup.includes('Append one zero coordinate'));
  assert.deepEqual(format.referenceIds(partnerClaim, 'lower'), padded.record.refs);
});

test('the final Grassl length pads forward and source filters stay independent', () => {
  // A(257,31) is now set by Construction X, so use a distance where padding the Grassl code still wins.
  const engine = createEngine(data);
  const settings = { grassl: true, literature: false, theorems: true };
  const source = engine.calculate(256, 29, settings);
  const result = engine.calculate(257, 29, settings);
  assert(source.L > 2n);
  assert(result.L >= source.L);
  const claim = result.cs.find(item => item.padding && item.source === 'G');
  assert(claim);
  assert.equal(claim.upper, null);
  assert.equal(engine.calculate(258, 30, settings).L, result.L);
  const withoutGrassl = engine.calculate(257, 29, { ...settings, grassl: false, literature: true });
  assert(withoutGrassl.L < result.L);
  assert(!withoutGrassl.cs.some(item => item.source === 'G'));
});

test('literature lower bounds pad forward while upper bounds propagate by shortening', () => {
  const row = { n: 18, d: 4, lower: '6144', upper: '6551' };
  const engine = createEngine({ ...data, literature_claims: [row] });
  const settings = { literature: true, grassl: false };
  const result = engine.calculate(19, 4, settings);
  assert.equal(result.L, 6144n);
  assert.equal(result.U, 13101n);
  const padded = result.cs.find(claim => claim.padding);
  assert.deepEqual(padded.padding, { fromN: 18, toN: 19, d: 4 });
  assert.equal(padded.upper, null);
  assert.equal(result.cs.find(claim => claim.source === 'U').shorten, 1);
  assert.equal(result.cs.find(claim => claim.source === 'U').parityShortening, true);
  assert.equal(engine.calculate(19, 4, { ...settings, literature: false }).L, null);
});

test('the published constructions include matrix and Derksen witnesses and derived parents', () => {
  const engine = createEngine(data);
  const format = createFormatters(data);
  assert.equal(engine.calculate(57, 31).L, 10n);
  assert.equal(engine.calculate(58, 31).L, 12n);
  assert.equal(engine.calculate(69, 35).L, 36n);
  const hadamard = engine.calculate(67, 33);
  assert.equal(hadamard.L, 136n);
  assert.match(format.displayClaim(hadamard.cs.find(claim => claim.method === 'hadamard')), /Paley type 1 over GF\(67\)/);
  const derksen = engine.calculate(160, 13).cs.find(claim => claim.method === 'derksen');
  assert.equal(derksen.lower, 11639346923727235585915519909929073n);
  assert.match(format.displayClaim(derksen), /syndrome class/);
  assert.equal(engine.calculate(160, 13, { theorems: false }).cs.some(claim => claim.source === 'F'), false);
});

test('exact arithmetic retains Johnson, perfect-code and boundary results', () => {
  const math = createCalculator();
  assert.equal(math.johnsonBound(13, 5).upper, 77n);
  assert.equal(math.johnsonBound(29, 5).upper, 1230101n);
  assert.equal(math.johnsonBound(30, 6).upper, 1230101n);
  assert.equal(math.elementaryBound(512, 1).upper, 2n ** 512n);
  assert.equal(math.elementaryBound(1, 2).upper, 1n);
  assert.equal(math.elementaryBound(1, 2).lower, 1n);
  assert.equal(math.elementaryBound(512, 511).upper, math.elementaryBound(513, 512).upper);
  for (const [n, d, value] of [[7, 3, 16n], [15, 3, 2048n], [23, 7, 4096n], [24, 8, 4096n]]) {
    assert.equal(math.elementaryBound(n, d).upper, value);
  }
  assert.equal(createEngine(data).calculate(17, 3).U, 6551n);
  assert.equal(math.elementaryUpper(28, 3), 8923611n);
  assert.equal(math.elementaryUpper(33, 3), 252641280n);
  assert.equal(math.elementaryUpper(36, 13), 15084n);
});

test('original products and shortening use exact representations', () => {
  const format = createFormatters(data);
  for (const row of data.litsyn) {
    const claim = { source: 'L', record: row, lower: BigInt(row.lower), steps: 0 };
    const power = format.powerForm(claim.lower, [claim]);
    assert.equal(String(power.N), row.N);
    assert.equal(power.k, row.k);
    assert.equal(power.N * 2n ** BigInt(power.k), claim.lower);
  }
  const rounded = { source: 'L', record: { N: '83', k: 6 }, lower: 21n, steps: 8 };
  assert.equal(format.powerForm(21n, [rounded]), null);
  assert.equal(format.authorLabel('shek89'), 'Shekhunova, Bezzateev and Mironchikov (1989)');
});

test('juxtaposition, Construction X and Varshamov witnesses reach the engine', () => {
  const engine = createEngine(data);
  const format = createFormatters(data);
  const plotkin = engine.calculate(56, 33);
  assert.equal(plotkin.L, 6n);
  assert.equal(plotkin.U, 6n);
  const juxtaposition = plotkin.cs.find(item => item.method === 'juxtaposition');
  assert.match(format.displayClaim(juxtaposition), /place their words side by side/);
  const x = engine.calculate(276, 41);
  assert(x.L >= 2n ** 130n);
  const xClaim = x.cs.find(item => item.method === 'construction-x');
  assert.match(format.displayClaim(xClaim), /cosets of C₂ in C₁/);
  const varshamov = engine.calculate(300, 61);
  assert(varshamov.L >= 2n ** 89n);
  const vClaim = varshamov.cs.find(item => item.method === 'varshamov');
  assert.match(format.displayClaim(vClaim), /parity-check matrix/);
});

test('constant-weight Delsarte certificates are shown with their caps', () => {
  const engine = createEngine(data);
  const format = createFormatters(data);
  const cell = data.upper_certificates.find(row => row.length === 6);
  assert(cell);
  const result = engine.calculate(cell[0] - 1, cell[1] - 1);
  const claim = result.cs.find(item => item.upperRefinement?.caps);
  assert(claim);
  assert.match(format.displayClaim(claim), /constant-weight code/);
});
