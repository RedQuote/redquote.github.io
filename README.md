# 红宝书 / RedQuote — 官方网站

Static, bilingual (Simplified Chinese + English) information site for the RedQuote (红宝书) iPhone and iPad app. It presents product facts, the privacy policy (version 2.0, effective 2026-12-17), and support FAQs.

- Plain HTML and one CSS file; no build step.
- No client-side JavaScript: language switching uses static links, navigation uses anchors, and dark mode follows `prefers-color-scheme`.
- No external fonts, images, scripts, analytics, CDNs, or third-party resources. Outbound links are limited to the public GitHub Issues page and Apple's Privacy Policy.
- App release status: **in preparation** (发布准备中). The site does not claim App Store availability.

## Files

| Path | Purpose |
| --- | --- |
| `index.html` | Chinese home |
| `en/index.html` | English home |
| `privacy.html` | Chinese privacy policy (v2.0, 2026-12-17) |
| `en/privacy.html` | English privacy policy (v2.0, 2026-12-17) |
| `support.html` | Chinese support and FAQ |
| `en/support.html` | English support and FAQ |
| `404.html` | Bilingual not-found page (root-relative paths) |
| `styles.css` | Shared design system, responsive layout, light/dark themes |
| `.nojekyll` | Tells GitHub Pages to serve files as-is |
| `.github/workflows/pages.yml` | GitHub Pages deployment workflow |
| `scripts/check_site.py` | Offline validation script |
| `README.md` | This file |

## Local preview

No installation or build is needed. From this directory, start a local static server:

```bash
python3 -m http.server 8000
```

Then open:

- Chinese home: `http://localhost:8000/`
- English home: `http://localhost:8000/en/`
- Privacy policy: `http://localhost:8000/privacy.html` or `/en/privacy.html`
- Support: `http://localhost:8000/support.html` or `/en/support.html`

A local server is recommended because `404.html` uses root-relative paths. There is no client-side routing.

## Validation

```bash
python3 scripts/check_site.py
```

The script is offline and uses only the Python 3 standard library. It checks:

- required files, HTML tag balance, one `h1` per page, `lang` attributes, landmarks, and skip links;
- that every local `href`/`src` and fragment resolves, including root-relative 404 links;
- external URLs are limited to the documented public channels; no scripts, fonts, images, iframes, forms, analytics, or CSS network imports;
- bilingual pairs, reciprocal `hreflang` alternates, and header language switches;
- privacy policy version/date, all 12 required sections, and required disclosures in both languages;
- support FAQ topics, product facts on both home pages, and pending-release wording;
- GitHub Pages workflow triggers, permissions, concurrency, environment, actions, and artifact path;
- no unfinished tokens, fabricated contact details, App Store URLs, or out-of-scope files;
- WCAG AA contrast for the palette's text/background pairs in light and dark themes;
- decorative stars are hidden from assistive technology and the inline SVG emblem appears only in the header and footer.

It exits with status 0 when every check passes.

## Deploy to GitHub Pages

The workflow in `.github/workflows/pages.yml` deploys the repository root with GitHub Actions. The contents of this directory are intended to be pushed as the root of the dedicated public repository `RedQuote/redquote.github.io` on the `main` branch (not served from a nested subfolder).

1. Push these files to the root of `main`.
2. In the repository's **Settings → Pages**, set **Build and deployment → Source** to **GitHub Actions** if it is not already set.
3. Push to `main` or run **Actions → Deploy static site to GitHub Pages → Run workflow**.
4. The workflow runs the offline validation, uploads the root (`path: '.'`), and deploys the `github-pages` environment. The concurrency group `pages` never cancels an in-progress deployment.

## Editorial and privacy notes

- Keep both languages materially equivalent when editing.
- Privacy policy changes must update the version and effective date in both languages and in the footer of every page.
- The only public contact channel is GitHub Issues (`https://github.com/RedQuote/redquote.github.io/issues`). Do not add email addresses, phone numbers, mailing addresses, or forms.
- Do not add App Store download links or availability claims while the release is in preparation.
- The emblem is a simple geometric inline SVG (double gold border + star). It must appear only in the header and footer, and it is decorative (`aria-hidden="true"`).
