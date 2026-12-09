# KDP listing texts: limits and rules (M15)

BookForge generates the texts needed for an Amazon KDP listing: book description (blurb),
tagline, seven keywords, category suggestions, an author bio draft and a reading excerpt.
This page collects the KDP rules the generator and the checks in the UI are based on.

Researched on 2026-12-01. KDP changes its rules from time to time; check the linked help
pages before publishing. The constants live in `backend/app/marketing/rules.py`.

## Book description (blurb)

| Rule | Value | Source |
|---|---|---|
| Maximum length | 4,000 characters | [KDP: Write a Book Description][desc] |
| HTML tags count toward the limit | yes ("test" in bold counts as 11 characters) | [desc] |
| Supported HTML | `<br>`, `<p>`, `<b>`, `<em>`, `<i>`, `<u>`, `<h4>`–`<h6>`, `<ol>`, `<ul>`, `<li>` | [desc] |
| Not supported | `<h1>`–`<h3>` and every other tag | [desc] |
| Recommended length | around a 150-word paragraph (advice, not a rule) | [desc] |

Not allowed in the description ([desc], [Metadata Guidelines][meta]):

- phone numbers, mail addresses, email addresses, website URLs
- reviews, quotes or testimonials, requests for reviews
- advertisements or promotional material
- time-sensitive information (tour dates, "now available")
- availability, price or alternative ordering information
- Unicode emojis
- keyword or tag lists

How BookForge applies it: Claude writes the blurb directly as KDP HTML using only the
supported tags. The UI shows the character count including tags and warns about a length
over 4,000, unsupported tags, URLs/emails/phone numbers and emojis. Paste the text into the
**Source** view of the KDP description editor.

## Keywords

| Rule | Value | Source |
|---|---|---|
| Number | up to 7 keywords or short phrases | [KDP: Keywords][kw] |
| Length per box | 50 characters (the field enforces it; the help page only says to watch the field's limit) | [kw], [Kindlepreneur][kp], [Reedsy][reedsy] |
| Recommended form | phrases of 2–3 words | [meta] |

Avoid ([kw], [meta]):

- information already in the title, subtitle or contributor fields
- words already covered by the chosen categories
- subjective claims ("best novel ever"), sales rank ("bestselling")
- time-sensitive terms ("new", "on sale", "available now"), promotions ("free")
- names of other authors, brands you do not own
- Amazon program names (e.g. "Kindle Unlimited", "KDP Select")
- quotation marks, HTML tags, spelling/plural variants of the same term

How BookForge applies it: Claude suggests exactly 7 distinct phrases. The UI counts
characters per keyword and warns about more than 50 characters, quotes, HTML, banned
terms, duplicates and words from the book title.

## Categories

| Rule | Value | Source |
|---|---|---|
| Number | 3 categories, picked from the KDP category list during setup | [KDP: Categories][cat], [meta] |
| Depends on | primary audience and primary marketplace | [cat] |
| Marketplaces | category trees differ per marketplace (e.g. Amazon.com vs. Amazon.de) | [cat] |
| Extra categories | no request process anymore; choose the closest matching category | [cat] |
| Delay | up to 72 hours until the book shows in new categories | [cat] |

How BookForge applies it: Claude suggests three category paths for the marketplace of the
book language (German: Amazon.de, English: Amazon.com) with a short reason each. These are
suggestions only: pick the matching entries in the KDP category picker.

## Author bio

KDP shows the bio from Amazon Author Central. Amazon's help pages state no character limit
([Author Central help][ac]); one guide mentions 2,000 characters. BookForge drafts a bio of
roughly 80–180 words without URLs or contact details. It can be taken over as "About the
author" for the back matter of the book.

## Tagline and reading excerpt

There is no KDP field for a tagline; it is meant for ads, social media and the A+ content
(BookForge limits it to 150 characters). The reading excerpt is a verbatim passage from the
first chapters that Claude picks as a strong opening; it is meant for a website, newsletter
or social media (Amazon's own "Look inside" is generated from the book file).

## A+ content and cover briefing

A+ content (image-and-text modules below the book description) is set up in KDP under
Marketing; the available modules and their text limits are shown there and can change.
BookForge drafts up to 5 modules and keeps headlines under 100 and texts under 500 characters
as its own guideline so they fit common modules; the same contact-data and emoji checks as for
the blurb apply. The cover briefing is not a KDP field: it is a starting point for a designer
or an image AI; check KDP's cover guidelines for the current size and format.

## Title and subtitle (for reference)

Title and subtitle together must be fewer than 200 characters, contain only the actual title
as on the cover, no HTML and no promotional words ([meta]).

[desc]: https://kdp.amazon.com/en_US/help/topic/G201189630
[kw]: https://kdp.amazon.com/en_US/help/topic/G201298500
[cat]: https://kdp.amazon.com/en_US/help/topic/G200652170
[meta]: https://kdp.amazon.com/en_US/help/topic/G201097560
[ac]: https://kdp.amazon.com/en_US/help/topic/G200644310
[kp]: https://kindlepreneur.com/7-kindle-keywords
[reedsy]: https://reedsy.com/blog/amazon-keywords/
