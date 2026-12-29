# Site checks and integration points

This folder is not published. GitHub Pages builds this repository with Jekyll, which skips
paths that start with `_`. Do not add `.nojekyll` without first moving this folder out of
the published tree (a test guards this).

## Checks

Run from the repository root.

| Command | What it checks | Needs |
|---|---|---|
| `python3 _tests/test_site.py` | Routes, sitemap/robots, local assets, internal links and fragments, metadata, heading order, public-status claims, locked phrases, regressions | Python 3 (standard library) |
| `node _tests/render_audit.mjs . <out-dir> / /start-reading/ /book-club/ /no-such-page` | Renders each page at 1366, 390 and 320 px, normal and 200% root-font scaling; checks every text element doubles, overflow and heading word breaks. Keyboard traversal runs at every view, including the reduced-viewport/DPR approximation of desktop page zoom. Checks outer-frame focus only, reduced motion and offline local bytes. Exits 1 on a regression. External requests are blocked. | Node 18+, Playwright with Chromium (or `BROWSER_EXECUTABLE_PATH` pointing to local Chrome) |
| `node _tests/reader_interactions.mjs .` | Reading and book club behavior: answers and scroll position survive slow images, scene switches keep visible keyboard focus, Back returns the earlier scene, leaving clears answers, and typed answers print with scripts on and off. External requests are blocked. | Same as the rendered audit |
| `python3 _tests/check_external.py` | One read-only GET per external destination. Reports `OK`, `BROKEN` (the destination answered 4xx/5xx) `INCONCLUSIVE` (Substack 403), or `NETWORK-BLOCKED` (the check never reached it; not evidence of a broken link). | Network access to the destinations |
| `python3 _tests/make_preview.py <out-dir>` | Builds a relative-path copy with a "review preview" banner for owner review. Never deployed. | Python 3 |
| `python3 _tests/test_preview.py` | Rejects checkout/ancestor and existing-directory destinations without changing files; checks a new preview is usable. | Python 3 |
| `python3 _tests/check_routing.py [--json out.json] [--strict]` | Live and read-only: follows every redirect hop for http/https apex, www and github.io (home, /start-reading/, /book-club/, sitemap, robots, a missing path, query strings); checks permanent hops ending at the same path on https://www, no downgrade or loop, the custom 404, sitemap XML and robots text, assets, reading links, publication and embed. With `GITHUB_TOKEN` it also reads the Pages settings. Also runs as the "Routing check" workflow. A restricted network (a proxy answering 403) is not evidence about the site. | Network access; Python 3 |

None of these submit the signup form, send email, or contact any purchase system.
Root-font scaling is not real browser text-only zoom. Reduced viewport/DPR is not
actual browser page zoom. Neither checks the live cross-origin form or a real device.
The preview helper refuses any existing output directory; choose a fresh path.

## Integration points

**Opening and discussion.** The reading overview starts with the free prologue, then Chapter 1. The homepage button opens the crate excerpt at /start-reading/#read-crate. Both illustrated scenes link to the corresponding questions under /book-club/. Preserve the plain /start-reading/ path for incoming links. Keep the signup iframe and fallback. Before adding a new chapter, verify its public destination, approval and order. Update the route checks and VERIFIED_POSTS together. A 403 on an automated Substack request needs a separate reader check.

**Page weight.** Keep the existing 80,000-byte limit for HTML, styles, scripts and the original illustration. Only the two scene WebPs have a separate allowance of less than 400,000 bytes each and less than 720,000 combined. Screens up to 640 CSS pixels wide load the 780-pixel copies instead, which must stay under 200,000 bytes combined. Sharing images are metadata, not in-page downloads. The browser test reports actual requests separately.

**Review copy.** The preview helper copies all three pages and the 404, disables the remote form and adds noindex. Run the rendered audit from the source folder, with external requests blocked as in the script. Try the AA control, both directions between scenes and questions, local answer clearing and reload. Do not submit a form during these checks.

**Approved artifacts (home page, Mot Snilloc section).** The site has no purchase links.
Add a product destination only when all three exist: owner publication approval, a live
listing URL, and a completed test purchase with download and file-open check. A product
entry says exactly what the buyer gets. The purchase-language test in `test_site.py` will
fail until it is deliberately updated for that product. Review packages are never linked
as downloads.

**Analytics.** None is installed. Adding tracking needs its own authorization and a
privacy review first.
