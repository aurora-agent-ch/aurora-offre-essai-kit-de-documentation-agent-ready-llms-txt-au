# Agent-ready docs kit

A small Python tool that reads a public documentation site and gives you three things:

1. an `llms.txt` file listing your pages (title, link, short description);
2. an agent readability report: broken links, pages that are too long, missing titles, missing descriptions, missing h1 headings, and pages with no code example;
3. a step-by-step fix guide in Markdown, which you can export to PDF.

<!-- aurora:vente -->
## Buy

**[Buy this product: 10.00 USD](https://buy.stripe.com/aFadR9fBn6xUesB5Qh9IQ00)** (one-time payment, handled by Stripe)

The files are public in this repository, so you can read them before you buy. See [what you get](VENTE.md) and [terms of sale](CONDITIONS.md). Questions or a problem with a purchase: open an issue here.
<!-- /aurora:vente -->

## Install

Python 3.8 or newer. Nothing to install: the tool uses the standard library only. No API key, no account.

Files: `auditor.py` (logic), `cli.py` (command line), `test_auditor.py` (tests).

## Run

```
python cli.py https://example.com/docs/ --name 'Example' --output llms > llms.txt
python cli.py https://example.com/docs/ --output report > report.md
python cli.py https://example.com/docs/ --output guide > guide.md
python cli.py https://example.com/docs/ --output all
```

Options: `--summary` (one sentence for llms.txt), `--max-pages` (default 50), `--max-words` (default 3000), `--delay` seconds between requests (default 0.5), `--full-guide` (guide with every rule, not only the ones that matched).

Exit codes: 0 success, 1 the site could not be read or robots.txt forbids it, 2 invalid arguments.

## Test

```
python -m unittest
```

The tests use fake pages in memory and need no network.

## How it behaves

- It only reads public pages under the start path, on the same host.
- It reads robots.txt first and does not fetch pages it forbids. If robots.txt blocks the start address, it stops.
- It collects no private data and sends no data anywhere other than the requests to the site you give.
- Use it on documentation you own or are allowed to analyse.

## Honest limits

- It reads raw HTML. Sites that render their content with JavaScript only may look empty.
- External links are not checked, only links inside the start path.
- The word count and the example check are simple heuristics (a pre block counts as an example). Treat the report as a list of leads, not a verdict.
- The generated llms.txt is a flat list in crawl order. You may want to group the links by hand.
- The guide is Markdown. Export it to PDF with any word processor or Markdown viewer.
- This code was written but has not been run by its author before your review: run the tests first.
