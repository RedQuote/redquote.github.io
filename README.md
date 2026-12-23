# 红宝书 / RedQuote — 官方网站

Static, bilingual (Simplified Chinese + English) information site for the RedQuote (红宝书) iPhone, iPad and HarmonyOS app. It presents product facts, the privacy policy (version 2.1, effective 2026-12-19), and support FAQs.

- Plain HTML and one CSS file; no build step.
- No third-party frameworks: language switching uses static links, navigation uses anchors, and dark mode follows `prefers-color-scheme`. Indexable pages include declarative `<script type="application/ld+json">` structured data, all HTML pages include Google Analytics (`G-N8NSTY38PQ`) for website traffic measurement (the mobile app itself remains completely offline with zero analytics), and the two home pages include a minimal inline HarmonyOS User-Agent redirect (`?noredirect=1` disables it) to Huawei AppGallery.
- No external fonts, images, CDNs, or ad networks. The only contact address is vibesoft.dev@gmail.com.
- Each indexable page declares an absolute canonical URL, `robots` / `keywords` / `author` metadata, Open Graph / Twitter summary metadata, declarative JSON-LD structured data (`SoftwareApplication`, `FAQPage`, `BreadcrumbList`), and absolute `hreflang` alternates on `https://redquote.github.io/`, accompanied by `robots.txt` and a bilingual `sitemap.xml`.
- The iOS privacy policy and support FAQ truthfully describe the exact local data inventory, accurate draw probabilities (first draw 1/473; later draws exclude the previous card and use 1/472), optional native iCloud key-value sync (controlled by system settings), device-local permission/reminder/IAP boundaries, and the fact that the app currently has no separate in-app button to delete iCloud key-value snapshots.
- App release status: **HarmonyOS is live on Huawei AppGallery** (`https://appgallery.huawei.com/app/detail?id=cn.rickytan.redquote`); **iOS / iPadOS is in preparation** (发布准备中). The site does not claim App Store availability.

## Files

| Path | Purpose |
| --- | --- |
| `index.html` | Chinese home |
| `en/index.html` | English home |
| `privacy.html` | Chinese privacy policy (v2.1, 2026-12-19) |
| `en/privacy.html` | English privacy policy (v2.1, 2026-12-19) |
| `support.html` | Chinese support and FAQ |
| `en/support.html` | English support and FAQ |
| `404.html` | Bilingual not-found page (root-relative paths) |
| `robots.txt` | Crawler directives and sitemap declaration |
| `sitemap.xml` | Bilingual sitemap with `xhtml:link` `hreflang` alternates |
| `styles.css` | Shared design system, responsive layout, light/dark themes |
| `.well-known/apple-app-site-association` | iOS Universal Links for the exact root path only. Keep privacy, support and language pages on the web. |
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

- an exact allowlist of the 15 expected site files (no extra environment, source, or credential files), HTML tag balance, one `h1` per page, `lang` attributes, landmarks, and skip links;
- canonical links, `robots.txt`, bilingual `sitemap.xml`, `robots` / `keywords` / `author` meta tags, declarative JSON-LD structured data, Open Graph / Twitter metadata, and absolute `hreflang` alternates;
- that every local `href`/`src` and fragment resolves, including root-relative 404 links;
- external URLs are limited to the documented public channels; no scripts, fonts, images, iframes, forms, analytics, or CSS network imports;
- bilingual pairs, reciprocal `hreflang` alternates, and header language switches;
- privacy policy version/date, all 12 required sections, local-data-inventory / iCloud-deletion / draw-probability / rights disclosures in both languages;
- support FAQ topics, product facts on both home pages, and pending-release wording;
- GitHub Pages workflow triggers, permissions, concurrency, environment, actions, and artifact path;
- no unfinished tokens, fabricated contact details, App Store URLs, or out-of-scope files;
- WCAG AA contrast for the palette's text/background pairs in light and dark themes, and a visible `main:focus` indicator for skip-link navigation;
- decorative stars are hidden from assistive technology and the landing pages use local inline SVGs for the emblem, platform icons and page lines.

It exits with status 0 when every check passes.

## Deploy to GitHub Pages

The workflow in `.github/workflows/pages.yml` deploys the repository root with GitHub Actions. The contents of this directory are intended to be pushed as the root of the dedicated public repository `RedQuote/redquote.github.io` on the `main` branch (not served from a nested subfolder).

1. Push these files to the root of `main`.
2. In the repository's **Settings → Pages**, set **Build and deployment → Source** to **GitHub Actions** if it is not already set.
3. Push to `main` or run **Actions → Deploy static site to GitHub Pages → Run workflow**.
4. The workflow runs the offline validation, uploads the root (`path: '.'`), and deploys the `github-pages` environment. The concurrency group `pages` never cancels an in-progress deployment.

## Editorial and privacy notes

- Keep both languages materially equivalent when editing.
- Privacy policy changes must update the version and effective date in both languages and in the footer of every page. If a material change requires users to re-consent, also bump `RQPrivacyNoticeVersion` / `AppContract.privacyNoticeVersion` and the policy version/date together.
- Keep the iCloud deletion wording accurate: the app has no release in-app cloud-delete button, so do not promise app-side deletion or claim Apple's storage controls always erase key-value snapshots.
- Support and privacy inquiries go to vibesoft.dev@gmail.com.
- Do not add App Store download links or availability claims while the release is in preparation.
- The emblem is a simple geometric inline SVG (double gold border + star). It must appear only in the header and footer, and it is decorative (`aria-hidden="true"`).
