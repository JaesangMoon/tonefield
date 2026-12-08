"""Build a static Netlify bundle, with same-origin API and image proxies."""
import os
from pathlib import Path
from shutil import copy2
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
backend = os.environ.get('BACKEND_URL', '').rstrip('/')
url = urlsplit(backend)
if url.scheme != 'https' or not url.hostname or url.username or url.password or url.path or url.query or url.fragment or any(c.isspace() for c in backend):
    raise SystemExit('Set BACKEND_URL to the HTTPS backend origin, e.g. https://YOUR-BACKEND.example.com (no path).')
site = os.environ.get('URL', '').rstrip('/')
if site and url.hostname == urlsplit(site).hostname:
    raise SystemExit('BACKEND_URL must point to FastAPI, not this Netlify site.')
dist = ROOT / 'dist'
(dist / 'static').mkdir(parents=True, exist_ok=True)
copy2(ROOT / 'web' / 'index.html', dist / 'index.html')
for name in ('app.js', 'style.css', 'shopping-journey.svg'):
    copy2(ROOT / 'web' / name, dist / 'static' / name)
(dist / '_redirects').write_text(
    f'/api/* {backend}/api/:splat 200!\n'
    f'/media/* {backend}/media/:splat 200!\n'
    '/* /index.html 200\n', encoding='utf-8')
print('Netlify frontend built in dist/. Configure APP_ORIGIN on FastAPI to match the production frontend URL.')
