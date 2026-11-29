# Maintaining the A(n,d) table

Open a table entry and choose **Update this entry** to draft a published lower bound, upper bound, or citation correction. The editor shows records for the selected parameters and their parity partner. Save the reference and bound, review the changes, and download the update bundle.

## Work locally

Install Python 3.10 or newer. The table builds with the standard library.

```sh
python -m atlas serve
```

Open <http://127.0.0.1:8000/>. Use `--port 8001` to change the port. Apply a downloaded change bundle with:

```sh
python -m atlas apply bounds-update.json
```

The bundle records edits to individual entries and references. The CLI merges independent edits and reports conflicts when the same record has changed. Review the resulting diff and commit the source data. GitHub Pages builds the table from those sources.

## Edit data directly

| File | Purpose |
| --- | --- |
| `data/literature_claims.json` | Lower and upper bounds from papers or communications. |
| `data/citations.json` | Reference keys, author labels, publication details and links. |
| `data/brouwer_snapshot.csv` | Imported slice of Brouwer’s small-code table. |
| `data/bound_references.json` | Side-specific references attached to exact Brouwer bound values. |
| `data/grassl_references.json` | Reviewed credits keyed by the code witness `[code_n, k, code_d]`. |
| `data/sources/grassl_binary.csv` | Construction witnesses from CodeTables, stored independently of the table’s other sources. |
| `data/delsarte_certificates.json`, `data/delsarte_cw_certificates.json` | Integer Delsarte certificates, plain and with constant-weight caps. |
| `data/sources/grassl_snapshot.json` | CodeTables source URL, capture status and checksums. |
| `data/snapshot.json` | Source metadata, editorial exclusions and construction types. |
| `data/sources/` | Historical archive inputs. |

Create a citation key in `data/citations.json`, or reuse a reference already present. An example bound record is:

```json
{
  "id": "PAPER-MIL2026-17-3",
  "n": 17,
  "d": 3,
  "lower": "6144",
  "lower_references": ["milshtein2026"],
  "lower_source_locator": "Abstract",
  "active": true
}
```

Use `upper`, `upper_references`, and `upper_source_locator` for an upper-bound claim. If a record contains both sides, give each side its own supporting references. Bounds are exact positive decimal strings. Legacy records using shared `references` and `source_locator` remain readable.

Set `active` to `false` to withdraw a literature claim and keep its history. When correcting an archive citation, keep its `source_sha256` fingerprint. When changing an imported Brouwer value, review its exact-value reference mappings at the same time.

For Grassl credits, add a group to `data/grassl_references.json` with `references`, `codes`, and an optional `note`. The build also credits published Cordaro–Wagner, Solomon–Stiffler, and BCH constructions where the parameters suffice. Each witness retains its CodeTables construction link.

## Refresh CodeTables

Save the [complete binary table](https://www.codetables.de/BKLC/Tables.php?q=2&n0=1&n1=256&k0=1&k1=256) as HTML and record the date you saved it. Run the import using that date:

```sh
python -m atlas import-grassl saved-table.html --captured YYYY-MM-DD
```

The importer records the normalized source and checksums. The checked-in snapshot is partial because it was recovered from the earlier improvements file. Its original capture date is unknown.

## Validate and build

```sh
python -m atlas check
python -m atlas build
python -m unittest discover -s tests -p 'test_*.py'
npm test
```

`check` validates the sources without generating the website. `build` writes `dist/` for deployment and `build/` for local artifacts, including the offline table and validation report. Use Node 24 for the JavaScript tests. The tests use the generated site and offline edition, so build before running them.

The build searches products in increasing length, because both factors of a nontrivial product are shorter than the result. It keeps intermediate constructions for later products even when other bounds are stronger at their own parameters. The release validator recalculates the factors, sizes, and distance guarantees of the published product witnesses.

The next pass adds binary BCH, Kerdock, Delsarte–Goethals, matrix-code, Derksen, and Varshamov seeds. The Varshamov bound gives a linear [n, k, d] code whenever V(n − 1, d − 2) < 2^(n − k). It also searches shared-message concatenation of linear blocks and generalized concatenation from nested BCH and Reed–Muller codes. The closure combines these bounds with the imported sources and products. It checks Plotkin combinations with equal or unequal lengths, direct sums, juxtaposition, Construction X, rank-one products, concatenation with binary and nonbinary outer codes, and the elementary lower-bound transfers until the bounds stabilize. Juxtaposition places words of two codes of equal size side by side, so A(n₁ + n₂, d₁ + d₂) ≥ min(A(n₁, d₁), A(n₂, d₂)). It searches sizes below 2^64 and attains the Plotkin bound throughout the Plotkin range, as in Levenshtein's theorem. Construction X uses nested BCH codes of length 255 and their extensions of length 256, with consecutive roots from α^0 or α^1. Each coset of the smaller code in the larger one receives a distinct word of a tail code from the table. It also evaluates Gilbert's greedy lower bound. The build retains the intermediate constructions needed to verify each published result. Source filters and unpublished drafts can suppress a claim if its parent bound is no longer available. Rebuilding after a literature update searches with the new data.

Upper bounds propagate from the enabled Brouwer, literature, and elementary sources. With odd-distance representatives, removing two coordinates allows a bound at distance `d - 2` to apply at distance `d`. At fixed distance, zero padding carries bounds to shorter lengths and partitioning by a coordinate gives a factor of two for each step to a longer length. An odd parent bound can strengthen shortening to `2U − 1` at odd length and even distance. The table links each strict improvement to its original bound. The release validator checks the resulting bounds against the lower bounds.

`data/delsarte_certificates.json` stores Delsarte certificates as `[n, d, constant, [[degree, coefficient], ...]]` at even distances. The build adds cubic and quartic certificates near half distance through length 512. It checks the coefficients and evaluates each Krawtchouk polynomial at every allowed even distance using integers. It computes the upper bound by dividing the value at zero by the constant term and rounding down. The browser uses these verified bounds under the Elementary bounds filter and shows the polynomial in the cell details.

`data/delsarte_cw_certificates.json` uses the same format for Delsarte's bound with the extra constraints A_x ≤ A(n, d, x) on the distance distribution. The polynomial may be positive at some distances. Each positive value F(x) adds F(x) times a constant-weight cap computed from both Johnson recursions and Johnson's bound, before dividing by the constant term. The detail panel lists those distances and caps.

The certificates added in November 2026, for lengths up to 164, were found with a floating-point LP solver and then rounded to integers, so they need no solver at build time. The build checks them exactly. `tools/delsarte_certs.py` regenerates them, using SciPy and a table exported as CSV. The solver failed at many cells with small distance or length above about 100, so more improvements are possible with an exact or high-precision LP.

The improved Johnson bound uses constant-weight caps computed with both Johnson shortening recursions, complementation, and the constant-weight Plotkin bound. The browser applies the exact improved Johnson formula to the generated caps and displays both inputs.

`data/strengthened_lp_certificates.json` adds the large-distance inequalities in Theorems 9 and 10 of Mounits, Etzion, and Litsyn (2002) to the Delsarte and constant-weight constraints. The verifier combines the selected inequalities with nonnegative rational multipliers. It then applies the parity inequalities in Theorems 5 and 8 of Best et al. (1978) to exclude candidate sizes at the top of the certified interval. For sizes congruent to 2 modulo 4, it checks every possible even weight of the XOR of the codewords.

`data/schrijver_certificates.json` uses the matrix blocks of Schrijver (2005), equations (19) and (20). Each integer vector gives a linear inequality by testing the quadratic form of the specified positive semidefinite block. The verifier reconstructs the block coefficients and checks the combination exactly, accounting for residual coefficients with constant-weight caps. These certificates give upper bounds using a finite set of the semidefinite tests. Both new certificate files are checked without a numerical solver at build time.

`tools/schrijver_cutplane.py` generates Schrijver certificates with a cutting-plane LP. It adds eigenvectors of violated blocks as rank-one cuts, solves the dual LP, and refines the multipliers against exact residuals. It needs SciPy. In November 2026 it was run for lengths 29–38 at distances near n/3 to n/2. Cells with more than about 12 distances were too slow or numerically unstable, so a high-precision SDP solver could give further improvements.

Both files store `[n, d, denominator, [[kind, index, multiplier], ...]]`. The index selects a Krawtchouk degree (`k`), constant weight (`w`), or Mounits–Etzion–Litsyn inequality (`m`). The Schrijver file can also use triple-count constraints (`t` or `p`) and positive semidefinite block tests (`s`). A block test has index `[complement, block, parity, ...vector]`.
