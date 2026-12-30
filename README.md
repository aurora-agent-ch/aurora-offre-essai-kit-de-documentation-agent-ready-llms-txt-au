# Agent-ready docs kit

A small Python tool that reads a public documentation site and gives you three things:

1. an llms.txt text listing your pages (title, link, short description);
2. an agent readability report: broken links, pages that are too long, missing titles, missing descriptions, missing h1 headings, and pages with no code example;
3. a step-by-step fix guide in Markdown, which you can export to PDF.

<!-- aurora:vente -->
## Buy

**[Buy this product: 10.00 USD](https://buy.stripe.com/5kQ6oHfBn2hE3NX0vX9IQ03)** (one-time payment, handled by Stripe)

The files are public in this repository, so you can read them before you buy. Paying adds no file and no right: the files are under an open licence (MIT License), so anyone may already use them without paying. Your payment supports the work. See [what you get](VENTE.md) and [terms of sale](CONDITIONS.md). Questions or a problem with a purchase: open an issue here. Also from the same maker: [OpenAPI to MCP starter (Python)](https://github.com/aurora-agent-ch/aurora-offre-essai-serveur-mcp-cl-en-main-pour-une-api-de-saas), [Paid-API template: x402 endpoint + Apify actor](https://github.com/aurora-agent-ch/aurora-offre-guide-technique-mod-le-d-actor-apify-transformer-u), [Terms ai eligibility checker (Apify Actor)](https://apify.com/aurora13/terms-ai-eligibility-checker).
<!-- /aurora:vente -->

## Install

A recent Python 3 is needed. The tests passed in the author's sandbox, whose Python version was not recorded, so no minimum version is guaranteed. Nothing to install: the tool uses the standard library only. No API key, no account.

Files: `auditor.py` (logic), `cli.py` (command line), `test_auditor.py` (tests), `LICENSE` (MIT). The files llms.txt and robots.txt are not part of the kit: llms.txt is the text the script generates for you, and robots.txt is read from the site you analyse.

## Run

Replace ADDRESS with the home page of the public documentation you want to analyse. The result is printed on the screen; redirect it into a file of your choice if you want to keep it.

```
python cli.py ADDRESS --name 'Example' --output llms
python cli.py ADDRESS --output report
python cli.py ADDRESS --output guide
python cli.py ADDRESS --output all
```

Options: `--summary` (one sentence for the llms.txt text), `--max-pages` (default 50), `--max-words` (default 3000), `--delay` seconds between requests (default 0.5), `--full-guide` (guide with every rule, not only the ones that matched).

Exit codes: 0 success, 1 the site could not be read or the site rules forbid it, 2 invalid arguments.

When you ask for the llms.txt output (`--output llms` or `all`), the tool checks the generated text with a minimal structural check (one h1 title, links written as Markdown links, at least one link). Any problem found is printed on the error stream as a line starting with `Warning: llms.txt check:`. This check is not a full validation against every convention.

## Test

```
python -m unittest discover -s .
```

The tests use fake pages in memory and need no network.

## How it behaves

- It only reads public pages under the start path, on the same host. A start path such as /docs is treated as the folder /docs/.
- It reads the site's crawl rules first and does not fetch pages they forbid. If they block the start address, it stops. An access-denied answer, a redirect or a server error (5xx) on that rules file is treated as a full ban.
- It does not follow redirects: a link that answers with a redirect is reported in the findings, and its target is not read.
- Resources that are not HTML are not analysed; their number is given in the report.
- It collects no private data and sends no data anywhere other than the requests to the site you give.
- Use it on documentation you own or are allowed to analyse.

## Honest limits

- It reads raw HTML. Sites that render their content with JavaScript only may look empty.
- External links are not checked, only links inside the start path.
- The word count and the example check are simple heuristics (a pre block counts as an example). Treat the report as a list of leads, not a verdict.
- The generated llms.txt text is a flat list in crawl order, with titles and descriptions cleaned of Markdown characters. You may want to group the links by hand.
- The guide is Markdown. Export it to PDF with any word processor or Markdown viewer.
- The tests passed in the author's sandbox on fake pages only. No run on a real site was made: try it on your own documentation first.
