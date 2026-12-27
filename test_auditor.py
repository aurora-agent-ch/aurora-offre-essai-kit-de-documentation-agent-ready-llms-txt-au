import io
import unittest

import auditor
import cli

BASE = 'https' + ':' + '//' + 'docs.test'
RB = BASE + '/robots' + '.txt'
DOCS = BASE + '/docs/'
HOME = '<html><head><title>Acme Docs</title><meta name=description content=Acme_API_docs></head><body><h1>Welcome</h1><a href=/docs/a>A</a><a href=/docs/missing>M</a><a href=/other>O</a><a href=/docs/private/x>P</a><a href=mailto:a@b.c>mail</a></body></html>'
PAGE_A = '<html><head><title>Page A</title></head><body><h1>A</h1><p>text</p><pre>curl x</pre></body></html>'
ROBOTS = 'User-agent: *' + chr(10) + 'Disallow: /docs/private'
SITE = {
    RB: (200, 'text/plain', ROBOTS),
    DOCS: (200, 'text/html', HOME),
    BASE + '/docs/a': (200, 'text/html', PAGE_A),
}


def fake(url):
    return SITE.get(url, (404, '', ''))


def no_sleep(seconds):
    return None


class AuditorTests(unittest.TestCase):
    def test_parse_html(self):
        page = auditor.parse_html(PAGE_A, BASE + '/docs/a')
        self.assertEqual(page['title'], 'Page A')
        self.assertEqual(page['h1'], 1)
        self.assertEqual(page['code_blocks'], 1)

    def test_links_are_absolute_http_only(self):
        page = auditor.parse_html(HOME, DOCS)
        self.assertIn(BASE + '/docs/a', page['links'])
        self.assertFalse([l for l in page['links'] if l.startswith('mailto')])

    def test_crawl_scope_broken_and_robots(self):
        result = auditor.crawl(DOCS, fetcher=fake, sleep=no_sleep)
        urls = [p['url'] for p in result['pages']]
        self.assertEqual(urls, [DOCS, BASE + '/docs/a'])
        self.assertEqual(result['broken'][0]['url'], BASE + '/docs/missing')
        self.assertEqual(result['skipped_by_robots'], [BASE + '/docs/private/x'])

    def test_start_without_trailing_slash(self):
        site = dict(SITE)
        site[BASE + '/docs'] = (200, 'text/html', HOME)
        result = auditor.crawl(BASE + '/docs', fetcher=lambda u: site.get(u, (404, '', '')), sleep=no_sleep)
        urls = [p['url'] for p in result['pages']]
        self.assertIn(BASE + '/docs/a', urls)
        self.assertNotIn(BASE + '/other', urls)
        self.assertEqual(auditor.scope_prefix('/docs'), '/docs/')
        self.assertEqual(auditor.scope_prefix('/docs/index.html'), '/docs/')

    def test_start_blocked_by_robots(self):
        site = {RB: (200, 'text/plain', 'User-agent: *' + chr(10) + 'Disallow: /')}
        with self.assertRaises(auditor.CrawlError):
            auditor.crawl(DOCS, fetcher=lambda u: site.get(u, (200, 'text/html', HOME)))

    def test_robots_403_blocks_everything(self):
        def f(url):
            if url == RB:
                return (403, '', '')
            return (200, 'text/html', HOME)
        with self.assertRaises(auditor.CrawlError):
            auditor.crawl(DOCS, fetcher=f, sleep=no_sleep)

    def test_robots_500_blocks_everything(self):
        def f(url):
            if url == RB:
                return (503, '', '')
            return (200, 'text/html', HOME)
        with self.assertRaises(auditor.CrawlError):
            auditor.crawl(DOCS, fetcher=f, sleep=no_sleep)

    def test_robots_404_allows_all(self):
        def f(url):
            if url == RB:
                return (404, '', '')
            return SITE.get(url, (404, '', ''))
        result = auditor.crawl(DOCS, fetcher=f, sleep=no_sleep)
        self.assertEqual(len(result['pages']), 2)

    def test_robots_redirect_blocks_everything(self):
        def f(url):
            if url == RB:
                return (301, '', '')
            return (200, 'text/html', HOME)
        with self.assertRaises(auditor.CrawlError):
            auditor.crawl(DOCS, fetcher=f, sleep=no_sleep)

    def test_start_page_redirect(self):
        site = dict(SITE)
        site[DOCS] = (301, '', '')
        buf = io.StringIO()
        errbuf = io.StringIO()
        code = cli.main([DOCS], fetcher=lambda u: site.get(u, (404, '', '')), out=buf, sleep=no_sleep, err=errbuf)
        self.assertEqual(code, 1)
        self.assertIn('redirect 301', errbuf.getvalue())
        result = auditor.crawl(DOCS, fetcher=lambda u: site.get(u, (404, '', '')), sleep=no_sleep)
        self.assertEqual(result['pages'], [])
        self.assertIn('redirect 301', result['broken'][0]['status'])

    def test_non_html_is_counted(self):
        site = dict(SITE)
        site[BASE + '/docs/a'] = (200, 'application/pdf', 'x')
        result = auditor.crawl(DOCS, fetcher=lambda u: site.get(u, (404, '', '')), sleep=no_sleep)
        self.assertEqual(result['non_html'], [BASE + '/docs/a'])
        report = auditor.render_report(result, auditor.audit(result))
        self.assertIn('Non-HTML resources ignored: 1', report)

    def test_max_pages(self):
        result = auditor.crawl(DOCS, max_pages=1, fetcher=fake, sleep=no_sleep)
        self.assertEqual(len(result['pages']), 1)
        self.assertGreater(result['unvisited'], 0)
        report = auditor.render_report(result, auditor.audit(result))
        self.assertIn('Page limit reached', report)

    def test_redirect_is_not_followed(self):
        site = dict(SITE)
        site[BASE + '/docs/a'] = (301, '', '')
        result = auditor.crawl(DOCS, fetcher=lambda u: site.get(u, (404, '', '')), sleep=no_sleep)
        urls = [p['url'] for p in result['pages']]
        self.assertEqual(urls, [DOCS])
        statuses = [b['status'] for b in result['broken'] if b['url'].endswith('/docs/a')]
        self.assertEqual(len(statuses), 1)
        self.assertIn('redirect 301', statuses[0])

    def test_llms_txt(self):
        result = auditor.crawl(DOCS, fetcher=fake, sleep=no_sleep)
        text = auditor.build_llms_txt('Acme', '', result['pages'])
        self.assertTrue(text.startswith('# Acme'))
        self.assertIn('> Acme_API_docs', text)
        self.assertIn('- [Page A](' + BASE + '/docs/a)', text)
        self.assertEqual(auditor.check_llms_txt(text), [])

    def test_check_llms_txt_detects_problems(self):
        self.assertTrue(auditor.check_llms_txt(''))
        self.assertTrue(auditor.check_llms_txt('no title' + chr(10) + '- [a](b)'))
        self.assertTrue(auditor.check_llms_txt('# T' + chr(10) + '- plain item'))
        self.assertTrue(auditor.check_llms_txt('# T' + chr(10)))

    def test_llms_txt_is_sanitised(self):
        pages = [{'url': BASE + '/a b(1)', 'title': 'T [x] `c`', 'description': '# Head' + chr(10) + 'second [line]',
                  'h1': 1, 'code_blocks': 0, 'words': 1, 'links': []}]
        text = auditor.build_llms_txt('N', '', pages)
        item = [l for l in text.splitlines() if l.startswith('- [')][0]
        self.assertEqual(item, '- [T x c](' + BASE + '/a%20b%281%29): Head second line')
        self.assertIn('> Head second line', text)

    def test_audit_rules(self):
        result = auditor.crawl(DOCS, fetcher=fake, sleep=no_sleep)
        rules = {f['rule'] for f in auditor.audit(result)}
        self.assertIn('broken_link', rules)
        self.assertIn('missing_description', rules)
        long_page = {'url': 'u', 'title': 't', 'description': 'd', 'h1': 1,
                     'code_blocks': 0, 'words': 5000, 'links': []}
        rules = {f['rule'] for f in auditor.audit({'pages': [long_page], 'broken': []})}
        self.assertEqual(rules, {'too_long', 'no_example'})

    def test_render_report_escapes_pipe(self):
        result = {'start': 's', 'pages': [], 'broken': [], 'skipped_by_robots': [], 'non_html': [], 'unvisited': 0}
        findings = [{'severity': 'high', 'url': 'u', 'rule': 'broken_link', 'message': 'a|b'}]
        report = auditor.render_report(result, findings)
        self.assertIn('a\\|b', report)
        self.assertIn('Page limit not reached', report)
        self.assertIn('Non-HTML resources ignored: 0', report)
        row = [l for l in report.splitlines() if l.startswith('| high')][0]
        self.assertEqual(row, '| high | broken_link | u | a\\|b |')

    def test_render_report_no_finding(self):
        result = {'start': 's', 'pages': [], 'broken': [], 'skipped_by_robots': [], 'non_html': [], 'unvisited': 0}
        self.assertIn('No finding', auditor.render_report(result, []))

    def test_guide_full_and_partial(self):
        self.assertIn('Split long pages', auditor.render_guide([], full=True))
        self.assertNotIn('Split long pages', auditor.render_guide([]))
        self.assertIn('Publish llms.txt', auditor.render_guide([]))

    def test_cli_llms_output(self):
        buf = io.StringIO()
        code = cli.main([DOCS, '--name', 'Acme', '--output', 'llms'],
                        fetcher=fake, out=buf, sleep=no_sleep, err=io.StringIO())
        self.assertEqual(code, 0)
        self.assertTrue(buf.getvalue().startswith('# Acme'))

    def test_cli_calls_llms_check(self):
        original = auditor.check_llms_txt
        calls = []

        def spy(text):
            calls.append(text)
            return []
        auditor.check_llms_txt = spy
        try:
            code = cli.main([DOCS, '--output', 'llms'], fetcher=fake, out=io.StringIO(), sleep=no_sleep, err=io.StringIO())
        finally:
            auditor.check_llms_txt = original
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith('# '))

    def test_cli_warning_text_on_stderr(self):
        original = auditor.check_llms_txt
        auditor.check_llms_txt = lambda text: ['fake problem']
        errbuf = io.StringIO()
        try:
            code = cli.main([DOCS, '--output', 'llms'], fetcher=fake, out=io.StringIO(), sleep=no_sleep, err=errbuf)
        finally:
            auditor.check_llms_txt = original
        self.assertEqual(code, 0)
        self.assertEqual(errbuf.getvalue(), 'Warning: llms.txt check: fake problem' + chr(10))

    def test_cli_no_warning_when_structure_ok(self):
        errbuf = io.StringIO()
        code = cli.main([DOCS, '--output', 'llms'], fetcher=fake, out=io.StringIO(), sleep=no_sleep, err=errbuf)
        self.assertEqual(code, 0)
        self.assertEqual(errbuf.getvalue(), '')

    def test_cli_report_output(self):
        buf = io.StringIO()
        code = cli.main([DOCS, '--output', 'report'], fetcher=fake, out=buf, sleep=no_sleep, err=io.StringIO())
        self.assertEqual(code, 0)
        self.assertIn('# Agent readability report', buf.getvalue())

    def test_cli_bad_address(self):
        errbuf = io.StringIO()
        self.assertEqual(cli.main(['no-scheme-address'], fetcher=fake, out=io.StringIO(), err=errbuf), 2)
        self.assertIn('must start with http:// or https://', errbuf.getvalue())

    def test_cli_bad_numbers(self):
        for extra in (['--max-pages', '0'], ['--max-words', '0'], ['--max-words', '-5'], ['--delay', '-1']):
            errbuf = io.StringIO()
            code = cli.main([DOCS] + extra, fetcher=fake, out=io.StringIO(), sleep=no_sleep, err=errbuf)
            self.assertEqual(code, 2)
            self.assertIn('max-pages and max-words must be positive', errbuf.getvalue())

    def test_cli_unreadable_site(self):
        errbuf = io.StringIO()
        code = cli.main([DOCS], fetcher=lambda u: (404, '', ''),
                        out=io.StringIO(), sleep=no_sleep, err=errbuf)
        self.assertEqual(code, 1)
        self.assertIn('Error: no page could be read', errbuf.getvalue())


if __name__ == '__main__':
    unittest.main()
