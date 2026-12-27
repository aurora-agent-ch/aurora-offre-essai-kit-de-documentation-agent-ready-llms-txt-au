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


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    # Refuse to follow redirects: the 3xx status is reported instead.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def clean(text):
    return ' '.join((text or '').split())


def md_text(text):
    # Single line, no characters that would break a Markdown link or start a block.
    text = clean(text)
    text = ''.join(c for c in text if c not in '[]`<>')
    return text.lstrip('#>-+* ')


def md_url(url):
    return url.replace(' ', '%20').replace('(', '%28').replace(')', '%29')


def cell(text):
    return clean(text).replace('|', '\\|')


def fetch(url, timeout=10):
    # Returns (status, content_type, text). Raises FetchError on network problems.
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as resp:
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


def scope_prefix(path):
    # Directory prefix used to decide which links are inside the start path.
    if path.endswith('/'):
        return path
    last = path[path.rfind('/') + 1:]
    if '.' in last:
        return path[:path.rfind('/') + 1]
    return path + '/'


def crawl(start_url, max_pages=50, delay=0.5, fetcher=fetch, sleep=time.sleep):
    # Crawls public pages under the start URL, same host, honouring robots.txt.
    # Redirects are not followed: a 3xx answer is reported as a redirect.
    start = normalize(start_url)
    parts = urllib.parse.urlparse(start)
    if parts.scheme not in ('http', 'https') or not parts.netloc:
        raise CrawlError('the start address must be a full web address starting with http:// or https://')
    path = parts.path or '/'
    prefix = scope_prefix(path)
    root = parts.scheme + '://' + parts.netloc
    robots = urllib.robotparser.RobotFileParser()
    try:
        status, _, text = fetcher(root + '/robots.txt')
        if status in (401, 403) or 300 <= status < 400 or status >= 500:
            robots.parse(['User-agent: *', 'Disallow: /'])
        elif status == 200:
            robots.parse(text.splitlines())
        else:
            robots.parse([])
    except FetchError:
        robots.parse([])
    robots.modified()
    if not robots.can_fetch(USER_AGENT, start):
        raise CrawlError('robots.txt does not allow crawling ' + start + ' (or could not be read reliably); nothing was fetched')

    def in_scope(url):
        p = urllib.parse.urlparse(url)
        up = p.path or '/'
        return p.netloc == parts.netloc and (up == path or up.startswith(prefix))

    queue = [start]
    seen = {start}
    sources = {}
    pages, broken, skipped, non_html = [], [], [], []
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
        if 300 <= status < 400:
            broken.append({'url': url, 'status': 'redirect ' + str(status) + ', not followed', 'source': source})
            continue
        if status >= 400:
            broken.append({'url': url, 'status': str(status), 'source': source})
            continue
        if 'html' not in ctype.lower():
            non_html.append(url)
            continue
        page = parse_html(text, url)
        pages.append(page)
        for link in page['links']:
            if link not in seen and in_scope(link):
                seen.add(link)
                sources[link] = url
                queue.append(link)
    return {'start': start, 'pages': pages, 'broken': broken,
            'skipped_by_robots': skipped, 'non_html': non_html, 'unvisited': len(queue)}


def build_llms_txt(name, summary, pages):
    lines = ['# ' + (md_text(name) or 'Documentation')]
    summary = md_text(summary)
    if not summary:
        for p in pages:
            if md_text(p['description']):
                summary = md_text(p['description'])
                break
    if summary:
        lines += ['', '> ' + summary]
    lines += ['', '## Docs', '']
    for p in pages:
        title = md_text(p['title']) or p['url']
        item = '- [' + title + '](' + md_url(p['url']) + ')'
        desc = md_text(p['description'])
        if desc:
            item += ': ' + desc
        lines.append(item)
    return NL.join(lines) + NL


def check_llms_txt(text):
    # Minimal structural check: returns a list of problems (empty list = structure looks right).
    problems = []
    lines = text.splitlines()
    if not lines or not lines[0].startswith('# ') or not lines[0][2:].strip():
        problems.append('first line must be an h1 title')
    if sum(1 for l in lines if l.startswith('# ')) != 1:
        problems.append('exactly one h1 title is expected')
    for l in lines:
        if l.startswith('- ') and not (l.startswith('- [') and '](' in l and ')' in l):
            problems.append('list item is not a Markdown link: ' + l)
    if not any(l.startswith('- [') for l in lines):
        problems.append('no link found')
    return problems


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
            lines.append('| %s | %s | %s | %s |' % (cell(f['severity']), cell(f['rule']), cell(f['url']), cell(f['message'])))
    else:
        lines.append('No finding for the rules checked.')
    if result['unvisited'] > 0:
        limit = '- Page limit reached: %d discovered pages in scope were not visited.' % result['unvisited']
    else:
        limit = '- Page limit not reached: every discovered page in scope was visited.'
    lines += ['', '## Coverage notes', '', limit,
              '- Pages skipped because of robots.txt: %d' % len(result['skipped_by_robots']),
              '- Non-HTML resources ignored: %d' % len(result.get('non_html', [])),
              '- Redirects are not followed: a redirecting link is listed as a finding.',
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
