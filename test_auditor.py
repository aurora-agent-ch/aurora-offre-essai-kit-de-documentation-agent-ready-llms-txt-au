import io
import unittest

import auditor
import cli

HOME = '<html><head><title>Acme Docs</title><meta name=description content=Acme_API_docs></head><body><h1>Welcome</h1><a href=/docs/a>A</a><a href=/docs/missing>M</a><a href=/other>O</a><a href=/docs/private/x>P</a><a href=mailto:a@b.c>mail</a></body></html>'
PAGE_A = '<html><head><title>Page A</title></head><body><h1>A</h1><p>text</p><pre>curl x</pre></body></html>'
ROBOTS = 'User-agent: *' + chr(10) + 'Disallow: /docs/private'
SITE = {
    'https://docs.test/robots.txt': (200, 'text/plain', ROBOTS),
    'https://docs.test/docs/': (200, 'text/html', HOME),
    'https://docs.test/docs/a': (200, 'text/html', PAGE_A),
}


def fake(url):
    return SITE.get(url, (404, '', ''))


def no_sleep(seconds):
    return None


class AuditorTests(unittest.TestCase):
    def test_parse_html(self):
        page = auditor.parse_html(PAGE_A, 'https://docs.test/docs/a')
        self.assertEqual(page['title'], 'Page A')
        self.assertEqual(page['h1'], 1)
        self.assertEqual(page['code_blocks'], 1)

    def test_links_are_absolute_http_only(self):
        page = auditor.parse_html(HOME, 'https://docs.test/docs/')
        self.assertIn('https://docs.test/docs/a', page['links'])
        self.assertFalse([l for l in page['links'] if l.startswith('mailto')])

    def test_crawl_scope_broken_and_robots(self):
        result = auditor.crawl('https://docs.test/docs/', fetcher=fake, sleep=no_sleep)
        urls = [p['url'] for p in result['pages']]
        self.assertEqual(urls, ['https://docs.test/docs/', 'https://docs.test/docs/a'])
        self.assertEqual(result['broken'][0]['url'], 'https://docs.test/docs/missing')
        self.assertEqual(result['skipped_by_robots'], ['https://docs.test/docs/private/x'])

    def test_start_blocked_by_robots(self):
        site = {'https://docs.test/robots.txt': (200, 'text/plain', 'User-agent: *' + chr(10) + 'Disallow: /')}
        with self.assertRaises(auditor.CrawlError):
            auditor.crawl('https://docs.test/docs/', fetcher=lambda u: site.get(u, (200, 'text/html', HOME)))

    def test_llms_txt(self):
        result = auditor.crawl('https://docs.test/docs/', fetcher=fake, sleep=no_sleep)
        text = auditor.build_llms_txt('Acme', '', result['pages'])
        self.assertTrue(text.startswith('# Acme'))
        self.assertIn('> Acme_API_docs', text)
        self.assertIn('- [Page A](https://docs.test/docs/a)', text)

    def test_audit_rules(self):
        result = auditor.crawl('https://docs.test/docs/', fetcher=fake, sleep=no_sleep)
        rules = {f['rule'] for f in auditor.audit(result)}
        self.assertIn('broken_link', rules)
        self.assertIn('missing_description', rules)
        long_page = {'url': 'u', 'title': 't', 'description': 'd', 'h1': 1,
                     'code_blocks': 0, 'words': 5000, 'links': []}
        rules = {f['rule'] for f in auditor.audit({'pages': [long_page], 'broken': []})}
        self.assertEqual(rules, {'too_long', 'no_example'})

    def test_guide_full_and_partial(self):
        self.assertIn('Split long pages', auditor.render_guide([], full=True))
        self.assertNotIn('Split long pages', auditor.render_guide([]))
        self.assertIn('Publish llms.txt', auditor.render_guide([]))

    def test_cli_llms_output(self):
        buf = io.StringIO()
        code = cli.main(['https://docs.test/docs/', '--name', 'Acme', '--output', 'llms'],
                        fetcher=fake, out=buf, sleep=no_sleep)
        self.assertEqual(code, 0)
        self.assertTrue(buf.getvalue().startswith('# Acme'))

    def test_cli_bad_address(self):
        self.assertEqual(cli.main(['example.com'], fetcher=fake, out=io.StringIO()), 2)

    def test_cli_unreadable_site(self):
        code = cli.main(['https://nowhere.test/docs/'], fetcher=lambda u: (404, '', ''),
                        out=io.StringIO(), sleep=no_sleep)
        self.assertEqual(code, 1)


if __name__ == '__main__':
    unittest.main()
