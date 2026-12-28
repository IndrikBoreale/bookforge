# KDP paperback rules: margins, page limits, spine (feature 1)

BookForge typesets the paperback interior as a print-ready PDF for KDP Print (Export page,
**Paperback PDF for KDP Print**). This page collects the KDP rules the layout and the warnings
are based on.

Checked on 2026-12-10 against KDP's English help pages. KDP changes its rules from time to time,
and KDP's previewer has the final word; check the linked pages before publishing. The
constants live in `backend/app/export/print_pdf.py`; `backend/tests/test_print_pdf.py` pins
them.

## Trim sizes

| Rule | Value | Source |
|---|---|---|
| Regular trim sizes (inches) | 5 × 8, 5.06 × 7.81, 5.25 × 8, 5.5 × 8.5, 6 × 9 | [Trim, bleed and margins][trim], [Submission guidelines][submit] |
| Most common in the U.S. | 6 × 9 | [trim], [Print options][print] |
| Large sizes (wider than 6.12 in or taller than 9 in) | 6.14 × 9.21 up to 8.5 × 11 and 8.27 × 11.69 | [trim] |

How BookForge applies it: the five regular sizes are offered (`TRIMS`). 5.5 × 8.25 is not
a KDP size and is not offered. Large sizes are left out on purpose: their page limits differ
(for example 8.5 × 11 allows at most 590 pages on white paper), and a novel rarely uses them.

## Margins (no bleed)

| Page count | Minimum inside margin (gutter) | Source |
|---|---|---|
| 24 to 150 | 0.375 in (9.6 mm) | [trim], [submit] |
| 151 to 300 | 0.5 in (12.7 mm) | [trim], [submit] |
| 301 to 500 | 0.625 in (15.9 mm) | [trim], [submit] |
| 501 to 700 | 0.75 in (19.1 mm) | [trim], [submit] |
| 701 to 828 | 0.875 in (22.3 mm) | [trim], [submit] |

| Rule | Value | Source |
|---|---|---|
| Top, bottom and outside margin, no bleed | at least 0.25 in (6.4 mm) | [trim], [submit] |
| Same, with bleed | at least 0.375 in (9.6 mm) | [trim], [submit] |
| Top, bottom and outside must match | no | [trim] |

How BookForge applies it: the book has no bleed. The inside margin is KDP's minimum for the
page count plus 0.2 in (`INSIDE_MIN`, `INSIDE_EXTRA`); outside 0.5 in, top 0.6 in and bottom
0.7 in are well above the 0.25 in minimum (`OUTSIDE`, `TOP`, `BOTTOM`).

## Page count

| Rule | Value | Source |
|---|---|---|
| Minimum | 24 pages (rounded up to an even number) | [trim], [submit] |
| Maximum, black ink on white paper | 828 pages | [trim], [submit] |
| Maximum, black ink on cream paper | 776 pages | [trim], [submit] |
| Does the maximum depend on the trim size? | Not for the five regular sizes; yes for large sizes | [trim], [submit] |

How BookForge applies it: warnings `too_few_pages` under 24 pages (`MIN_PAGES`) and
`too_many_pages` over 828 (white) or 776 (cream) pages (`MAX_PAGES`). Groundwood paper and
color ink are not offered.

## Spine

| Rule | Value | Source |
|---|---|---|
| Spine width | page count × paper thickness | [Create a paperback cover][cover], [submit] |
| White paper, black ink | 0.002252 in (0.0572 mm) per page | [cover], [submit] |
| Cream paper, black ink | 0.0025 in (0.0635 mm) per page | [cover], [submit] |
| Spine text allowed | books with more than 79 pages | [cover], [submit] |
| Spine text with KDP's Cover Creator | at least 80 pages | [cover] |
| Space between spine text and spine edge | at least 0.0625 in (1.6 mm) | [cover] |

How BookForge applies it: the spine width is shown in inches and millimetres (`PAPER`), and
the warning `no_spine_text` appears under 80 pages (`SPINE_TEXT_PAGES`). One note on the
cover page says "at least 79 pages" while its spine-text section and the submission
guidelines say "more than 79 pages"; BookForge follows the stricter reading (80). The cover
itself is not created; KDP's cover calculator takes the page count and paper.

## Not checked

- Color ink (standard and premium) and groundwood paper: BookForge does not offer them. The
  help pages disagree on the standard color thickness (0.002252 in on the cover page, 0.002347
  in on the submission guidelines).
- The extra 0.2 in on the inside margin is BookForge's own safety margin, not a KDP rule.

[trim]: https://kdp.amazon.com/en_US/help/topic/GVBQ3CMEQW3W2VL6
[submit]: https://kdp.amazon.com/en_US/help/topic/G201857950
[print]: https://kdp.amazon.com/en_US/help/topic/G201834180
[cover]: https://kdp.amazon.com/en_US/help/topic/G201953020
