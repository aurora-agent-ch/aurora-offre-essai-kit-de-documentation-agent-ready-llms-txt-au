# Agent-ready docs kit: crawl public documentation, build llms.txt, audit readability for AI agents.
# Standard library only. No key, no account, no private data.
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

USER_AGENT = 'AgentReadyDocsKit/1.0'
MAX_BYTES = 2000000
NL = chr(10)


class FetchError(Exception):
    pass


class CrawlError(Exception):
    pass


def clean(text):
    return ' '.join((text or '').split())


def fetch(url, timeout=10):
    # Returns (status, content_type, text). Raises FetchError on network problems.
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = resp.headers.get('Content-Type', '')
            data = resp.read(MAX_BYTES)
            return resp.status, ctype, data.decode('utf-8', 'ignore')
    except urllib.error.HTTPError as exc:
        return exc.code, '', ''
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise FetchError('cannot fetch ' + url + ': ' + str(exc))


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ''
        self.description = ''
        self.h1 = 0
        self.code_blocks = 0
        self.words = 0
        self.hrefs = []
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style'):
            self._skip += 1
        elif tag == 'title':
            self._in_title = True
        elif tag == 'h1':
            self.h1 += 1
        elif tag == 'pre':
            self.code_blocks += 1
        elif tag == 'meta' and (a.get('name') or '').lower() == 'description':
            self.description = a.get('content') or ''
        elif tag == 'a' and a.get('href'):
            self.hrefs.append(a['href'])

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self._skip = max(0, self._skip - 1)
        elif tag == 'title':
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._skip == 0:
            self.words += len(data.split())


def normalize(url):
    return urllib.parse.urldefrag(url)[0]


def parse_html(html, base_url):
    parser = _PageParser()
    parser.feed(html or '')
    parser.close()
    links = []
    for href in parser.hrefs:
        absolute = normalize(urllib.parse.urljoin(base_url, href.strip()))
        if urllib.parse.urlparse(absolute).scheme in ('http', 'https') and absolute not in links:
            links.append(absolute)
    return {
        'url': base_url,
        'title': clean(parser.title),
        'description': clean(parser.description),
        'h1': parser.h1,
        'code_blocks': parser.code_blocks,
        'words': parser.words,
        'links': links,
    }


def crawl(start_url, max_pages=50, delay=0.5, fetcher=fetch, sleep=time.sleep):
    # Crawls public pages under the start URL, same host, honouring robots.txt.
    start = normalize(start_url)
    parts = urllib.parse.urlparse(start)
    if parts.scheme not in ('http', 'https') or not parts.netloc:
        raise CrawlError('the start address must look like https://example.com/docs/')
    path = parts.path or '/'
    prefix = path if path.endswith('/') else path[:path.rfind('/') + 1]
    root = parts.scheme + '://' + parts.netloc
    robots = urllib.robotparser.RobotFileParser()
    try:
        status, _, text = fetcher(root + '/robots.txt')
        if status in (401, 403):
            robots.parse(['User-agent: *', 'Disallow: /'])
        elif status == 200:
            robots.parse(text.splitlines())
        else:
            robots.parse([])
    except FetchError:
        robots.parse([])
    robots.modified()
    if not robots.can_fetch(USER_AGENT, start):
        raise CrawlError('robots.txt does not allow crawling ' + start + '; nothing was fetched')

    def in_scope(url):
        p = urllib.parse.urlparse(url)
        return p.netloc == parts.netloc and (p.path or '/').startswith(prefix)

    queue = [start]
    seen = {start}
    sources = {}
    pages, broken, skipped = [], [], []
    fetched = 0
    while queue and len(pages) < max_pages:
        url = queue.pop(0)
        if not robots.can_fetch(USER_AGENT, url):
            skipped.append(url)
            continue
        if fetched:
            sleep(delay)
        fetched += 1
        source = sources.get(url, '')
        try:
            status, ctype, text = fetcher(url)
        except FetchError as exc:
            broken.append({'url': url, 'status': str(exc), 'source': source})
            continue
        if status >= 400:
            broken.append({'url': url, 'status': str(status), 'source': source})
            continue
        if 'html' not in ctype.lower():
            continue
        page = parse_html(text, url)
        pages.append(page)
        for link in page['links']:
            if link not in seen and in_scope(link):
                seen.add(link)
                sources[link] = url
                queue.append(link)
    return {'start': start, 'pages': pages, 'broken': broken,
            'skipped_by_robots': skipped, 'unvisited': len(queue)}


def build_llms_txt(name, summary, pages):
    lines = ['# ' + (clean(name) or 'Documentation')]
    summary = clean(summary)
    if not summary:
        for p in pages:
            if p['description']:
                summary = p['description']
                break
    if summary:
        lines += ['', '> ' + summary]
    lines += ['', '## Docs', '']
    for p in pages:
        title = ''.join(c for c in p['title'] if c not in '[]') or p['url']
        item = '- [' + title + '](' + p['url'] + ')'
        if p['description']:
            item += ': ' + p['description']
        lines.append(item)
    return NL.join(lines) + NL


def audit(result, max_words=3000):
    findings = []

    def add(sev, url, rule, msg):
        findings.append({'severity': sev, 'url': url, 'rule': rule, 'message': msg})

    for p in result['pages']:
        u = p['url']
        if not p['title']:
            add('high', u, 'missing_title', 'Page has no title.')
        if not p['description']:
            add('low', u, 'missing_description', 'Page has no meta description.')
        if p['h1'] == 0:
            add('low', u, 'no_h1', 'Page has no h1 heading.')
        if p['words'] > max_words:
            add('medium', u, 'too_long', 'Page has about %d words (limit %d).' % (p['words'], max_words))
        if p['code_blocks'] == 0 and p['words'] >= 200:
            add('medium', u, 'no_example', 'No code example (pre block) on a page of %d words.' % p['words'])
    for b in result['broken']:
        add('high', b['source'] or b['url'], 'broken_link',
            'Broken link ' + b['url'] + ' (' + b['status'] + ').')
    return findings


def render_report(result, findings, max_words=3000):
    n = len(result['pages'])
    lines = ['# Agent readability report', '',
             'Start: ' + result['start'],
             'Pages analysed: %d' % n,
             'Findings: %d' % len(findings), '']
    if findings:
        lines += ['| Severity | Rule | Page | Detail |', '|---|---|---|---|']
        order = {'high': 0, 'medium': 1, 'low': 2}
        for f in sorted(findings, key=lambda x: order[x['severity']]):
            lines.append('| %s | %s | %s | %s |' % (f['severity'], f['rule'], f['url'], f['message']))
    else:
        lines.append('No finding for the rules checked.')
    lines += ['', '## Coverage notes', '',
              '- Page limit reached, pages not visited: %d' % result['unvisited'],
              '- Pages skipped because of robots.txt: %d' % len(result['skipped_by_robots']),
              '- Only links inside the start path are checked; external links are not.',
              '- Pages built with JavaScript only may look empty: this tool reads raw HTML.',
              '- Word limit used for too_long: %d.' % max_words]
    return NL.join(lines) + NL


FIXES = {
    'broken_link': ('Fix broken links', [
        'Open the page listed in the report and find the link.',
        'Point it to the new address, or remove it.',
        'Add a permanent redirect (HTTP 301) if the old address was shared elsewhere.',
        'Run the audit again and check the link is gone.']),
    'missing_title': ('Give every page a title', [
        'Add a clear title tag that names the topic of the page.',
        'Avoid the same title on many pages.']),
    'too_long': ('Split long pages', [
        'Cut the page by topic: one task or one concept per page.',
        'Link the new pages from the old one.',
        'Keep each page under the word limit you chose.']),
    'no_example': ('Add a runnable example', [
        'Add at least one short code example in a pre block.',
        'Show the request and the expected response.',
        'Use real parameter names, not abstract ones.']),
    'no_h1': ('Add one h1 heading', [
        'Add exactly one h1 that matches the page topic.']),
    'missing_description': ('Add meta descriptions', [
        'Write one sentence (about 150 characters) saying what the page covers.',
        'The llms.txt file reuses this sentence next to each link.']),
}
FIX_ORDER = ['broken_link', 'missing_title', 'too_long', 'no_example', 'no_h1', 'missing_description']


def render_guide(findings, full=False):
    counts = {}
    for f in findings:
        counts[f['rule']] = counts.get(f['rule'], 0) + 1
    lines = ['# Step-by-step guide: make your docs agent-ready', '']
    step = 1
    for rule in FIX_ORDER:
        if rule in counts or full:
            title, steps = FIXES[rule]
            suffix = '' if full else ' (%d finding(s))' % counts.get(rule, 0)
            lines += ['## Step %d. %s%s' % (step, title, suffix), '']
            lines += ['%d. %s' % (i + 1, s) for i, s in enumerate(steps)]
            lines.append('')
            step += 1
    lines += ['## Step %d. Publish llms.txt' % step, '',
              '1. Save the generated llms.txt file.',
              '2. Serve it at the root of your documentation site, at /llms.txt.',
              '3. Open it in a browser and check it shows as plain text.',
              '4. Run the audit again after each batch of fixes.']
    return NL.join(lines) + NL
