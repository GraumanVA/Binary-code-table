/** Exact/compact numbers, author credits and source-claim presentation. */
(function (root) {
  'use strict';

  function createFormatters(data) {
    const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    const esc = value => String(value).replace(/[&<>"']/g, char => entities[char]);
    const comma = value => String(value).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    const exactVal = value => value == null ? '—' : comma(value);
    const productTitles = {
      tensor: 'Tensor product (Elias, 1954)',
      concatenation: 'Concatenated product',
      'rank-one': 'Rank-one tensor product',
    };

    function notation(value) {
      if (value == null) return '—';
      const digits = String(value);
      if (digits.length <= 11) return comma(digits);
      return `${digits[0]}.${digits.slice(1,3)}… × 10^${digits.length-1}`;
    }

    function referenceIds(claim, side) {
      if (claim.source === 'F' && side === 'lower') return claim.witness.references;
      if (claim.source === 'L') return claim.record.refs || [];
      if (claim.source === 'B') return data.bound_references[claim.record.id]?.[side] || [];
      if (claim.source === 'G' && side === 'lower') {
        return claim.record.references || [data.metadata.grassl.reference_id];
      }
      if (claim.source === 'P' && claim[side] != null) {
        return claim.record[`${side}_references`] ?? claim.record.references ?? [];
      }
      return [];
    }

    function authorLabel(key) {
      const reference = data.citation_metadata[key];
      if (!reference?.authors?.length) return '';
      const names = reference.authors;
      const authors = names.length > 3 ? names[0] + ' et al.'
        : names.length === 3 ? `${names[0]}, ${names[1]} and ${names[2]}` : names.join(' and ');
      return authors + (reference.year ? ` (${reference.year})` : '');
    }

    function elementaryLowerLabel(claim) {
      if (claim.originD > claim.originN) return 'Distance exceeds length';
      if (claim.originD === 1) return 'Full Hamming space';
      if (claim.originD === 2) return 'Binary parity code';
      return 'Two-word repetition code';
    }

    function boundAttributions(claims, side) {
      const labels = [];
      for (const claim of claims) {
        if (claim.source === 'T') {
          labels.push(side === 'lower' ? elementaryLowerLabel(claim) : claim.rule);
        } else if (claim.source === 'X') {
          labels.push(productTitles[claim.kind || 'tensor']);
        } else if (claim.source === 'D' || claim.source === 'F' || claim.source === 'U') {
          labels.push(claim.rule);
        } else {
          for (const key of referenceIds(claim, side)) {
            const label = authorLabel(key);
            if (label) labels.push(label);
          }
        }
      }
      return [...new Set(labels)].join(' / ')
        || (claims.length ? 'Original paper not identified' : 'Not imported');
    }

    function powerForm(value, claims = [], side = 'lower') {
      if (value == null || value <= 0n) return null;
      for (const claim of claims) {
        if (claim.source === 'L' && side === 'lower' && claim.lower === value) {
          const N = BigInt(claim.record.N), k = claim.record.k - (claim.steps || 0);
          if (k >= 0 && N * (2n ** BigInt(k)) === value) return { N, k };
        }
        if (claim.source === 'B' && claim[side] === value) {
          const parts = claim.record.raw.split('-');
          const raw = side === 'upper' ? (parts[1] || parts[0]) : parts[0];
          const match = raw.match(/^2\^(\d+)$/);
          if (match && 2n ** BigInt(match[1]) === value) return { N: 1n, k: Number(match[1]) };
        }
      }
      let N = value, k = 0;
      while (N > 1n && N % 2n === 0n) { N /= 2n; k++; }
      return value >= 1024n && k >= 4 && String(N).length <= 12 ? { N, k } : null;
    }

    function boundNumber(value, claims = [], side = 'lower') {
      if (value == null) return '—';
      const power = powerForm(value, claims, side);
      if (power) {
        if (power.k === 0) return esc(exactVal(power.N));
        const coefficient = power.N === 1n ? '' : esc(exactVal(power.N)) + ' × ';
        return `${coefficient}2<sup>${power.k}</sup>`;
      }
      const digits = String(value);
      return digits.length <= 11 ? esc(exactVal(value))
        : `≈ ${digits[0]}.${digits.slice(1,3)}… × 10<sup>${digits.length-1}</sup>`;
    }

    function exactIntegers(entries) {
      const values = entries.filter(([, value]) => value != null)
        .map(([label, value]) => `<p>${esc(label)}: ${esc(exactVal(value))}</p>`).join('');
      return `<details class="exact-values"><summary>Exact integers</summary>${values}</details>`;
    }

    function numberDetails(lower, upper, lowerValue, upperValue, lowerLabel = 'Lower bound') {
      return lower !== esc(exactVal(lowerValue)) || upper !== esc(exactVal(upperValue))
        ? exactIntegers([[lowerLabel, lowerValue], ['Upper bound', upperValue]]) : '';
    }

    function approximationNote(text) {
      return text.includes('≈')
        ? '<div class="claim-note">Approximate display; use Exact integers for the full bounds.</div>' : '';
    }

    function johnsonCalculation(claim) {
      if (!claim.johnson) return '';
      const j = claim.johnson;
      const relation = claim.originD % 2 === 0
        ? `Use A(${claim.originN},${claim.originD}) = A(${j.N},${j.D}). ` : '';
      return `<details class="claim-note">
        <summary>Johnson calculation and Hamming comparison</summary>
        <p>${esc(relation)}For N=${j.N}, D=${j.D}=2e+1, e=${j.e}: the nested-floor constant-weight
          bound gives A(N,D+1,D) ≤ B=${esc(exactVal(j.constantWeight))}.</p>
        <p>V = Σᵢ₌₀ᵉ C(N,i) = ${esc(exactVal(j.volume))}; q = ⌊N/(e+1)⌋ = ${j.q};
          Δ = C(N,e+1) − C(D,e)B = ${esc(exactVal(j.delta))}.</p>
        <p>Johnson: ⌊2<sup>${j.N}</sup>q / (qV + Δ)⌋ = ${esc(exactVal(j.upper))}.
          Hamming at (${claim.originN},${claim.originD}): ${esc(exactVal(claim.hammingUpper))}.
          ${j.upper < claim.hammingUpper ? 'Johnson is strictly stronger.' : 'The integer bounds coincide.'}</p>
        <p><a href="https://ir.cwi.nl/pub/11831/11831D.pdf" target="_blank" rel="noopener noreferrer">Johnson formula, equation (2)</a>;
          <a href="https://pure.tue.nl/ws/portalfiles/portal/1929604/593604.pdf" target="_blank" rel="noopener noreferrer">constant-weight recursion, Theorem 3.9</a>.</p>
      </details>`;
    }

    function theoremClaim(claim) {
      const lower = boundNumber(claim.lower, [claim], 'lower');
      const upper = boundNumber(claim.upper, [claim], 'upper');
      const result = claim.lower == null ? `A(${claim.originN},${claim.originD}) ≤ ${upper}`
        : claim.upper == null ? `A(${claim.originN},${claim.originD}) ≥ ${lower}`
        : claim.lower === claim.upper
        ? `A(${claim.originN},${claim.originD}) = ${upper}`
        : `${lower} ≤ A(${claim.originN},${claim.originD}) ≤ ${upper}`;
      const title = claim.upper == null ? elementaryLowerLabel(claim) : claim.rule;
      const note = claim.upper == null || !claim.note ? '' : `<div class="claim-note">${esc(claim.note)}</div>`;
      const comparison = claim.upper == null ? '' : claim.upperRefinement
        ? refinedUpperCalculation(claim) : johnsonCalculation(claim);
      return `<div class="claim">
        <div class="claim-title">${esc(title)}</div>
        <div class="claim-result">${result}</div>${approximationNote(result)}
        ${numberDetails(lower, upper, claim.lower, claim.upper)}
        ${note}${comparison}
      </div>`;
    }

    function refinedUpperCalculation(claim) {
      const trace = claim.upperRefinement;
      const { n, d } = claim.upperProof;
      if (trace.kind === 'strengthened-lp' || trace.kind === 'schrijver') {
        const links = [];
        let explanation;
        if (trace.kind === 'schrijver') {
          explanation = `An exact rational combination uses ${esc(trace.cuts)} rank-one tests of Schrijver's positive semidefinite blocks, together with linear distance and triple-count constraints. Its verified upper bound is ${esc(exactVal(claim.upper))}.`;
          links.push(['https://homepages.cwi.nl/~lex/files/codes.pdf', 'Schrijver (2005), equations (19) and (20)']);
          if (trace.mel) {
            explanation += ' The certificate also uses the large-distance inequalities of Mounits, Etzion, and Litsyn.';
            links.push(['https://etzion.net.technion.ac.il/files/2016/02/P59.pdf', 'Mounits, Etzion, and Litsyn (2002), Theorems 9 and 10']);
          }
        } else {
          explanation = `A nonnegative combination of the distance-distribution inequalities gives 1 + floor(${esc(exactVal(trace.numerator))} / ${esc(exactVal(trace.denominator))}).`;
          if (trace.mel.length) {
            explanation += ' The certificate uses the large-distance inequalities of Mounits, Etzion, and Litsyn.';
            links.push(['https://etzion.net.technion.ac.il/files/2016/02/P59.pdf', 'Mounits, Etzion, and Litsyn (2002), Theorems 9 and 10']);
          }
          if (trace.excluded.length) {
            explanation += ` Best's parity inequalities then exclude code sizes ${trace.excluded.map(size => esc(exactVal(size))).join(', ')}.`;
            links.push(['https://neilsloane.com/doc/Me54.pdf', 'Best et al. (1978), Theorems 5 and 8']);
          }
        }
        const sources = links.map(([url, label]) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`).join(' · ');
        return `<details class="claim-note"><summary>Upper-bound calculation</summary>
          <p>At A(${n},${d}), ${explanation}</p><p>${sources}</p></details>`;
      }
      let formula, source;
      if (trace.kind === 'plotkin') {
        formula = trace.divisor ? `2 ⌊${d} / ${trace.divisor}⌋` : `2 × ${n}`;
        source = ['https://publications.lib.chalmers.se/records/fulltext/14987/local_14987.pdf', 'Plotkin bound, Theorem 1'];
      } else if (trace.kind === 'elias') {
        formula = `Average over centers of the same parity as radius ${trace.radius} for an even-weight code. The ball volume in that parity class is ${exactVal(trace.ballVolume)}. Each ball contains at most ⌊${n * d} / ${trace.denominator}⌋ = ${trace.ballCap} codewords. The upper bound is ⌊2<sup>${n - 1}</sup> × ${trace.ballCap} / ${exactVal(trace.ballVolume)}⌋`;
        source = ['https://web.mat.upc.edu/sebastia.xambo/CC/cc.pdf', 'Elias–Bassalygo bound, Proposition 1.68'];
      } else if (trace.kind === 'improved-johnson') {
        const method = trace.constantWeightRecursions
          ? 'Both Johnson shortening recursions, complementation, and the constant-weight Plotkin bound'
          : 'The nested-floor bounds';
        formula = `${method} give B = ${exactVal(trace.constantWeight)} for constant weight ${d + 1} and q = ${exactVal(trace.q)} for constant weight ${trace.e + 2}, both at length ${n + 1} and distance ${d + 1}. The ball volume V is ${exactVal(trace.volume)}, and the correction Δ is ${exactVal(trace.delta)}. Equation (3) gives ⌊2<sup>${n}</sup>q / (qV + Δ)⌋`;
        source = ['https://ir.cwi.nl/pub/11831/11831D.pdf', 'Improved Johnson bound, equation (3)'];
      } else if (trace.kind === 'haas') {
        formula = `With k = ${trace.k}, c = ${exactVal(trace.c)} and s = ${exactVal(trace.s)}, Theorem 5 gives ⌊((2c − 1)k − s) × 2<sup>${trace.k - 1}</sup> / k⌋`;
        source = ['https://www.combinatorics.org/ojs/index.php/eljc/article/download/v15i1r55/pdf/', 'Haas bound, Theorem 5'];
      } else if (trace.kind === 'delsarte') {
        const terms = [[0, trace.constant], ...trace.terms].map(([j, c]) =>
          `${esc(exactVal(c))} K<sub>${esc(j)}</sub>`).join(' + ');
        if (trace.caps) {
          const caps = trace.caps.map(([x, cap, value]) => `F(${esc(x)}) = ${esc(exactVal(value))} with A(${n},${d},${esc(x)}) ≤ ${esc(exactVal(cap))}`).join('; ');
          formula = `Use an even-weight code and the binary Krawtchouk polynomial F = ${terms}. Its coefficients are nonnegative. F is nonpositive at every even distance from ${d} through ${n} except: ${caps}. The words at distance x from a codeword form a constant-weight code, so the distance distribution satisfies A<sub>x</sub> ≤ A(${n},${d},x). The constant-weight caps come from both Johnson recursions and Johnson’s bound. Delsarte’s inequalities give ⌊(F(0) + Σ F(x) A(${n},${d},x)) / ${esc(exactVal(trace.constant))}⌋, summed over the listed distances`;
        } else {
          formula = `Use an even-weight code and the binary Krawtchouk polynomial F = ${terms}. Its coefficients are nonnegative and F is nonpositive at every even distance from ${d} through ${n}. Delsarte’s bound gives ⌊F(0) / ${esc(exactVal(trace.constant))}⌋`;
        }
        source = ['https://research.dial.uclouvain.be/entities/publication/7c6fb939-72d8-4dbd-a505-005a43543186', 'Delsarte (1973)'];
      } else return '';
      return `<details class="claim-note"><summary>Upper-bound calculation</summary>
        <p>At A(${n},${d}), ${formula} = ${esc(exactVal(claim.upper))}.</p>
        <p><a href="${source[0]}" target="_blank" rel="noopener noreferrer">${source[1]}</a></p></details>`;
    }

    function citations(claim) {
      if (claim.source === 'L') {
        return [...new Set(referenceIds(claim, 'lower'))].map(key => `<span>[${esc(key)}]
          ${esc(data.citation_metadata[key]?.citation || 'Not found in uploaded bibliography')}</span>`)
          .join('<br>') || 'No bibliography tag on archived row.';
      }
      const constructionURL = claim.source === 'G'
        ? `https://www.codetables.de/BKLC/BKLC.php?q=2&n=${claim.record.code_n}&k=${claim.record.k}` : '';
      const citeSide = (side, label) => {
        if (claim[side] == null) return '';
        const keys = [...new Set(referenceIds(claim, side))];
        const references = keys.length ? keys.map(key => {
          const reference = data.citation_metadata[key];
          const url = claim.source === 'G' && key === data.metadata.grassl.reference_id ? '' : reference.url;
          const link = url && url !== constructionURL
            ? ` <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Source</a>` : '';
          return esc(reference.citation) + link;
        }).join('<br>') : 'Original paper not identified in the imported notes.';
        const locator = claim.source === 'P'
          ? claim.record[`${side}_source_locator`] ?? claim.record.source_locator : '';
        return `<p><strong>${label}:</strong> ${references}${locator ? `<br>${esc(locator)}` : ''}</p>`;
      };
      const compilation = constructionURL
        ? `<a href="${esc(constructionURL)}" target="_blank" rel="noopener noreferrer">CodeTables construction</a>`
        : claim.source === 'B'
          ? '<a target="_blank" rel="noopener noreferrer" href="https://aeb.win.tue.nl/codes/binary-1.html">Brouwer’s table and improvement notes</a>' : '';
      return citeSide('lower', 'Lower bound') + citeSide('upper', 'Upper bound') + compilation;
    }

    function importedClaim(claim) {
      const archived = claim.source === 'L';
      const original = claim.sourceBound ?? claim.lower;
      const originalClaim = archived ? { ...claim, lower: original, steps: 0 } : claim;
      const lower = boundNumber(original, [originalClaim], 'lower');
      const upper = boundNumber(claim.upper, [claim], 'upper');
      let result = `A(${claim.originN},${claim.originD}) ≥ ${lower}`;
      if (!archived && claim.upper != null) {
        result = claim.lower == null ? `A(${claim.originN},${claim.originD}) ≤ ${upper}`
          : claim.lower === claim.upper ? `A(${claim.originN},${claim.originD}) = ${lower}`
          : `${lower} ≤ A(${claim.originN},${claim.originD}) ≤ ${upper}`;
      }
      const derivations = [];
      if (claim.implied) {
        const power = powerForm(claim.lower, [claim]);
        const value = power ? `${power.N} × 2^${power.k}` : notation(claim.lower);
        derivations.push(`Shorten from length ${claim.originN} to ${claim.originN-claim.steps}
          (${claim.steps} coordinates). Derived lower bound ${value}.`);
      }
      if (claim.source === 'G') {
        if (claim.record.reference_note) derivations.push(claim.record.reference_note);
        if (claim.parity && !claim.padding) derivations.push('Transfer this lower bound to the selected parameters by the odd/even parity identity.');
      }
      if (claim.padding) {
        const { fromN, toN, d } = claim.padding;
        if (claim.originD !== d) {
          derivations.push(`Use the odd/even parity identity to transfer the lower bound to A(${fromN},${d}).`);
        }
        const coordinates = toN - fromN;
        derivations.push(`Append ${coordinates === 1 ? 'one zero coordinate' : `${coordinates} zero coordinates`} to each codeword to increase the length from ${fromN} to ${toN}. The minimum distance and code size are preserved.`);
      }
      const type = claim.record.type;
      const typeName = data.code_types[type] ? ` (${esc(data.code_types[type])})` : '';
      const provenance = archived
        ? `Imported via the Litsyn–Rains–Sloane archive (1999). Row: k=${claim.record.k}, N=${esc(claim.record.N)}, type ${esc(type)}${typeName}.`
        : claim.source === 'G'
          ? `Binary linear code [${esc(claim.record.code_n)}, ${esc(claim.record.k)}, ${esc(claim.record.code_d)}] with 2<sup>${esc(claim.record.k)}</sup> codewords.`
          : claim.source === 'P'
            ? `Literature record ${esc(claim.record.id)}.`
            : 'Imported via Brouwer’s table (2026); paper and communication credits are listed below.';
      const exact = archived
        ? (lower !== esc(exactVal(original)) ? exactIntegers([['Archived lower bound', original]]) : '')
        : numberDetails(lower, upper, claim.lower, claim.upper);
      const title = claim.source === 'B' ? 'Imported table claim'
        : esc(boundAttributions([claim], claim.lower != null ? 'lower' : 'upper'));
      const derived = claim.parity || claim.implied || claim.padding ? '<span class="claim-derived"> · derived</span>' : '';
      return `<div class="claim">
        <div class="claim-title">${title}${derived}</div><div class="claim-result">${result}</div>
        ${approximationNote(result)}${exact}<div class="claim-meta">${provenance}</div>
        ${derivations.length ? `<div class="claim-note">${esc(derivations.join(' '))}</div>` : ''}
        <div class="cite">${citations(claim)}</div>
      </div>`;
    }

    function productFactor(factor) {
      const title = factor.k != null
        ? `[${factor.n}, ${factor.k}, ${factor.d}]`
        : `(${factor.n}, ${exactVal(factor.size)}, ${factor.d})`;
      const url = factor.source === 'G'
        ? `https://www.codetables.de/BKLC/BKLC.php?q=2&n=${factor.n}&k=${factor.k}`
        : `#A-${factor.n}-${factor.d}`;
      const sourceNames = { G: 'Grassl CodeTables', L: 'Litsyn archive', B: 'Brouwer’s table', P: 'Literature record' };
      const credit = factor.name || factor.references?.map(authorLabel).filter(Boolean).join(' / ')
        || sourceNames[factor.source];
      const attributes = factor.source === 'G' ? ' target="_blank" rel="noopener noreferrer"' : '';
      return `<a href="${esc(url)}"${attributes}>${esc(title)}</a>${credit ? ` · ${esc(credit)}` : ''}`;
    }

    function nonlinearProduct(trace) {
      if (!Array.isArray(trace)) {
        const size = trace.k == null ? BigInt(trace.size) : 2n ** BigInt(trace.k);
        return { n: trace.n, d: trace.d, size, markup: productFactor(trace) };
      }
      const [method, left, right] = trace;
      const a = nonlinearProduct(left), b = nonlinearProduct(right);
      const n = a.n * b.n, d = a.d * b.d;
      const [aSize, bSize] = [a.size, b.size].map(value => esc(exactVal(value)));
      let size, calculation;
      let labels = ['First factor', 'Second factor'];
      if (method === 'tensor') {
        const k1 = a.size.toString(2).length - 1, k2 = b.size.toString(2).length - 1;
        size = 2n ** BigInt(k1 * k2);
        calculation = `The dimensions multiply to ${k1} × ${k2} = ${k1 * k2}.`;
      } else if (method === 'concatenation') {
        const bits = b.size.toString(2).length - 1;
        size = a.size ** BigInt(bits);
        labels = ['Outer code', 'Inner code'];
        calculation = `Stack ${bits} outer codewords and replace each column with one of 2<sup>${bits}</sup> distinct inner codewords. The resulting size is ${aSize}<sup>${bits}</sup>. Any differing row changes at least ${a.d} columns, each contributing at least ${b.d} differing coordinates.`;
      } else {
        size = 1n + (a.size - 1n) * (b.size - 1n);
        calculation = `Translate each factor to contain zero. Keep zero and the distinct tensors of nonzero words, giving 1 + (${aSize} − 1) × (${bSize} − 1) codewords. Each nonzero tensor has weight at least ${d}. When two first-factor words differ, they contribute at least ${a.d} exclusive nonzero blocks of weight at least ${b.d}. When they agree, at least ${a.d} blocks repeat the second-factor difference.`;
      }
      const markup = `<div>${productTitles[method]} gives length ${a.n} × ${b.n} = ${n}, size ${esc(exactVal(size))}, and minimum distance at least ${a.d} × ${b.d} = ${d}.</div>
        <ul><li><strong>${labels[0]}</strong> ${a.markup}</li><li><strong>${labels[1]}</strong> ${b.markup}</li></ul>
        <div>${calculation}</div>`;
      return { n, d, size, markup };
    }

    function productClaim(claim) {
      const kind = claim.kind || 'tensor';
      const trace = claim.trace || claim.factors;
      const lower = boundNumber(claim.lower, [claim]);
      let n, d, derivation;
      if (kind === 'tensor') {
        n = trace.reduce((value, factor) => value * factor.n, 1);
        d = trace.reduce((value, factor) => value * factor.d, 1);
        const expression = field => trace.map(factor => factor[field]).join(' × ');
        derivation = `<div>Binary linear factors [length, dimension, guaranteed distance]</div>
        <ul>${trace.map(factor => `<li>${productFactor(factor)}</li>`).join('')}</ul>
        <div>The product has length ${expression('n')} = ${n}, dimension ${expression('k')} = ${claim.k}, and minimum distance at least ${expression('d')} = ${d}.</div>`;
      } else {
        ({ n, d, markup: derivation } = nonlinearProduct(trace));
        derivation = `<div>Factors use [length, dimension, guaranteed distance] for a linear code and (length, size, guaranteed distance) for other codes.</div>${derivation}`;
      }
      const steps = [];
      let length = n;
      if (claim.n < n) {
        steps.push(`Puncture one coordinate. This preserves the ${kind === 'tensor' ? 'dimension' : 'code size'} and reduces the guaranteed distance by at most one.`);
      } else {
        if (claim.d > d) {
          steps.push('Append an overall parity bit to raise the guaranteed odd distance by one.');
          length++;
        }
        if (claim.n > length) steps.push(`Append ${claim.n - length} zero coordinates to reach length ${claim.n}.`);
      }
      return `<div class="claim">
        <div class="claim-title">${productTitles[kind]}</div>
        <div class="claim-result">A(${claim.n},${claim.d}) ≥ ${lower}</div>
        ${numberDetails(lower, exactVal(null), claim.lower, null)}
        <div class="claim-note product-derivation">${derivation}</div>
        ${steps.length ? `<div class="claim-note">${esc(steps.join(' '))}</div>` : ''}
        ${kind === 'tensor' ? '<div class="cite"><a href="https://doi.org/10.1109/TIT.1954.1057464" target="_blank" rel="noopener noreferrer">Peter Elias, Error-free Coding (1954)</a></div>' : ''}
      </div>`;
    }

    function lowerFamily(claim) {
      const { n, d, lower, originN, originD, method, witness, padding } = claim;
      const size = boundNumber(lower, [claim]);
      let explanation;
      if (method === 'hadamard') {
        const origin = witness.paley_type ? `Paley type ${witness.paley_type} over GF(${witness.field_order})` : 'The cited construction database';
        explanation = `${origin} gives a Hadamard matrix of order ${witness.order}. Its rows and their negatives give ${exactVal(lower)} words at mutual distances ${originD} or ${originN}.`;
      } else if (method === 'conference-matrix') {
        explanation = `Paley’s construction over GF(${witness.field_order}) gives a symmetric conference matrix of order ${witness.order}. Use the rows of I + S and I − S, and the two constant words, where S is the normalized core. The resulting ${exactVal(lower)} binary words have minimum distance at least ${originD}.`;
      } else if (method === 'binary-bch') {
        explanation = `Use a primitive ${originN}th root of unity. The root exponents ${witness.start} through ${witness.start + originD - 2}, taken modulo ${originN}, give designed distance ${originD}. Closing under doubling gives ${originN - witness.dimension} roots and leaves dimension ${witness.dimension}.`;
      } else if (method === 'kerdock' || method === 'delsarte-goethals') {
        explanation = `Use the Delsarte–Goethals family at m = ${witness.m} and level ${witness.level}. Its binary words have length 2^${witness.m}, size 2^${witness.dimension}, and minimum distance ${originD}.`;
      } else if (method === 'varshamov') {
        explanation = `Choose the ${originN} columns of a parity-check matrix with ${originN - witness.dimension} rows one at a time. Each new column must avoid the sums of at most ${originD - 2} earlier columns. There are at most V(${originN - 1}, ${originD - 2}) such sums, fewer than 2^${originN - witness.dimension}, so every column can be chosen. The linear code has dimension ${witness.dimension} and minimum distance at least ${originD}.`;
      } else if (method === 'shared-message') {
        const blocks = witness.factors.map(([length, k, distance, , extended]) =>
          `[${length}, ${k}, ${distance}]${extended ? ' with a parity bit' : ''}`).join(', ');
        explanation = `Use the linear blocks ${blocks}. Take a ${witness.dimension}-dimensional subcode where needed and encode the same message in every block. The lengths and guaranteed distances add.`;
      } else if (method === 'generalized-concatenation') {
        const levels = witness.levels.map(([k, quotient, innerD, outerD, outerK, family]) =>
          `At inner dimension ${k} and distance ${innerD}, use a [${witness.blocks}, ${outerK}, ${outerD}] ${family} code over GF(2^${quotient}).`);
        explanation = `Use ${witness.blocks} blocks of length ${witness.inner_length} from a nested ${witness.chain} chain. ${levels.join(' ')} The outer dimensions weighted by the quotient dimensions sum to ${witness.dimension}. Each inner–outer distance product is at least ${originD}.`;
      } else {
        const algebra = witness.variant === 'quotient' ? 'a quotient of a polynomial unit group' : 'a polynomial unit group';
        explanation = `Over GF(${witness.field}), use ${algebra} of order ${exactVal(witness.group_order)}. In each weight w congruent to ${witness.residue} modulo ${originD}, a syndrome class gives at least ⌈C(${originN}, w) / ${exactVal(witness.group_order)}⌉ words. Summing these classes gives the bound because distinct weights differ by at least ${originD}.`;
      }
      const transferred = padding && originD !== padding.d
        ? ' Transfer to the selected distance by the odd/even parity identity first.' : '';
      const padded = padding ? `<div class="claim-note">${transferred} Append ${padding.toN - padding.fromN} zero coordinates to pass from A(${padding.fromN},${padding.d}) to A(${padding.toN},${padding.d}).</div>` : '';
      const parity = !padding && (n !== originN || d !== originD)
        ? `<div class="claim-note">Use A(${n},${d}) = A(${originN},${originD}) by the odd/even parity identity.</div>` : '';
      const result = `A(${originN},${originD}) ≥ ${size}`;
      return `<div class="claim">
        <div class="claim-title">${esc(claim.rule)}</div><div class="claim-result">${result}</div>${approximationNote(result)}
        ${numberDetails(size, exactVal(null), lower, null)}
        <div class="claim-note">${esc(explanation)}</div>${parity}${padded}<div class="cite">${citations(claim)}</div>
      </div>`;
    }

    function standardConstruction(claim, parameterHref) {
      const { n, d, originN, originD, method, parents, outer } = claim;
      const lower = boundNumber(claim.lower, [claim]);
      const removed = parents[0]?.[0] - originN;
      const explanations = {
        gilbert: `Choose codewords greedily until Hamming balls of radius ${originD - 1} cover all binary words of length ${originN}. Divide the space size by the ball volume and round up.`,
        puncturing: `Delete ${removed} coordinate${removed === 1 ? '' : 's'} from every codeword. The code size is preserved and the distance decreases by at most ${removed}.`,
        shortening: `Fix ${removed} coordinate${removed === 1 ? '' : 's'} to the most frequent pattern, then delete them. At least one in 2<sup>${removed}</sup> codewords remains, rounded up, and the minimum distance is preserved.`,
        padding: 'Append zero coordinates to each word. The code size and minimum distance are preserved.',
        'distance-weakening': 'The same code meets the smaller minimum distance requirement.',
        'direct-sum': 'Join every pair of codewords. The lengths add, the sizes multiply, and the guaranteed distance is the smaller factor distance.',
        plotkin: parents[0]?.[0] === parents[1]?.[0]
          ? 'For every pair of codewords u and v, use (u, u ⊕ v). The sizes multiply and the guaranteed distance is the smaller of twice the first distance and the second distance.'
          : 'For every pair u, v, use (u, pad(u) ⊕ v), padding u with zeros to the length of v in the second block. The sizes multiply and the guaranteed distance is the smaller of twice the first distance and the second distance.',
        'rank-one': 'Translate both factor codes to contain zero. Use the zero word and the outer products of pairs of nonzero words. The size is 1 + (M₁ − 1)(M₂ − 1), and the guaranteed distance is the product of the factor distances.',
        concatenation: 'Encode each column of stacked outer codewords with a distinct inner codeword. The number of outer codewords stacked is ⌊log₂ M₂⌋, where M₂ is the inner code size. The guaranteed distance is the product of the factor distances.',
      };
      explanations.juxtaposition = 'Keep the same number of words from both codes, min(M₁, M₂), and place their words side by side. The lengths add and the guaranteed distances add.';
      if (outer && method === 'construction-x') {
        const [base, start, k1, d1, k2, d2] = outer;
        const kind = base === 256 ? 'extended cyclic BCH codes of length 256' : 'cyclic BCH codes of length 255';
        explanations['construction-x'] = esc(`Use the ${kind} with consecutive roots from α^${start}: C₁ = [${base}, ${k1}, ≥ ${d1}] contains C₂ = [${base}, ${k2}, ≥ ${d2}]. Give each of the 2^${k1 - k2} cosets of C₂ in C₁ a distinct word of the tail code below and append it. Words in one coset differ by at least ${d2}, and words in different cosets by at least ${d1} plus the tail distance. This gives 2^${k1} words of length ${originN} and distance at least ${originD}.`);
      } else if (outer) {
        const [q, blocks, k, distance, family] = outer;
        explanations['nonbinary-concatenation'] = esc(`Use a [${blocks}, ${k}, ${distance}] ${family} outer code over GF(${exactVal(q)}). Encode each symbol as a distinct binary inner word. This gives ${exactVal(q)}^${k} words and multiplies the guaranteed distances.`);
      }
      const inputs = parents.length ? `<ul>${parents.map(([length, distance, size]) =>
        `<li><a href="${esc(parameterHref ? parameterHref(length, distance) : `#A-${length}-${distance}`)}">A(${length},${distance})</a> ≥ ${boundNumber(BigInt(size))}</li>`).join('')}</ul>` : '';
      const parity = originN === n && originD === d ? ''
        : `<div class="claim-note">Apply the odd/even parity identity to transfer the bound from A(${originN},${originD}).</div>`;
      const source = method === 'gilbert'
        ? ['https://www.cs.cmu.edu/~venkatg/teaching/codingtheory/notes/notes2.pdf', 'Gilbert’s bound']
        : ['https://magma.maths.usyd.edu.au/magma/handbook/text/1979', 'Magma Handbook'];
      return `<div class="claim">
        <div class="claim-title">${esc(claim.rule)}</div>
        <div class="claim-result">A(${n},${d}) ≥ ${lower}</div>
        ${numberDetails(lower, exactVal(null), claim.lower, null)}
        ${inputs}<div class="claim-note">${explanations[method]}</div>${parity}
        <div class="cite"><a href="${source[0]}" target="_blank" rel="noopener noreferrer">${source[1]}</a></div>
      </div>`;
    }

    function upperPropagation(claim, parameterHref) {
      const { n, d, parent, puncture, shorten, pad, parity } = claim;
      const upper = boundNumber(claim.upper, [claim], 'upper');
      const result = `A(${n},${d}) ≤ ${upper}`;
      const coordinates = count => `${count} coordinate${count === 1 ? '' : 's'}`;
      const steps = [];
      if (parity) {
        steps.push(`Use A(${n},${d}) = A(${parity.n},${parity.d}) by the odd/even parity identity.`);
      }
      if (pad) {
        steps.push(`Append ${pad} zero coordinate${pad === 1 ? '' : 's'}. The code size and minimum distance are preserved.`);
      }
      if (puncture) {
        steps.push(`Puncture ${coordinates(puncture)}. The code size is preserved and the minimum distance decreases by at most ${puncture}.`);
      }
      if (claim.parityShortening) {
        steps.push(`For the first shortening step, use the even-distance representative with odd length. Equality would force exactly ${esc(exactVal(parent.upper))} ones in every coordinate. This gives an odd total weight even though each word can be taken to have even weight. The first step gives 2 × ${esc(exactVal(parent.upper))} − 1.`);
        if (shorten > 1) steps.push(`Multiply by 2<sup>${shorten - 1}</sup> for the remaining fixed coordinates.`);
      } else if (shorten) {
        steps.push(`Partition by the values in ${coordinates(shorten)} and delete those coordinates within each class. Distances within each class stay the same, so multiply the parent bound by 2<sup>${shorten}</sup> to bound the whole code.`);
      }
      if (parent.zeroLength) {
        steps.push('There is just one binary word of length zero. Use A(0,1) = A(1,2) by the odd/even parity identity.');
      }
      const href = parameterHref ? parameterHref(parent.n, parent.d) : `#A-${parent.n}-${parent.d}`;
      return `<div class="claim">
        <div class="claim-title">${esc(claim.rule)}</div>
        <div class="claim-result">${result}</div>${approximationNote(result)}
        ${numberDetails(exactVal(null), upper, null, claim.upper)}
        <div class="claim-note">Parent bound <a href="${esc(href)}">A(${parent.n},${parent.d})</a> ≤ ${esc(exactVal(parent.upper))}.</div>
        <div class="claim-note">${steps.join(' ')}</div>
      </div>`;
    }

    const displayClaim = (claim, parameterHref) => claim.source === 'T' ? theoremClaim(claim)
      : claim.source === 'X' ? productClaim(claim)
      : claim.source === 'D' ? standardConstruction(claim, parameterHref)
      : claim.source === 'F' ? lowerFamily(claim)
      : claim.source === 'U' ? upperPropagation(claim, parameterHref) : importedClaim(claim);
    return { esc, comma, notation, exactVal, authorLabel, referenceIds,
      boundAttributions, powerForm, boundNumber, exactIntegers, displayClaim };
  }

  const api = { createFormatters };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.AtlasFormat = api;
})(globalThis);
