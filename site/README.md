# Aegis landing page

A static page with no build step, no third-party requests, no cookies and no analytics. It is
deployed to GitHub Pages by `.github/workflows/site.yml` on every push to `main` that
touches this folder.

| File | What it is |
|---|---|
| `index.html` | The landing page |
| `privacy.html` | Privacy policy (**draft**: review it before launch) |
| `styles.css` | All styles; light and dark themes from the tokens at the top |
| `main.js` | Places the amber mark on the caught statement line |
| `assets/demo.mp4`, `assets/demo-phone.mp4` | Demo video, wide and 4:5 (phones). Written by `../marketing/video/pipeline/build_video.py`; don't edit by hand |
| `assets/` | Icon, social image, guilloche pattern, self-hosted fonts (OFL licences included) |

## Preview locally

```bash
cd site && python3 -m http.server 8790
# open http://127.0.0.1:8790/
```

## Before launch

1. **Pages.** Repo Settings → Pages → Source: GitHub Actions. The site then lives at
   `https://parul6695.github.io/aegis-finance/`.
2. **Custom domain (optional).** Add it in Settings → Pages and a `CNAME` file here. Then
   update the absolute `og:url` and `og:image` addresses in `index.html`.
