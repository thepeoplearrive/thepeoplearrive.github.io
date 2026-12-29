"""Build a self-contained review preview of the site in a separate folder.

Run from the repository root:  python3 _tests/make_preview.py <out-dir>

The live site uses root-relative paths (/css/site.css). Hosts that serve the preview from
a sub-path need relative paths, so this copies the public files, rewrites local paths,
and adds a visible "review preview" banner. The output is for owner review only; it is
never deployed and is not committed.
"""
import os
import re
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PAGES = ['index.html', 'start-reading/index.html', 'book-club/index.html', '404.html']
BANNER = ('<aside class="wrap"><strong>Review preview of a proposed change.</strong> '
          'Not the live site. The signup form is disabled here.</aside>')


def relativize(html, depth):
    up = '../' * depth
    def fix(m):
        attr, path = m.group(1), m.group(2)
        if path.startswith('//'):
            return m.group(0)
        target, _, frag = path.lstrip('/').partition('#')
        if target == '' or target.endswith('/'):
            target += 'index.html'
        if frag:
            target += '#' + frag
        return f'{attr}="{up}{target}"'
    return re.sub(r'(href|srcset|src)="(/[^"]*)"', fix, html)


def main(out):
    # Never remove a caller-supplied directory, including a checkout or its parent.
    out = os.path.realpath(out)
    root = os.path.realpath(ROOT)
    if os.path.commonpath([out, root]) == out:
        raise ValueError('Preview destination must not be the checkout or its ancestor')
    if os.path.lexists(out):
        raise ValueError('Preview destination already exists; choose a new directory')
    for rel in PAGES:
        depth = rel.count('/')
        with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
            html = f.read()
        html = relativize(html, depth)
        # Keep the review copy out of search and prevent a live form in QA.
        if '<meta name="robots"' not in html:
            html = html.replace('<head>', '<head>\n<meta name="robots" content="noindex,nofollow">', 1)
        html = re.sub(r'<iframe class="signup"[^>]*></iframe>',
                      '<p>Signup form disabled for review.</p>', html)
        html = html.replace('<body>', '<body>\n' + BANNER, 1)
        dest = os.path.join(out, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, 'w', encoding='utf-8') as f:
            f.write(html)
    for d in ('css', 'js'):
        shutil.copytree(os.path.join(ROOT, d), os.path.join(out, d))
    os.makedirs(os.path.join(out, 'img'))
    for name in ('tpa-title-burst-800.webp', 'favicon-64.png', 'apple-touch-icon-180.png',
                 'crate.webp', 'sign.webp', 'crate-780.webp', 'sign-780.webp'):
        shutil.copy(os.path.join(ROOT, 'img', name), os.path.join(out, 'img', name))
    print(f'preview written to {out}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'preview-out')
