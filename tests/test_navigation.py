"""Build real pages to verify the state/time navigation and publishing boundary."""
from html.parser import HTMLParser
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote
import shutil
import unittest
import xml.etree.ElementTree as ET

from check_site import Document, check
from hugo_helpers import ROOT, BASE, build_site, create_content


class Navigation(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.groups = {}
        self.group = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'nav':
            self.group = attrs.get('class')
            if self.group:
                self.groups[self.group] = []
        if tag == 'a' and self.group:
            self.groups[self.group].append(attrs)

    def handle_endtag(self, tag):
        if tag == 'nav':
            self.group = None


class PageHeading(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.title = self.heading = self.eyebrow = self.shared_title = ''
        self.in_title = self.in_heading = self.in_english = self.in_eyebrow = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'title':
            self.in_title = True
        elif tag == 'h1':
            self.in_heading = True
        elif tag == 'span' and self.in_heading:
            self.in_english = True
        elif tag == 'p' and attrs.get('class') == 'eyebrow':
            self.in_eyebrow = True
        elif tag == 'meta' and attrs.get('property') == 'og:title':
            self.shared_title = attrs['content']

    def handle_endtag(self, tag):
        if tag == 'title': self.in_title = False
        elif tag == 'h1': self.in_heading = False
        elif tag == 'span': self.in_english = False
        elif tag == 'p': self.in_eyebrow = False

    def handle_data(self, data):
        if self.in_title: self.title += data
        if self.in_heading and not self.in_english: self.heading += data
        if self.in_eyebrow: self.eyebrow += data


class NavigationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory(prefix='sanctum-navigation-')
        cls.root = Path(cls.tmp.name)
        content = create_content(cls.root)
        cls.path_description = 'A unique description from Path.'
        for name, chinese in (('path', '道途'), ('about', '关于'), ('roots', '灵根'), ('realms', '境界')):
            page = content / (name + '.md')
            text = page.read_text().replace('lastmod:', f'chinese: {chinese}\nlastmod:')
            if name == 'path':
                text = text.replace('lastmod:', f'description: {cls.path_description}\nlastmod:')
            page.write_text(text)
        cls.now_intro = 'A unique current practice from Now.'
        (content / 'now.md').write_text('---\ntitle: Now\nchinese: 今朝\nlastmod: 2025-04-02\n---\n' + cls.now_intro + '\n\n## SECTION_HEADING_NOT_SUMMARY\n\nA second current practice.\n')
        posts = content / 'posts'
        posts.mkdir()
        for n in range(1, 7):
            (posts / f'2025-01-0{n}-01.md').write_text(
                f'---\ntitle: Entry {n}\ndate: 2025-01-0{n}\n'
                'form: reflection\ndomains: [mind]\npaths: [明心]\ntags: [练习]\n'
                '---\nArticle body.\n')
        cls.result, cls.output = build_site(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def html(self, route):
        self.assertEqual(self.result.returncode, 0, self.result.stdout + self.result.stderr)
        file = self.output / unquote(route).strip('/') / 'index.html'
        self.assertTrue(file.is_file(), f'Missing page: {route}')
        return file.read_text()

    def test_primary_and_secondary_navigation_follow_the_current_region(self):
        cases = {
            'cultivation': ('cultivation', None),
            'now': ('cultivation', 'now'), 'path': ('cultivation', 'path'),
            'realms': ('cultivation', 'realms'), 'roots': ('cultivation', 'roots'),
            'posts': ('posts', 'posts'), 'posts/2025-01-06-01': ('posts', 'posts'),
            'archive': ('posts', 'archive'),
            'tags': ('posts', 'tags'), 'forms/reflection': ('posts', 'tags'),
            'domains/mind': ('posts', 'tags'), 'paths/明心': ('posts', 'tags'),
            'tags/练习': ('posts', 'tags'), 'about': ('about', None),
            '': (None, None),
        }
        for route, (primary, secondary) in cases.items():
            with self.subTest(route=route):
                nav = Navigation(self.html(route)).groups
                self.assertEqual([a['href'] for a in nav['utility-nav']],
                                 ['/sanctum/cultivation/', '/sanctum/posts/', '/sanctum/about/'])
                active = [a['href'] for a in nav['utility-nav'] if a.get('aria-current')]
                self.assertEqual(active, [f'/sanctum/{primary}/'] if primary else [])
                if primary == 'posts':
                    expected = ['posts', 'archive', 'tags']
                else:
                    self.assertNotIn('section-nav', nav)
                    continue
                self.assertEqual([a['href'] for a in nav['section-nav']],
                                 [f'/sanctum/{slug}/' for slug in expected])
                self.assertEqual([a['href'] for a in nav['section-nav'] if a.get('aria-current')],
                                 [f'/sanctum/{secondary}/'] if secondary else [])

    def test_post_neighbors_follow_list_order_even_with_tied_dates(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            posts = create_content(root) / 'posts'
            posts.mkdir()
            for slug in ('2025-01-01-01', '2025-01-02-01', '2025-01-02-02'):
                (posts / f'{slug}.md').write_text(
                    f'---\ntitle: Entry {slug}\ndate: {slug[:10]}\n---\nBody.\n')
            result, output = build_site(root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            listing = Document((output / 'posts/index.html').read_text())
            links = [url for url in listing.links if url.startswith('/sanctum/posts/2025-')]
            self.assertEqual(links, [f'/sanctum/posts/{slug}/' for slug in
                                     ('2025-01-02-02', '2025-01-02-01', '2025-01-01-01')])
            for route in ('index.html', 'archive/index.html'):
                doc = Document((output / route).read_text())
                self.assertEqual([u for u in doc.links if u.startswith('/sanctum/posts/2025-')], links)
            for i, url in enumerate(links):
                page = (output / url.removeprefix('/sanctum/') / 'index.html').read_text()
                nav = Navigation(page).groups['post-navigation']
                expected = []
                if i > 0:
                    expected.append(links[i - 1])
                    self.assertIn(f'← Entry {Path(links[i - 1]).name}</a>', page)
                if i + 1 < len(links):
                    expected.append(links[i + 1])
                    self.assertIn(f'Entry {Path(links[i + 1]).name} →</a>', page)
                self.assertEqual([a['href'] for a in nav], expected)
                self.assertEqual('更早一篇' in page, i + 1 < len(links))
                self.assertEqual('更近一篇' in page, i > 0)

    def test_heading_browser_and_share_titles_use_the_same_page_label(self):
        cases = {
            'now': ('今朝', 'Now'), 'path': ('道途', 'Path'),
            'roots': ('灵根', 'Roots'), 'realms': ('境界', 'Realms'),
            'about': ('关于', 'About'), 'cultivation': ('修行', 'Cultivation'),
            'posts': ('文章', 'Posts'), 'archive': ('存档', 'Archive'),
            'tags': ('分类', 'Index'), 'forms': ('形式', 'Forms'),
            'domains': ('领域', 'Domains'), 'paths': ('方向', 'Paths'),
            'forms/reflection': ('随笔', 'Forms'), 'domains/mind': ('心智', 'Domains'),
            'paths/明心': ('明心', 'Paths'), 'tags/练习': ('练习', 'Topics'),
            'posts/2025-01-06-01': ('Entry 6', 'Posts'),
        }
        for route, (title, section) in cases.items():
            with self.subTest(route=route):
                page = PageHeading(self.html(route))
                self.assertEqual(page.heading.strip(), title)
                self.assertEqual(page.title, title + ' · Sanctum')
                self.assertEqual(page.shared_title, title)
                self.assertEqual(page.eyebrow.strip(), 'Sanctum / ' + section)

    def test_generated_pages_have_no_added_descriptions_and_markdown_keeps_its_intro(self):
        for route in ('archive', 'tags', 'forms', 'domains', 'paths'):
            with self.subTest(route=route):
                main = self.html(route).split('<main', 1)[1].split('</main>', 1)[0]
                self.assertNotIn('page-description', main)
                self.assertNotIn('时间是经，标签是纬', main)
        self.assertIn(self.path_description, self.html('path'))
        self.assertNotIn('一处居所 · 一份长期记录', self.html(''))

    def test_home_reads_now_and_shows_only_the_five_latest_articles(self):
        html = self.html('')
        self.assertIn(self.now_intro, html)
        self.assertNotIn('home-sections', html)
        recent = html.split('id="recent-heading"', 1)[1].split('</section>', 1)[0]
        links = Document(recent).links
        self.assertEqual([link for link in links if '/posts/2025-01-' in link],
                         [f'/sanctum/posts/2025-01-0{n}-01/' for n in (6, 5, 4, 3, 2)])
        self.assertIn('/sanctum/now/', Document(html).links)
        self.assertIn('/sanctum/cultivation/', Document(html).links)
        self.assertIn('/sanctum/posts/', Document(html).links)

    def test_home_summary_excerpts_paragraphs_without_section_headings(self):
        html = self.html('')
        summary = html.split('class="home-now-summary"', 1)[1].split('</p>', 1)[0]
        self.assertIn(self.now_intro, summary)
        self.assertIn('A second current practice.', summary)
        self.assertNotIn('SECTION_HEADING_NOT_SUMMARY', summary)

    def test_overview_uses_page_titles_and_actual_dates_without_extra_notes(self):
        html = self.html('cultivation')
        main = html.split('<main', 1)[1].split('</main>', 1)[0]
        self.assertIn('class="entry-list"', main)
        self.assertNotIn('cultivation-list', main)
        self.assertNotIn('entry-description', main)
        self.assertNotIn('entry-meta', main)
        self.assertNotIn('功法', main)
        self.assertNotIn('修为', main)
        self.assertIn('2025.04.02', main)
        for name in ('now', 'path', 'realms', 'roots'):
            self.assertIn(f'/sanctum/{name}/', Document(main).links)

    def test_archive_keeps_years_without_a_second_classification_menu(self):
        html = self.html('archive')
        self.assertNotIn('archive-nav', html)
        self.assertIn('year-2025', Document(html).ids)
        for n in range(1, 7):
            self.assertIn(f'/sanctum/posts/2025-01-0{n}-01/', Document(html).links)

    def test_fixed_pages_are_in_sitemap_but_not_article_feeds(self):
        sitemap = (self.output / 'sitemap.xml').read_text()
        for name in ('now', 'path', 'realms', 'roots'):
            self.assertIn(BASE + name + '/', sitemap)
        for route in ('index.xml', 'posts/index.xml', 'forms/reflection/index.xml'):
            items = ET.parse(self.output / route).getroot().findall('./channel/item')
            self.assertEqual(len(items), 6)
            self.assertTrue(all('/posts/2025-01-' in item.findtext('link') for item in items))

    def test_generated_site_has_no_broken_links_under_a_base_path(self):
        errors = StringIO()
        with redirect_stderr(errors), redirect_stdout(StringIO()):
            status = check(self.output, '/sanctum/')
        self.assertEqual(status, 0, errors.getvalue())

    def test_cultivation_overview_is_generated_without_an_authored_page(self):
        with TemporaryDirectory(prefix='sanctum-auto-overview-') as tmp:
            root = Path(tmp)
            content = create_content(root)
            (content / 'now.md').write_text('---\ntitle: Now\nlastmod: 2025-02-03\n---\nA current practice.\n')
            result, output = build_site(root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            overview = output / 'cultivation/index.html'
            self.assertTrue(overview.is_file(), 'The overview must exist without cultivation.md')
            html = overview.read_text()
            self.assertIn('/sanctum/now/', Document(html).links)
            self.assertIn('2025.02.03', html)
            self.assertFalse((content / 'cultivation.md').exists())
            self.assertFalse(ET.parse(output / 'index.xml').getroot().findall('./channel/item'))

    def test_missing_configured_pages_fail_the_build(self):
        for name in ('now', 'path', 'realms', 'roots'):
            with self.subTest(page=name), TemporaryDirectory(prefix='sanctum-missing-page-') as tmp:
                root = Path(tmp)
                content = create_content(root)
                (content / (name + '.md')).unlink()
                result, _ = build_site(root)
                self.assertNotEqual(result.returncode, 0, 'A configured page must not disappear silently')
                self.assertIn(f'Missing page "{name}" referenced by /sanctum/cultivation/', result.stdout + result.stderr)

    def test_misspelled_configured_page_fails_with_the_bad_reference(self):
        with TemporaryDirectory(prefix='sanctum-misspelled-page-') as tmp:
            root = Path(tmp)
            create_content(root)
            data = root / 'data'
            shutil.copytree(ROOT / 'data', data)
            sections = data / 'sections.yaml'
            sections.write_text(sections.read_text() + '- rootz\n')
            result, _ = build_site(root, data_dir=data)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Missing page "rootz" referenced by /sanctum/cultivation/', result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
