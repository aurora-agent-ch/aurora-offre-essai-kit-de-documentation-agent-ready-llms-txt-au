# Command line for the agent-ready docs kit.
import argparse
import sys

import auditor


def main(argv=None, fetcher=None, out=None, sleep=None):
    parser = argparse.ArgumentParser(
        description='Crawl public documentation and produce llms.txt, an agent readability report and a fix guide.')
    parser.add_argument('url', help='start address, for example https://example.com/docs/')
    parser.add_argument('--name', default='Documentation', help='project name used in llms.txt')
    parser.add_argument('--summary', default='', help='one-sentence summary used in llms.txt')
    parser.add_argument('--output', choices=['llms', 'report', 'guide', 'all'], default='report')
    parser.add_argument('--max-pages', type=int, default=50)
    parser.add_argument('--max-words', type=int, default=3000)
    parser.add_argument('--delay', type=float, default=0.5, help='seconds between requests')
    parser.add_argument('--full-guide', action='store_true', help='print the guide with every rule')
    args = parser.parse_args(argv)
    out = out or sys.stdout
    if not args.url.startswith(('http://', 'https://')):
        sys.stderr.write('Error: the address must start with http:// or https://' + auditor.NL)
        return 2
    if args.max_pages < 1 or args.max_words < 1 or args.delay < 0:
        sys.stderr.write('Error: max-pages and max-words must be positive, delay cannot be negative.' + auditor.NL)
        return 2
    kwargs = {'max_pages': args.max_pages, 'delay': args.delay}
    if fetcher is not None:
        kwargs['fetcher'] = fetcher
    if sleep is not None:
        kwargs['sleep'] = sleep
    try:
        result = auditor.crawl(args.url, **kwargs)
    except auditor.CrawlError as exc:
        sys.stderr.write('Error: ' + str(exc) + auditor.NL)
        return 1
    if not result['pages']:
        reason = result['broken'][0]['status'] if result['broken'] else 'no HTML page found'
        sys.stderr.write('Error: no page could be read (' + reason + ').' + auditor.NL)
        return 1
    findings = auditor.audit(result, args.max_words)
    parts = []
    if args.output in ('llms', 'all'):
        parts.append(auditor.build_llms_txt(args.name, args.summary, result['pages']))
    if args.output in ('report', 'all'):
        parts.append(auditor.render_report(result, findings, args.max_words))
    if args.output in ('guide', 'all'):
        parts.append(auditor.render_guide(findings, full=args.full_guide))
    out.write((auditor.NL + '---' + auditor.NL + auditor.NL).join(parts))
    return 0


if __name__ == '__main__':
    sys.exit(main())
