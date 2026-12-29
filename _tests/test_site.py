"""Static checks for the site. Standard library only; no network.

Run from the repository root:  python3 _tests/test_site.py

Covers routes, local assets, internal links and fragments, metadata, public-status
claims (what the site may and may not say), locked phrases, and regressions from
earlier versions of the page.
"""
import json
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlparse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ORIGIN = 'https://www.thepeoplearrive.com'
SUBSTACK = 'thepeoplearrive.substack.com'

# Public routes -> source file. 404.html is served by GitHub Pages for unknown paths.
PAGES = {
    '/': 'index.html',
    '/start-reading/': 'start-reading/index.html',
    '/book-club/': 'book-club/index.html',
}
ERROR_PAGE = '404.html'
ALL_HTML = list(PAGES.values()) + [ERROR_PAGE]

# Locked phrases (docs/BRAND.md "Immutable Elements" in the canonical repository).
HERO_PHRASE = 'Story is protocol.'
THREE_BODY = ('The Adventures taught it. The Playbook holds it. '
              'The People Arrive is what happens when enough of us share it.')

# Free Book I installments linked from this site: the prologue, then Chapter 1.
VERIFIED_POSTS = {
    'https://thepeoplearrive.substack.com/p/they-expected-fire': 'They Expected Fire',
    'https://thepeoplearrive.substack.com/p/the-day-the-coupons-died': 'The Day the Coupons Died',
}

# Retain the original HTML/CSS/JS and image budget. Only these two additional
# scene illustrations get a separate allowance, even when both load.
LOCAL_BYTE_BUDGET = 80_000
SCENE_ART = ('/img/crate.webp', '/img/sign.webp')
# Phones get these smaller copies of the same art instead.
PHONE_ART = {'/img/crate.webp': '/img/crate-780.webp', '/img/sign.webp': '/img/sign-780.webp'}
PHONE_ART_BUDGET = 200_000


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []          # (tag, attrs dict)
        self.ids = set()
        self.text = []
        self.title = ''
        self._in_title = False
        self._skip = 0          # inside <script>/<style>
        self.headings = []      # (level, text)
        self._heading = None
        self.comments = []
        self.structured = []
        self._json_ld = False
        self.articles = {}
        self._article = None
        self.anchors = []
        self._anchor = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag == 'a':
            self._anchor = (a.get('href'), len(self.text))
        if tag == 'article':
            self._article = self.articles.setdefault(a.get('id'), [])
        if self._article is not None:
            self._article.append((tag, a))
        if tag == 'script':
            self._json_ld = a.get('type') == 'application/ld+json'
        if 'id' in a:
            self.ids.add(a['id'])
        if tag == 'title':
            self._in_title = True
        if tag in ('script', 'style'):
            self._skip += 1
        if re.fullmatch(r'h[1-6]', tag):
            self._heading = [int(tag[1]), '']

    def handle_endtag(self, tag):
        if tag == 'a' and self._anchor:
            href, start = self._anchor
            self.anchors.append((href, ' '.join(' '.join(self.text[start:]).split())))
            self._anchor = None
        if tag == 'article':
            self._article = None
        if tag == 'script':
            self._json_ld = False
        if tag == 'title':
            self._in_title = False
        if tag in ('script', 'style'):
            self._skip -= 1
        if self._heading and tag == f'h{self._heading[0]}':
            self.headings.append((self._heading[0], ' '.join(self._heading[1].split())))
            self._heading = None

    def handle_data(self, data):
        if self._json_ld:
            self.structured.append(json.loads(data))
        if self._in_title:
            self.title += data
        if self._skip:
            return
        self.text.append(data)
        if self._heading:
            self._heading[1] += data

    def handle_comment(self, data):
        self.comments.append(data)

    def visible_text(self):
        return ' '.join(' '.join(self.text).split())

    def find(self, tag, **attrs):
        return [a for t, a in self.tags if t == tag and all(a.get(k) == v for k, v in attrs.items())]


def parse(rel):
    p = Page()
    with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
        p.feed(f.read())
    return p


def resolve_local(path):
    """Map a site path to a file the way GitHub Pages would, or None."""
    path = path.split('#')[0].split('?')[0]
    if not path.startswith('/'):
        return None
    full = os.path.join(ROOT, path.lstrip('/'))
    if path.endswith('/'):
        full = os.path.join(full, 'index.html')
    elif os.path.isdir(full):
        full = os.path.join(full, 'index.html')
    return full if os.path.isfile(full) else None


def links(page):
    out = []
    for tag, a in page.tags:
        for attr in ('href', 'src', 'srcset'):
            if attr in a and a[attr] is not None:
                out.append((tag, attr, a[attr]))
    return out


class Routes(unittest.TestCase):
    def test_route_files_exist(self):
        for route, rel in PAGES.items():
            self.assertTrue(os.path.isfile(os.path.join(ROOT, rel)), route)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, ERROR_PAGE)))

    def test_cname_is_custom_domain(self):
        with open(os.path.join(ROOT, 'CNAME')) as f:
            self.assertEqual(f.read().strip(), 'www.thepeoplearrive.com')

    def test_sitemap_lists_exactly_the_public_pages(self):
        tree = ET.parse(os.path.join(ROOT, 'sitemap.xml'))
        ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
        locs = [e.text for e in tree.getroot().findall('s:url/s:loc', ns)]
        self.assertEqual(sorted(locs), sorted(ORIGIN + r for r in PAGES))
        for loc in locs:
            self.assertIsNotNone(resolve_local(urlparse(loc).path), loc)

    def test_robots_allows_and_points_to_sitemap(self):
        with open(os.path.join(ROOT, 'robots.txt')) as f:
            robots = f.read()
        self.assertIn('Allow: /', robots)
        self.assertNotIn('Disallow: /\n', robots)
        self.assertIn(f'Sitemap: {ORIGIN}/sitemap.xml', robots)

    def test_dev_files_are_not_published(self):
        # Jekyll (GitHub Pages default build) skips underscore paths, so tests stay out of the site.
        self.assertFalse(os.path.exists(os.path.join(ROOT, '.nojekyll')),
                         '.nojekyll would publish _tests/; exclude it some other way first')


class LocalAssetsAndLinks(unittest.TestCase):
    def test_every_local_reference_resolves_to_a_nonempty_file(self):
        for rel in ALL_HTML:
            for tag, attr, url in links(parse(rel)):
                u = urlparse(url)
                if u.scheme or url.startswith('#') or url.startswith('mailto:'):
                    continue
                target = resolve_local(url)
                self.assertIsNotNone(target, f'{rel}: {tag} {attr}={url}')
                self.assertGreater(os.path.getsize(target), 0, f'{rel}: zero-byte {url}')

    def test_internal_fragments_exist(self):
        for rel in ALL_HTML:
            page = parse(rel)
            self.assertEqual(len(page.ids), sum('id' in a for _, a in page.tags),
                             f'{rel}: duplicate id')
            for tag, attr, url in links(page):
                if attr != 'href' or urlparse(url).scheme:
                    continue
                if '#' not in url:
                    continue
                path, frag = url.split('#', 1)
                target_page = page if not path else parse(os.path.relpath(resolve_local(path), ROOT))
                self.assertIn(frag, target_page.ids, f'{rel}: missing #{frag} for {url}')

    def test_images_have_alt_and_dimensions(self):
        for rel in ALL_HTML:
            for img in parse(rel).find('img'):
                self.assertIn('alt', img, f'{rel}: {img.get("src")}')
                self.assertTrue(img.get('width') and img.get('height'), f'{rel}: {img.get("src")} lacks width/height')

    def test_iframes_have_titles_and_a_plain_link_fallback(self):
        for rel in ALL_HTML:
            page = parse(rel)
            frames = page.find('iframe')
            if rel in PAGES.values():
                self.assertIn('subscribe', page.ids, rel)
                self.assertTrue(page.find('a', href='#subscribe'), rel)
                self.assertEqual([f.get('src') for f in frames], [f'https://{SUBSTACK}/embed'], rel)
                for meta in page.find('meta', **{'http-equiv': 'Content-Security-Policy'}):
                    directives = [rule.strip() for rule in meta['content'].split(';')]
                    self.assertIn(f'frame-src https://{SUBSTACK}', directives, rel)
            for fr in frames:
                self.assertTrue(fr.get('title'), rel)
                self.assertEqual(fr.get('loading'), 'lazy', rel)
            if frames:
                self.assertIn((f'https://{SUBSTACK}/', 'Form not showing? Subscribe on Substack.'),
                              page.anchors, rel)

    def test_external_links_only_go_to_substack(self):
        for rel in ALL_HTML:
            for tag, attr, url in links(parse(rel)):
                u = urlparse(url)
                if u.scheme in ('http', 'https'):
                    self.assertEqual(u.scheme, 'https', url)
                    if tag == 'link' or (tag == 'meta'):
                        continue
                    self.assertEqual(u.netloc, SUBSTACK, f'{rel}: unexpected external host {url}')
                    if tag == 'a':
                        self.assertIn(url, {f'https://{SUBSTACK}/', *VERIFIED_POSTS}, rel)

    def test_local_weight_within_budget(self):
        for rel in ALL_HTML:
            total = os.path.getsize(os.path.join(ROOT, rel))
            illustrations = 0
            seen = set()
            for tag, attr, url in links(parse(rel)):
                if tag in ('img', 'link', 'script') and not urlparse(url).scheme:
                    target = resolve_local(url)
                    if target and target not in seen and (tag != 'link' or 'stylesheet' in str(parse(rel).find('link', href=url))):
                        seen.add(target)
                        size = os.path.getsize(target)
                        if tag == 'img' and url in SCENE_ART:
                            self.assertLess(size, 400_000, url)
                            illustrations += size
                        else:
                            total += size
            self.assertLess(total, LOCAL_BYTE_BUDGET, f'{rel}: {total} bytes')
            self.assertLess(illustrations, 720_000, f'{rel}: {illustrations} scene bytes')

    def test_phones_get_smaller_scene_art(self):
        self.assertLess(sum(os.path.getsize(resolve_local(p)) for p in PHONE_ART.values()), PHONE_ART_BUDGET)
        for rel in PAGES.values():
            page = parse(rel)
            sources = {a['srcset'] for t, a in page.tags if t == 'source' and a.get('media') == '(max-width:640px)'}
            self.assertEqual(sources, set(PHONE_ART.values()), rel)
            following = [(a.get('srcset'), page.tags[i + 1][1].get('src'))
                         for i, (t, a) in enumerate(page.tags) if t == 'source']
            self.assertEqual({(PHONE_ART[full], full) for full in SCENE_ART}, set(following), rel)

    def test_visits_to_substack_keep_their_source(self):
        for rel in PAGES.values():
            self.assertFalse(parse(rel).find('meta', name='referrer'), rel)


class Metadata(unittest.TestCase):
    def test_document_basics(self):
        for rel in ALL_HTML:
            with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
                raw = f.read()
            self.assertTrue(raw.startswith('<!doctype html>'), rel)
            self.assertIn('<html lang="en">', raw, rel)
            page = parse(rel)
            self.assertTrue(page.find('meta', charset='utf-8'), rel)
            self.assertTrue(page.find('meta', name='viewport'), rel)
            self.assertNotRegex(page.visible_text(), r'\b(?:class|id|href|src)="[^"]*">', rel)
            self.assertTrue(page.title.strip(), rel)
            self.assertEqual(len(page.find('main')), 1, rel)
            skip = page.find('a', **{'class': 'skip'})
            self.assertTrue(skip and skip[0]['href'] == '#main', rel)

    def test_public_pages_have_unique_titles_descriptions_and_canonicals(self):
        titles, descs = set(), set()
        share = {'/': '/img/tpa-title-burst-og.jpg', '/start-reading/': '/img/crate-share.jpg',
                 '/book-club/': '/img/sign-share.jpg'}
        for route, rel in PAGES.items():
            page = parse(rel)
            for meta in page.find('meta'):
                if meta.get('name', '').lower() in ('robots', 'googlebot', 'bingbot'):
                    self.assertNotRegex(meta.get('content', ''), r'(?i)\b(noindex|nofollow|none)\b', rel)
            desc = page.find('meta', name='description')
            self.assertEqual(len(desc), 1, rel)
            d = desc[0]['content']
            self.assertTrue(50 <= len(d) <= 160, f'{rel}: description length {len(d)}')
            self.assertNotIn(page.title, titles)
            self.assertNotIn(d, descs)
            titles.add(page.title)
            descs.add(d)
            canon = page.find('link', rel='canonical')
            self.assertEqual(len(canon), 1, rel)
            self.assertEqual(canon[0]['href'], ORIGIN + route, rel)
            og = {a.get('property'): a.get('content') for t, a in page.tags if t == 'meta' and a.get('property', '').startswith('og:')}
            self.assertEqual(og.get('og:url'), ORIGIN + route, rel)
            for key in ('og:title', 'og:description', 'og:image', 'og:image:alt', 'og:image:width', 'og:image:height'):
                self.assertTrue(og.get(key), f'{rel}: {key}')
            img = urlparse(og['og:image'])
            self.assertEqual(f'{img.scheme}://{img.netloc}', ORIGIN, rel)
            self.assertIsNotNone(resolve_local(img.path), og['og:image'])
            self.assertEqual(img.path, share[route], rel)
            twitter = page.find('meta', name='twitter:image')
            self.assertEqual([m.get('content') for m in twitter], [og['og:image']], rel)
            self.assertEqual(len(page.structured), 1, rel)
            graph = {item['@type']: item for item in page.structured[0]['@graph']}
            web = graph['WebPage']
            self.assertEqual((web['url'], web['name'], web['description'], web['image']),
                             (ORIGIN + route, page.title, d, og['og:image']), rel)
            self.assertEqual(web['about']['@id'], graph['Book']['@id'], rel)
            self.assertEqual(graph['Book']['author']['@id'], graph['Person']['@id'], rel)
            if route != '/':
                crumbs = graph['BreadcrumbList']['itemListElement']
                self.assertEqual([c['item'] for c in crumbs], [ORIGIN + '/', ORIGIN + route], rel)

    def test_error_page_is_not_indexed(self):
        page = parse(ERROR_PAGE)
        self.assertTrue(page.find('meta', name='robots', content='noindex'))
        self.assertFalse(page.find('link', rel='canonical'))
        # Served at arbitrary depths, so every local reference must be root-relative.
        for tag, attr, url in links(page):
            if not urlparse(url).scheme and not url.startswith('#'):
                self.assertTrue(url.startswith('/'), url)

    def test_one_h1_and_no_skipped_heading_levels(self):
        for rel in ALL_HTML:
            levels = [lvl for lvl, _ in parse(rel).headings]
            self.assertEqual(levels.count(1), 1, rel)
            self.assertEqual(levels[0], 1, rel)
            for prev, cur in zip(levels, levels[1:]):
                self.assertLessEqual(cur - prev, 1, f'{rel}: h{prev} -> h{cur}')

    def test_current_page_is_marked_in_navigation(self):
        for route in ('/start-reading/', '/book-club/'):
            nav = parse(PAGES[route]).find('a', **{'aria-current': 'page'})
            self.assertEqual([a['href'] for a in nav], [route])


class PublicStatusClaims(unittest.TestCase):
    """What the public site may claim, per the canonical publication records."""

    def text(self, rel):
        return parse(rel).visible_text()

    def test_locked_phrases_are_verbatim(self):
        home = self.text('index.html')
        self.assertIn(HERO_PHRASE, home)
        self.assertIn(THREE_BODY, home)
        self.assertIn('A novel by Mot Snilloc', home)

    def test_no_purchase_or_price_calls_to_action(self):
        banned = re.compile(r'gumroad|\bbuy\b|checkout|add to cart|order now|pre-?order|\$\s?\d|price|shop\b|store\b|download now', re.I)
        for rel in ALL_HTML:
            with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
                raw = f.read()
            # Comments document the integration point and may name the rule; strip them.
            raw = re.sub(r'<!--.*?-->', '', raw, flags=re.S)
            # Chapter 1 takes place in a grocery store. Exempt only the story's
            # specific phrases, leaving all commerce terms in force elsewhere.
            for phrase in ('One grocery store.', 'at a grocery store.', 'grocery store door',
                           'The store manager has put up a sign.', 'the grocery store manager has taped',
                           'wait for the store to fix the problem?', 'everyone in the store knew.',
                           'By two, the store was half-empty'):
                raw = raw.replace(phrase, '')
            self.assertIsNone(banned.search(raw), f'{rel}: {banned.search(raw)}')

    def test_no_release_dates_cadence_or_availability_promises(self):
        banned = re.compile(r'coming soon|available now|out now|launch(es|ing)?\b|every (week|tuesday|friday|month)|weekly|'
                            r'(?-i:\b(January|February|March|April|May|June|July|August|September|October|November|December)\b)|'
                            r'\b20(2[6-9]|3\d)\b|pre-?order|release date|this (fall|winter|spring|summer)', re.I)
        for rel in ALL_HTML:
            text = self.text(rel).replace('© 2026', '')
            if rel == PAGES['/start-reading/']:
                text = text.replace('this happened on a Tuesday in early October.', '')
            m = banned.search(text)
            self.assertIsNone(m, f'{rel}: {m}')

    def test_unpublished_bodies_are_described_as_in_development(self):
        for rel in ALL_HTML:
            t = self.text(rel)
            for body in ('Human Playbook', 'Adventures'):
                if body in t:
                    self.assertIn('in development', t.lower(), f'{rel}: {body} named without status')
            self.assertNotRegex(t, r'(Human Playbook|Adventures)[^.]*\b(is|are) (published|available|out)\b')

    def test_reading_path_is_prologue_then_chapter_one(self):
        page = parse('start-reading/index.html')
        t = page.visible_text()
        self.assertEqual(t.count('Published'), len(VERIFIED_POSTS))
        self.assertIn('The prologue and the first six chapters will be free.', t)
        for title in VERIFIED_POSTS.values():
            self.assertIn(title, t)
        self.assertLess(t.index('Prologue Published'), t.index('Chapter 1 Published'))
        posts = [a['href'] for a in page.find('a') if '/p/' in a.get('href', '')]
        prologue, chapter = VERIFIED_POSTS
        # Ordered opening links, then the prologue sample and two scene continuations.
        self.assertIn((prologue, 'Read the prologue'), page.anchors)
        self.assertIn((chapter, 'Read Chapter 1'), page.anchors)
        self.assertEqual(posts, [prologue, chapter, prologue, chapter, chapter])
        for rel in ALL_HTML:
            self.assertNotIn('dispatch-00', str(links(parse(rel))))

    def test_illustrated_reading_and_discussion_paths(self):
        home = parse('index.html')
        self.assertEqual(home.find('img')[0]['src'], '/img/tpa-title-burst-800.webp')
        self.assertTrue(home.find('a', href='/start-reading/#read-crate', **{'class': 'button'}))
        self.assertIn(('#subscribe', 'Get the free Ritual Sheet'), home.anchors)
        for scene in ('crate', 'sign'):
            self.assertTrue(home.find('a', href='/start-reading/#read-' + scene))
        chapter = list(VERIFIED_POSTS)[1]
        for rel in PAGES.values():
            lettering = [a['data-lettering'] for _, a in parse(rel).tags if 'data-lettering' in a]
            self.assertEqual(lettering, ['System error.\nWorking on it.'], rel)
        for route, prefix, other in [('/start-reading/', 'read', '/book-club/#guide-'),
                                     ('/book-club/', 'guide', '/start-reading/#read-')]:
            page = parse(PAGES[route])
            self.assertEqual(list(page.articles), [prefix + '-crate', prefix + '-sign'])
            for scene, art in zip(('crate', 'sign'), SCENE_ART):
                scene_id = f'{prefix}-{scene}'
                self.assertTrue(page.find('a', href='#' + scene_id, **{'data-scene': scene}))
                tags = page.articles[scene_id]
                self.assertEqual([a.get('data-key') for t, a in tags if t == 'article'], [scene])
                self.assertEqual([a.get('src') for t, a in tags if t == 'img'], [art])
                hrefs = [a.get('href') for t, a in tags if t == 'a']
                self.assertIn(other + scene, hrefs)
                self.assertIn(f'#{prefix}-' + ('sign' if scene == 'crate' else 'crate'), hrefs)
                self.assertIn(chapter, hrefs)
                if prefix == 'guide':
                    self.assertEqual(sum(t == 'li' for t, _ in tags), 3)
                    self.assertEqual([a.get('id') for t, a in tags if t == 'textarea'], ['note-' + scene])

    def test_book_one_is_not_claimed_published(self):
        for rel in ALL_HTML:
            self.assertNotRegex(self.text(rel), r'Book I (is|has been) (published|available|out)')

    def test_no_internal_or_private_material(self):
        banned = re.compile(r'third thing|canon|governance|owner approval|andrea|sunset walk of life|repository|'
                            r'manuscript|bloom map|guild|node \d|LD-\d|draft(ed)? dispatch', re.I)
        for rel in ALL_HTML:
            m = banned.search(self.text(rel))
            self.assertIsNone(m, f'{rel}: {m}')

    def test_bobbyx_is_not_presented_as_narrator_or_speaker(self):
        for rel in ALL_HTML:
            self.assertNotRegex(self.text(rel), r'(?i)bobbyx (says|narrat|tells|speaks|writes|invites)')

    def test_no_unverified_contact_or_social_destinations(self):
        for rel in ALL_HTML:
            with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
                raw = f.read()
            self.assertNotRegex(raw, r'(?i)mailto:|instagram|twitter\.com|x\.com/|threads\.net|facebook')


class Regressions(unittest.TestCase):
    def raw(self, rel):
        with open(os.path.join(ROOT, rel), encoding='utf-8') as f:
            return f.read()

    def test_private_preview_labels_are_absent(self):
        files = set(ALL_HTML)
        for rel in PAGES.values():
            for tag, _, url in links(parse(rel)):
                if tag in ('script', 'link') and url.endswith(('.js', '.css')) and url.startswith('/'):
                    files.add(url.lstrip('/'))
        for rel in sorted(files):
            self.assertNotRegex(self.raw(rel), r'(?i)private preview|\.chatgpt\.site\b', rel)

    def test_no_popup_or_new_window_scripts(self):
        for rel in ALL_HTML:
            self.assertNotIn('window.open', self.raw(rel))
            self.assertNotIn('/popup', self.raw(rel))
            self.assertNotIn('target="_blank"', self.raw(rel))

    def test_no_broken_or_heavy_legacy_assets(self):
        for rel in ALL_HTML:
            r = self.raw(rel)
            self.assertNotIn('fiber-paper.png', r)
            self.assertNotIn('ritual-kitchen-signal', r)
            self.assertNotIn('dispatch-001-boot-sequence', r)
            self.assertNotRegex(r, r'<img[^>]+tpa-title-burst\.webp')
            self.assertNotIn('thepeoplearrive.github.io', r)

    def test_stylesheet_keeps_focus_reduced_motion_and_mobile_rules(self):
        css = self.raw('css/site.css')
        self.assertIn('a:focus-visible', css)
        self.assertIn('iframe:focus', css)
        self.assertIn('.signup.has-focus', css)  # ring around the embed while it holds focus
        self.assertIn("classList.toggle('has-focus'", self.raw('js/site.js'))
        self.assertIn('.skip:focus-visible { outline-color:var(--signal); }', css)
        self.assertIn('prefers-reduced-motion:reduce', css)
        self.assertIn('@media (max-width:50rem)', css)
        self.assertIn('overflow-wrap:break-word', css)
        self.assertRegex(css, r'Georgia')  # owner decision 2026-09-30: keep Georgia/Arial

    def test_plain_brand_footer(self):
        for rel in ALL_HTML:
            r = self.raw(rel)
            self.assertIn('The People Arrive</span>', r)
            self.assertNotIn('a brand of', r)


if __name__ == '__main__':
    result = unittest.main(exit=False, verbosity=2).result
    sys.exit(0 if result.wasSuccessful() else 1)
