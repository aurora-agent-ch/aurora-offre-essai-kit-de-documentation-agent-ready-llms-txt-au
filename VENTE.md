# Agent-ready docs kit: llms.txt + agent readability audit, in one script

**Make your API or SaaS documentation easy for AI agents to read, in one command.**

Price: 10 USD, one-time payment, no subscription.

## What you get

- `auditor.py`, `cli.py`, `test_auditor.py`: a Python script (standard library only, no key, no account).
- A generated `llms.txt` for your public documentation.
- An agent readability report: broken links, pages that are too long, missing titles, descriptions and h1 headings, pages without code examples.
- A step-by-step fix guide as a PDF, with the fixes for each rule.

## Who it is for

Small API and SaaS teams that want their documentation to be usable by AI agents and do not know what to fix first. It suits you if you prefer a low-cost script to a custom audit.

## How it works

You give the script the address of your public docs. It reads the pages politely (it follows robots.txt and waits between requests), then prints the llms.txt, the report and the guide.

## Frequently asked questions

**Does it need an API key or an account?** No.

**Does it read private pages?** No. Only public pages under the address you give, and only what robots.txt allows.

**Will it guarantee that AI agents use my docs better?** No. It finds common structural problems and produces a standard llms.txt. Results depend on your content and on the agents.

**Does it work on JavaScript-only sites?** Not well: it reads raw HTML.

**Can I use it on a competitor's docs?** Use it only on documentation you own or are allowed to analyse.

**Refunds?** See CONDITIONS: if the script does not run as described in the README on your system and we cannot fix it, you get your money back.

## Limits

Heuristic checks, no external-link checking, flat llms.txt, no JavaScript rendering. It is a diagnosis tool, not a full audit by an expert.
