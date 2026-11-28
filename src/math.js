/** Exact binary bounds. Internal parity partners may have n=0 or n=513. */
(function (root) {
  'use strict';

  function binomial(n, k) {
    if (k < 0 || k > n) return 0n;
    k = Math.min(k, n - k);
    let value = 1n;
    for (let i = 1; i <= k; i++) value = value * BigInt(n - i + 1) / BigInt(i);
    return value;
  }

  function oddPartner(n, d) {
    return d % 2 ? { n, d } : { n: n - 1, d: d - 1 };
  }

  function createCalculator() {
    const johnsonCache = new Map();
    const pairCache = new Map();
    const volumeCache = new Map();

    function hammingVolumes(n) {
      if (!volumeCache.has(n)) {
        const volumes = [1n];
        let choose = 1n;
        for (let i = 1; i <= Math.ceil(n / 2); i++) {
          choose = choose * BigInt(n - i + 1) / BigInt(i);
          volumes.push(volumes[i - 1] + choose);
        }
        volumeCache.set(n, volumes);
      }
      return volumeCache.get(n);
    }

    function evaluateJohnson(N, D) {
      const e = (D - 1) / 2;
      let constantWeight = 1n;
      for (let i = e; i >= 0; i--) {
        constantWeight = BigInt(N - i) * constantWeight / BigInt(D - i);
      }
      const volumes = hammingVolumes(N), distanceVolumes = hammingVolumes(D);
      const volume = volumes[e];
      const q = BigInt(Math.floor(N / (e + 1)));
      const delta = (volumes[e + 1] - volume) - (distanceVolumes[e] - distanceVolumes[e - 1]) * constantWeight;
      if (delta < 0n) throw new Error('Invalid Johnson correction');
      const upper = (2n ** BigInt(N)) * q / (q * volume + delta);
      return { N, D, e, constantWeight, volume, q, delta, upper };
    }

    function johnsonBound(n, d) {
      if (d < 3 || d > n) return null;
      const { n: N, d: D } = oddPartner(n, d);
      const key = `${N},${D}`;
      if (!johnsonCache.has(key)) johnsonCache.set(key, evaluateJohnson(N, D));
      return johnsonCache.get(key);
    }

    function boundBeforeJohnson(n, d) {
      const result = { n, d, lower: 2n };
      if (d > n) return { ...result, lower: 1n, upper: 1n, rule: 'Distance exceeds length' };
      if (d === 1) return { ...result, lower: 2n ** BigInt(n), upper: 2n ** BigInt(n), rule: 'Full Hamming space' };
      if (d === 2) return { ...result, lower: 2n ** BigInt(n - 1), upper: 2n ** BigInt(n - 1), rule: 'Binary parity code' };

      let upper = 2n ** BigInt(n - d + 1), rule = 'Singleton bound';
      const radius = Math.floor((d - 1) / 2);
      const hammingUpper = (2n ** BigInt(n)) / hammingVolumes(n)[radius];
      if (hammingUpper < upper) { upper = hammingUpper; rule = 'Hamming (sphere-packing) bound'; }
      if (2 * d > n) {
        const plotkin = BigInt(2 * d) / BigInt(2 * d - n);
        if (plotkin < upper) { upper = plotkin; rule = 'Plotkin bound'; }
      }
      return { ...result, upper, rule, hammingUpper };
    }

    function directBound(n, d) {
      const base = boundBeforeJohnson(n, d);
      if (base.hammingUpper == null) return base;
      const johnson = johnsonBound(n, d);
      return johnson.upper < base.upper
        ? { ...base, upper: johnson.upper, rule: 'Johnson bound', johnson }
        : { ...base, johnson };
    }

    function elementaryUpper(n, d) {
      const { n: N, d: D } = oddPartner(n, d);
      if (D > N) return 1n;
      if (D === 1) return 2n ** BigInt(N);
      const oddUpper = boundBeforeJohnson(N, D).upper;
      const evenUpper = boundBeforeJohnson(N + 1, D + 1).upper;
      const baseUpper = oddUpper < evenUpper ? oddUpper : evenUpper;
      // Both parity partners use the same Johnson calculation. The numeric
      // sweep does not need to retain the calculation for the detail panel.
      const johnsonUpper = evaluateJohnson(N, D).upper;
      return johnsonUpper < baseUpper ? johnsonUpper : baseUpper;
    }

    function elementaryBound(n, d) {
      const odd = oddPartner(n, d), key = `${odd.n},${odd.d}`;
      if (!pairCache.has(key)) {
        const a = directBound(odd.n, odd.d);
        const b = directBound(odd.n + 1, odd.d + 1);
        pairCache.set(key, { a, b, winner: b.upper < a.upper ? b : a });
      }
      const { a, b, winner } = pairCache.get(key);
      const viaParity = winner.n !== n || winner.d !== d;
      const local = d % 2 ? a : b;
      const lower = a.lower > b.lower ? a.lower : b.lower;
      const relation = viaParity
        ? ` The upper bound is evaluated at A(${winner.n},${winner.d}) and transferred by the odd/even parity identity.`
        : '';
      return {
        source: 'T', originN: n, originD: d, lower, upper: winner.upper,
        rule: winner.rule + (viaParity ? ' via parity identity' : ''),
        upperProof: { n: winner.n, d: winner.d, rule: winner.rule },
        hammingUpper: local.hammingUpper, johnson: local.johnson,
        note: `Elementary bounds are evaluated at both parity-equivalent pairs and the smallest upper bound is retained.${relation}`,
      };
    }

    return { johnsonBound, elementaryBound, elementaryUpper, directBound };
  }

  const api = { binomial, oddPartner, createCalculator };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.AtlasMath = api;
})(globalThis);
