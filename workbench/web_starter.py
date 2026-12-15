"""Build a dependency-free-at-runtime starter from a bundled React / Query distribution."""
import gzip
import html
import json
from pathlib import Path
import re

ASSETS = Path(__file__).with_name('web-runtime')


def starter(prompt):
    match = re.search(r'''(?i)\b(?:say[s]?|display[s]?|show[s]?|render[s]?|print[s]?)\s+["“']?(.+?)(?=["”']?(?:,?\s+(?:and|then|in the browser)\b|[.?!,]*$))''', prompt)
    message = match[1].strip() if match and not match[1].lower().startswith('me ') else 'Hello World'
    vendor = gzip.decompress((ASSETS/'vendor.js.gz').read_bytes())
    source = '''const { createElement: h, createRoot, QueryClient, QueryClientProvider, useQuery } = StudioWeb;
const client = new QueryClient();

function App() {
  const greeting = useQuery({
    queryKey: ['greeting'],
    queryFn: async () => MESSAGE,
    staleTime: Infinity
  });
  return h('h1', null, greeting.data ?? 'Loading…');
}

createRoot(document.getElementById('root')).render(
  h(QueryClientProvider, { client }, h(App))
);
'''.replace('MESSAGE', json.dumps(message).replace('<',r'\u003c')).encode()
    page = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(message)}</title>
<style>body{{margin:0;display:grid;place-items:center;min-height:100vh;background:#112320;color:#b6f6d9;font:clamp(1rem,3vw,2rem) system-ui;text-align:center}}</style>
</head><body><main id="root"></main>
<script src="vendor.js"></script><script src="app.js"></script></body></html>
'''.encode()
    package = dict(name='tackhammer-web', private=True, scripts={'build':'node --check vendor.js && node --check app.js','test':'node --test'})
    return {'index.html':page,'app.js':source,'vendor.js':vendor,
            'package.json':(json.dumps(package,indent=2)+'\n').encode(),
            'THIRD_PARTY.txt':(ASSETS/'LICENSES.txt').read_bytes()}


def preview(files):
    import site_preview
    page = files['index.html']
    for name in ('vendor.js','app.js'):
        code = files[name]
        if b'</script' in code.lower():
            raise ValueError('Cannot inline script safely.')
        page = page.replace(f'<script src="{name}"></script>'.encode(), b'<script>'+code+b'</script>')
    return site_preview.serve(page, scripts=[files['vendor.js'], files['app.js']])
