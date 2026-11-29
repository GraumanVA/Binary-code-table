# Publishing the atlas

The [GitHub Pages workflow](../.github/workflows/pages.yml) builds and validates the table, runs the tests, and deploys `dist/` from the repository’s default `main` or `master` branch. In the repository’s **Settings → Pages → Build and deployment**, choose **GitHub Actions** as the source. Then run the workflow or push a commit to the default branch.

After deployment, check the table, a cell’s details, CSV export, and the editor at the URL reported by the workflow. The editor saves drafts in the contributor’s browser. A maintainer applies the exported bundle and commits the resulting data changes to publish them.

## Search engines

The interactive table computes its bounds in the browser, and links such as `#A-30-19` are not separate pages to search engines. The build therefore also writes a static layer into `dist/`:

| Path | Contents |
| --- | --- |
| `d/` and `d/<d>/` | One plain table per odd distance d, listing every length n with both bounds, the status, and the methods. Each page also covers distance d + 1 through A(n,d) = A(n+1,d+1). |
| `A/<n>/<d>/` | One page per cell with 3 ≤ d ≤ n ≤ 64 and odd d, with both derivations and their references. |
| `downloads/bounds.csv` | The same file as in the data release. |
| `sitemap.xml` | Every static page and the landing page. |

The landing page gets a canonical URL and schema.org `Dataset` markup pointing to the CSV. Google Dataset Search reads that markup. Its creator and URL come from `CITATION.cff`. A `doi` field added there also appears in the markup. The pages are generated from the same bounds and derivations as the data release, so they always match it. The offline edition omits them.

GitHub project sites are served under a subpath, so a `robots.txt` would be ignored there. After deploying, submit `https://graumanva.github.io/Binary-code-table/sitemap.xml` in Google Search Console (the site is already verified there) and in Bing Webmaster Tools. You can check the markup with Google's Rich Results Test.

## Other static hosts and offline use

Run `python -m atlas build`, then publish the complete `dist/` directory. Asset and data URLs are relative, so the site works under a repository subdirectory. Keep all files from the same build together. The build removes stale files from `dist/`.

Open `build/coding_bounds.html` directly for the standalone table. It embeds its data and calculations. The full editor runs on the hosted site or through `python -m atlas serve`.

## Release packages

Run `python -m atlas package` to write these files under `build/release/`.

| File | Contents |
| --- | --- |
| `github-pages-source.zip` | Source, data, tests, documentation, and the Pages workflow. |
| `github-pages-site.zip` | The built static site. |
| `SHA256SUMS` | Checksums for the ZIP files. |

Keep a copy of the complete site package for any historical snapshot you need to reproduce.

## Data releases

A data release lets others use and check the bounds without running the site. Build first, then export:

```sh
python -m atlas build
python -m atlas export --release 2026.11.29
```

The export reads `build/coding_bounds_seed.json` from the last build and writes `build/release/data/`:

| File | Contents |
| --- | --- |
| `bounds.csv` | Every 1 ≤ d ≤ n ≤ 512 with exact decimal lower and upper bounds, status, the equivalent odd cell, method names, and reference keys. |
| `provenance.json` | One entry per odd cell. Each lower and upper derivation names its method, witness or certificate, parent cells, and references. |
| `certificates/` | The certificate files from `data/`, the generated low-degree Delsarte certificates, and the improved Johnson caps. |
| `references.bib` | Every reference key used in the release. |
| `metadata.json` | Release version, site snapshot, git commit and whether the tree was dirty, source dates, counts, and licenses. |
| `README.md`, `LICENSE`, `NOTICE.md`, `CITATION.cff` | Release notes and the repository's license and citation files. |
| `SHA256SUMS` | Checksums of every other file. |

The export then runs `python -m atlas verify-release build/release/data`. That check uses only the release files and this package's verifiers. It confirms the checksums and that lower ≤ upper with the parity identity holding. Every reference must resolve. Every upper derivation is re-verified: certificates exactly, elementary bounds recomputed, and propagation steps checked against their parent cells. For lower bounds it checks parent cells and shortening steps. Imported and literature lower bounds are attributed, not re-proved.

To publish a release:

1. Commit all data changes so that `metadata.json` records a clean commit (`git_dirty: false`).
2. Let the GitHub Actions workflow pass the full test suite.
3. Run `python -m atlas build`, `python -m atlas export --release VERSION` and `python -m atlas package`.
4. Tag the commit, for example `git tag v2026.11.29`, and push the tag.
5. Create a GitHub release for the tag. Attach the files from `build/release/data/` (or a ZIP of that folder) together with the source and site ZIPs and their `SHA256SUMS`.
6. If the repository is linked to Zenodo, the release is archived with a DOI. Add the DOI and version to `CITATION.cff` for the next release.
7. Before the first public data release, confirm the reuse terms for the third-party values listed in `NOTICE.md`, and choose a license for your own data if you want one. Record it in `metadata.json` by editing `licenses` in `atlas/export.py`.
