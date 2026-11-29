/** Source lookup and merging, independent of browser controls and presentation. */
(function (root) {
  'use strict';
  const math = root.AtlasMath || require('./math.js');
  const maxParameter = 512;
  const imports = { litsyn: true, brouwer: true, grassl: true, literature: true };
  const factorSources = { L: 1, B: 2, G: 4, T: 8, P: 16 };
  const constructionRules = { gilbert: 'Gilbert bound', puncturing: 'Puncturing', shortening: 'Shortening',
    padding: 'Zero padding', 'distance-weakening': 'Distance weakening', 'direct-sum': 'Direct sum',
    plotkin: 'Plotkin (u, u + v) construction', 'rank-one': 'Rank-one tensor product', concatenation: 'Concatenated product',
    'nonbinary-concatenation': 'Concatenation with a nonbinary outer code', juxtaposition: 'Juxtaposition',
    'construction-x': 'Construction X on nested BCH codes' };

  function grasslEnabled(settings) {
    return settings.grassl ?? (settings.literature !== false);
  }

  function familyEnabled(group, settings) {
    return settings.theorems && (!group.includes('L') || settings.litsyn)
      && (!group.includes('G') || grasslEnabled(settings));
  }

  function beforeLength(records, n) {
    let first = 0, end = records.length;
    while (first < end) {
      const mid = Math.floor((first + end) / 2);
      if (records[mid].n < n) first = mid + 1;
      else end = mid;
    }
    return records[first - 1];
  }

  function createUpperClosure(directUpper) {
    const rows = [];
    const tighter = (candidate, current) => candidate && (!current || candidate.upper < current.upper);
    return (n, d) => {
      const index = (d - 1) / 2;
      while (rows.length <= index) {
        const distance = 2 * rows.length + 1;
        const previous = rows.at(-1);
        const row = [];
        for (let length = 0; length <= maxParameter; length++) {
          const upper = directUpper(length, distance);
          const direct = upper == null ? null : { upper, parent: { n: length, d: distance, upper } };
          const punctured = previous?.[length - 2];
          row.push(tighter(punctured, direct) ? punctured : direct);
        }
        // Zero padding carries upper bounds to shorter lengths. Shortening
        // carries them to longer lengths, with a factor of two per coordinate.
        for (let length = maxParameter - 1; length >= 0; length--) {
          if (tighter(row[length + 1], row[length])) row[length] = row[length + 1];
        }
        for (let length = 1; length <= maxParameter; length++) {
          const shorter = row[length - 1];
          if (!shorter) continue;
          // The even-distance representative has length length + 1.
          // At odd length, 2U words with U odd would force odd total weight.
          const correction = length % 2 === 0 ? shorter.upper % 2n : 0n;
          const upper = (shorter.upper << 1n) - correction;
          if (!row[length] || upper < row[length].upper) row[length] = { upper, parent: shorter.parent };
        }
        rows.push(row);
      }
      return rows[index][n];
    };
  }

  function createEngine(data) {
    const excluded = new Set(data.editorial_exclusions.map(row => row.claim_id));
    const eligible = data.litsyn.filter(row => !excluded.has(row.id));
    const litsyn = new Map(eligible.map(row => [`${row.n},${row.d}`, row]));
    const brouwer = new Map(data.brouwer.map(row => [`${row.n},${row.d}`, row]));
    const grassl = new Map((data.grassl || []).map(row => [`${row.n},${row.d}`, row]));
    const products = new Map();
    const constructions = new Map();
    const constructionRows = (data.constructions || []).map(([n, d, value, method, originN, originD, parents, dependencies, outer], id) => {
      const key = `${n},${d}`;
      const candidate = { id, key, lower: BigInt(value), method, originN, originD, parents, dependencies, outer };
      if (!constructions.has(key)) constructions.set(key, []);
      constructions.get(key).push(candidate);
      return candidate;
    });
    for (const candidates of constructions.values()) {
      candidates.sort((a, b) => a.lower > b.lower ? -1 : a.lower < b.lower ? 1 : 0);
    }
    const constructionSupport = new Map();

    function hasConstructionSupport(candidate, settings, mask) {
      if (!constructionSupport.has(mask)) {
        constructionSupport.set(mask, { checked: new Uint8Array(constructionRows.length), base: new Map() });
      }
      const { checked, base } = constructionSupport.get(mask);
      if (checked[candidate.id]) return checked[candidate.id] === 1;
      const supported = (candidate.method !== 'gilbert' || settings.theorems)
        && candidate.parents.every(([n, d, value], index) => {
          const pair = math.oddPartner(n, d), key = `${pair.n},${pair.d}`;
          const size = BigInt(value);
          const parent = constructionRows[candidate.dependencies?.[index]];
          if (parent && parent.id < candidate.id && parent.key === key && parent.lower >= size
              && hasConstructionSupport(parent, settings, mask)) return true;
          if (!base.has(key)) base.set(key, calculate(n, d, settings, false).L);
          if (base.get(key) >= size) return true;
          return constructions.get(key)?.some(alternative => alternative !== parent
            && alternative.id < candidate.id && alternative.lower >= size
            && hasConstructionSupport(alternative, settings, mask));
        });
      checked[candidate.id] = supported ? 1 : 2;
      return supported;
    }
    const factorList = data.product_factors || [];
    function sourceMask(trace) {
      if (Number.isInteger(trace)) return factorSources[factorList[trace].source];
      if (typeof trace === 'string') return 0;
      return trace.reduce((mask, part) => mask | sourceMask(part), 0);
    }
    function resolveTrace(trace) {
      if (Number.isInteger(trace)) return factorList[trace];
      return typeof trace === 'string' ? trace : trace.map(resolveTrace);
    }
    const indexWitness = ([value, trace, kind]) => ({ value, trace, kind, sources: sourceMask(trace) });
    const compactWitnesses = data.product_witnesses?.map(indexWitness);
    for (const row of data.products || []) {
      const [n, d] = row;
      const key = `${n},${d}`;
      if (!products.has(key)) products.set(key, []);
      products.get(key).push(compactWitnesses ? compactWitnesses[row[2]] : indexWitness(row.slice(2)));
    }
    const byDistance = new Map();
    for (const row of eligible) {
      if (!byDistance.has(row.d)) byDistance.set(row.d, []);
      byDistance.get(row.d).push(row);
    }
    for (const rows of byDistance.values()) rows.sort((a, b) => a.n - b.n);
    const johnsonRefinements = new Map((data.johnson_refinements || [])
      .map(([n, d, , b, q]) => [`${n},${d}`, [BigInt(b), BigInt(q)]]));
    const calculator = math.createCalculator(johnsonRefinements);
    const literature = new Map();
    const families = new Map();
    const literatureUppers = new Map();
    const paddingLengths = new Map(), paddingCache = new Map();
    function rememberLength(n, d) {
      const pair = math.oddPartner(n, d);
      if (!paddingLengths.has(pair.d)) paddingLengths.set(pair.d, new Set());
      paddingLengths.get(pair.d).add(pair.n);
    }
    for (const row of eligible) rememberLength(row.n, row.d);
    for (const row of data.brouwer) rememberLength(row.n, row.d);
    for (const row of grassl.values()) rememberLength(row.n, row.d);
    for (const row of data.literature_claims || []) {
      if (row.active === false) continue;
      const pair = math.oddPartner(row.n, row.d), key = `${pair.n},${pair.d}`;
      if (!literature.has(key)) literature.set(key, []);
      literature.get(key).push(row);
      if (row.lower != null) rememberLength(row.n, row.d);
      if (row.upper != null) {
        const upper = BigInt(row.upper);
        if (!literatureUppers.has(key) || upper < literatureUppers.get(key)) literatureUppers.set(key, upper);
      }
    }
    const familyRules = { derksen: 'Derksen’s Bₕ-sequence construction', hadamard: 'Hadamard code',
      'conference-matrix': 'Conference-matrix code', 'binary-bch': 'Binary BCH code',
      kerdock: 'Kerdock code', 'delsarte-goethals': 'Delsarte–Goethals code',
      'shared-message': 'Shared-message concatenation', 'generalized-concatenation': 'Generalized concatenation',
      varshamov: 'Varshamov bound' };
    for (const [n, d, lower, method, witness] of data.lower_families || []) {
      const key = `${n},${d}`;
      const sources = new Set(witness.factors?.map(factor => factor[3]));
      const group = `F${sources.has('L') ? 'L' : ''}${sources.has('G') ? 'G' : ''}`;
      if (!families.has(key)) families.set(key, []);
      families.get(key).push({ source: 'F', group, lower: BigInt(lower), upper: null, method, witness,
        originN: witness.length, originD: witness.distance, rule: familyRules[method] });
      rememberLength(n, d);
    }

    const upperCertificates = new Map((data.upper_certificates || []).map(([n, d, upper, constant, terms, caps]) => {
      const pair = math.oddPartner(n, d);
      let rule = 'Delsarte linear programming bound';
      const refinement = typeof constant === 'object'
        ? constant : { kind: 'delsarte', constant, terms, ...(caps ? { caps } : {}) };
      if (refinement.kind === 'schrijver') {
        rule = 'Schrijver semidefinite bound';
      } else if (refinement.kind === 'strengthened-lp') {
        const methods = [];
        if (refinement.excluded.length) methods.push('Best');
        if (refinement.mel.length) methods.push('Mounits–Etzion–Litsyn');
        rule = `Delsarte LP with ${methods.join(' and ')} inequalities`;
      } else if (caps) {
        rule += ' with constant-weight constraints';
      }
      return [`${pair.n},${pair.d}`, { source: 'T', lower: null, upper: BigInt(upper), rule,
        upperProof: { n, d, rule }, upperRefinement: refinement }];
    }));
    const upperFromTheorems = createUpperClosure((n, d) => {
      const elementary = calculator.elementaryUpper(n, d);
      const certified = upperCertificates.get(`${n},${d}`)?.upper;
      return certified != null && certified < elementary ? certified : elementary;
    });
    const upperFromBrouwer = createUpperClosure((n, d) => {
      const row = brouwer.get(`${n + 1},${d + 1}`);
      return row ? BigInt(row.upper) : null;
    });
    const upperFromLiterature = createUpperClosure((n, d) => literatureUppers.get(`${n},${d}`));

    function propagatedUpper(n, d, pair, settings, direct) {
      const candidates = [
        settings.brouwer && brouwer.size && upperFromBrouwer(pair.n, pair.d),
        settings.literature !== false && literatureUppers.size && upperFromLiterature(pair.n, pair.d),
        settings.theorems && upperFromTheorems(pair.n, pair.d),
      ];
      let best;
      for (const candidate of candidates) {
        if (candidate && (direct == null || candidate.upper < direct) && (!best || candidate.upper < best.upper)) best = candidate;
      }
      if (!best) return null;
      const { parent, upper } = best;
      // Pad before puncturing when needed, or shorten after puncturing.
      const puncture = pair.d - parent.d;
      const difference = pair.n - puncture - parent.n;
      const shorten = Math.max(difference, 0);
      const parityShortening = shorten > 0 && upper < (parent.upper << BigInt(shorten));
      return { source: 'U', rule: 'Upper-bound propagation', n, d, lower: null, upper,
        parent: parent.n === 0 ? { n: 1, d: 2, upper: parent.upper, zeroLength: true } : parent,
        puncture, shorten, pad: Math.max(-difference, 0), parity: d % 2 ? null : pair,
        ...(parityShortening ? { parityShortening: true } : {}) };
    }

    function directCandidates(n, d, settings) {
      const claims = [];
      const pair = math.oddPartner(n, d), key = `${pair.n},${pair.d}`;
      if (settings.litsyn && pair.n >= 1 && pair.d >= 3) {
        const row = litsyn.get(key) || (byDistance.get(pair.d) || []).find(item => item.n > pair.n);
        if (row) {
          const steps = row.n - pair.n, divisor = 2n ** BigInt(steps);
          const sourceBound = BigInt(row.lower);
          claims.push({ source: 'L', originN: row.n, originD: row.d,
            lower: (sourceBound + divisor - 1n) / divisor, upper: null,
            record: row, implied: steps > 0, steps, parity: d % 2 === 0, sourceBound });
        }
      }
      if (settings.brouwer) {
        const originN = d % 2 ? n + 1 : n, originD = d % 2 ? d + 1 : d;
        const row = brouwer.get(`${originN},${originD}`);
        if (row) claims.push({ source: 'B', originN, originD,
          lower: BigInt(row.lower), upper: BigInt(row.upper), record: row, parity: d % 2 === 1 });
      }
      if (settings.theorems) {
        claims.push(calculator.elementaryBound(n, d));
        const certificate = upperCertificates.get(key);
        if (certificate) {
          const proof = certificate.upperProof;
          const note = n === proof.n && d === proof.d ? '' : `Use A(${n},${d}) = A(${proof.n},${proof.d}) by the odd/even parity identity.`;
          claims.push({ ...certificate, originN: n, originD: d, note });
        }
        for (const family of families.get(key) || []) {
          if (familyEnabled(family.group, settings)) claims.push({ ...family, n, d });
        }
      }
      if (grasslEnabled(settings)) {
        const witness = grassl.get(key);
        if (witness) {
          const originN = witness.code_n, originD = pair.d + originN - pair.n;
          claims.push({ source: 'G', originN, originD, lower: 2n ** BigInt(witness.k), upper: null,
            record: witness, parity: n !== originN || d !== originD });
        }
      }
      if (settings.literature !== false) {
        for (const row of literature.get(key) || []) {
          claims.push({ source: 'P', originN: row.n, originD: row.d,
            lower: row.lower == null ? null : BigInt(row.lower),
            upper: row.upper == null ? null : BigInt(row.upper), record: row,
            parity: n !== row.n || d !== row.d });
        }
      }
      return claims;
    }

    function paddingIndex(d) {
      if (paddingCache.has(d)) return paddingCache.get(d);
      const index = { L: [], B: [], G: [], P: [], F: [], FL: [], FG: [], FLG: [] };
      const lengths = [...(paddingLengths.get(d) || [])].sort((a, b) => a - b);
      for (const n of lengths) {
        for (const claim of [...directCandidates(n, d, imports), ...(families.get(`${n},${d}`) || [])]) {
          // An archive claim shortened to an earlier length is covered by the
          // original row or by shortening directly to the requested length.
          if (claim.lower == null || claim.implied) continue;
          const records = index[claim.group || claim.source], best = records.at(-1);
          if (best?.lower > claim.lower) continue;
          if (best?.n === n && claim.lower === best.lower) best.claims.push(claim);
          else records.push({ n, lower: claim.lower, claims: [claim] });
        }
      }
      paddingCache.set(d, index);
      return index;
    }

    function calculate(n, d, settings = { litsyn: true, brouwer: true, literature: true, theorems: true }, derived = true) {
      const valid = Number.isInteger(n) && Number.isInteger(d) && n >= 1 && d >= 1
        && n <= maxParameter && d <= maxParameter;
      const cs = valid ? directCandidates(n, d, settings) : [];
      let L = null, U = null;
      for (const claim of cs) {
        if (claim.lower != null && (L == null || claim.lower > L)) L = claim.lower;
        if (claim.upper != null && (U == null || claim.upper < U)) U = claim.upper;
      }
      if (valid) {
        const pair = math.oddPartner(n, d), index = paddingIndex(pair.d);
        if (derived && U !== 1n) {
          const bound = propagatedUpper(n, d, pair, settings, U);
          if (bound) {
            U = bound.upper;
            cs.push(bound);
          }
        }
        const enabled = { L: settings.litsyn, B: settings.brouwer,
          G: grasslEnabled(settings), P: settings.literature !== false, T: settings.theorems };
        const padded = [];
        for (const [source, records] of Object.entries(index)) {
          if (!(source.startsWith('F') ? familyEnabled(source, settings) : enabled[source])) continue;
          const best = beforeLength(records, pair.n);
          if (best && (L == null || best.lower > L)) padded.push(best);
        }
        if (padded.length) {
          for (const candidate of padded) if (L == null || candidate.lower > L) L = candidate.lower;
          for (const { n: fromN, lower, claims } of padded) {
            if (lower !== L) continue;
            const padding = { fromN: fromN + d - pair.d, toN: n, d };
            for (const claim of claims) cs.push({ ...claim, n, d, upper: null, padding });
          }
        }
        const enabledFactors = (enabled.L ? factorSources.L : 0) | (enabled.B ? factorSources.B : 0)
          | (enabled.G ? factorSources.G : 0) | (enabled.T ? factorSources.T : 0);
        let product = null;
        for (const candidate of products.get(`${pair.n},${pair.d}`) || []) {
          if ((candidate.sources & enabledFactors) !== candidate.sources) continue;
          const lower = candidate.kind === 'tensor' ? 2n ** BigInt(candidate.value) : BigInt(candidate.value);
          if (L == null || lower > L) {
            product = candidate;
            L = lower;
          }
        }
        if (product) {
          cs.push({ source: 'X', n, d, lower: L, upper: null, kind: product.kind,
            k: product.kind === 'tensor' ? product.value : undefined, trace: resolveTrace(product.trace) });
        }
        if (derived) {
          const constructionMask = enabledFactors | (enabled.P ? factorSources.P : 0);
          for (const candidate of constructions.get(`${pair.n},${pair.d}`) || []) {
            if (L != null && candidate.lower <= L) break;
            if (!hasConstructionSupport(candidate, settings, constructionMask)) continue;
            L = candidate.lower;
            cs.push({ source: 'D', n, d, upper: null, rule: constructionRules[candidate.method], ...candidate });
            break;
          }
        }
      }
      const conflict = L != null && U != null && L > U;
      const status = conflict ? 'conflict' : L != null && U != null
        ? (L === U ? 'exact' : 'interval') : L != null ? 'lower' : U != null ? 'upper' : 'empty';
      return { n, d, cs, L, U, conflict, status };
    }

    return { calculate, calculator };
  }

  function claimsByStrength(result, strongest = true) {
    const claims = [];
    for (const claim of result.cs) {
      const lower = claim.lower != null && (claim.lower === result.L) === strongest ? claim.lower : null;
      const upper = claim.upper != null && (claim.upper === result.U) === strongest ? claim.upper : null;
      if (lower == null && upper == null) continue;
      claims.push(lower === claim.lower && upper === claim.upper ? claim : { ...claim, lower, upper });
    }
    return claims;
  }

  const api = { createEngine, claimsByStrength };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.AtlasBounds = api;
})(globalThis);
