# Theater casting feed

Checks theater casting pages once a day and publishes new audition text as RSS.

## Put it online (about 5 minutes, free)
1. Create a public GitHub repository and upload everything in this folder, including the hidden `.github` folder.
2. In the repository: Settings > Pages > Source: **GitHub Actions**.
3. Actions tab > "Update casting feed" > **Run workflow**.
4. Your feeds: `https://ja1031.github.io/casting/all.xml` (every region) and `/los-angeles.xml`.

## Add a region
Add rows to `sources.json` with a new `region`, such as `"seattle"`. The next run creates `seattle.xml` and adds those theaters to `all.xml`.
- `mode: "all"`: a page only about auditions; any new text is reported.
- `mode: "casting"`: a general jobs page; only acting-related text is reported.
- `pay`: `confirmed` or `unconfirmed`, with the evidence in `pay_basis`. Pay is typed in by hand, not detected.

## What it reports
- First check: an item only if the page shows an upcoming audition date.
- After that: any new text on the page. Some of it will be minor wording changes.
- If a page can't be read three days running, you get an item telling you to check it by hand.

It can't read PDFs, social media, Actors Access, Backstage or the Equity portal.
