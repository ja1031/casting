# Theater casting feed

Checks theater casting pages once a day and publishes new audition text as RSS.

## Put it online (about 5 minutes, free)
1. Create a public GitHub repository and upload everything in this folder, including the hidden `.github` folder.
2. In the repository: Settings > Pages > Source: **GitHub Actions**.
3. Actions tab > "Update casting feed" > **Run workflow**.
4. Your feeds: `https://ja1031.github.io/casting/all.xml` (every region) and `/los-angeles.xml`.

## Email
Connect Zapier (or similar) to `all.xml` only. It gets at most one item a day, combining everything new, and none on days with nothing new. Extra runs the same day are held for the next day. The region feeds have one item per notice, so they can trigger several emails.

## Add a region
Add rows to `sources.json` with a new `region`, such as `"seattle"`. The next run creates `seattle.xml` and adds those theaters to `all.xml`.
- `mode: "all"`: a page only about auditions; any new text is reported.
- `mode: "casting"`: a general jobs page; only acting-related text is reported.
- `mode: "board"`: a listings board; each listing is opened and judged on its own.
- `pay`: `confirmed` or `unconfirmed`, with the evidence in `pay_basis`. Pay is typed in by hand, not detected.

## Change the filters
Edit `filters.json`. The next run rebuilds the list with the new settings.
- A role matches if its age range overlaps `age_min`-`age_max` and it is male, any gender, or doesn't say.
- A role that lists ethnicities must include Caucasian/white or be open to all. Roles that don't mention it stay in.
- `already_auditioned`: show titles to hide, such as `["The Counter"]`.
- `include_notices_without_role_details: false` hides notices that don't describe their roles.
- Regions in `regions_needing_housing_or_high_pay` only show notices that mention housing or pay at least `high_pay_per_week`. Others are listed under "Held back" on the web page.
- A theater with `"skip": "reason"` in `sources.json` isn't checked. Delete that line to bring it back.

## What it reports
- First check: matching notices that show an upcoming audition date.
- After that: any new or changed notice that matches.
- Pages that can't be read are marked on the web page, not in the feed.

The filters read plain text, so an unusual breakdown can be misjudged. It can't read PDFs, social media, Actors Access, Backstage or the Equity portal.
