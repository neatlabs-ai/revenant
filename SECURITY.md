# Security Policy

## Reporting a vulnerability

If you find a security issue in REVENANT itself (not in a site it audits),
please report it privately rather than opening a public issue.

- Email: **security@neatlabs.ai** *(update to your preferred address)*
- Please include a description, reproduction steps, and impact.

You'll get an acknowledgement within a few business days. Please give a
reasonable window to remediate before any public disclosure.

## Scope

In scope: the auditor's own code paths — the capture layer, detectors, the
web app's routes (SSRF, injection, path handling), and dependency risks.

Out of scope: findings REVENANT reports about third-party websites. Those are
analysis output, not vulnerabilities in this project.

## Ethical use

REVENANT is a **defensive** privacy-assessment tool. It loads sites in a
headless browser and inspects their tracking behaviour.

- Only audit systems you own or are explicitly authorised to test.
- The web UI binds to `127.0.0.1` by default. Do not expose it to untrusted
  networks — it drives a real browser against arbitrary URLs.
- Do not use REVENANT to facilitate tracking, deanonymisation, or any activity
  that harms users' privacy. That is the opposite of the point.
