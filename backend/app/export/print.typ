// Paperback interior for KDP Print (feature 1), filled from `sys.inputs.book` (JSON built by
// app/export/print_pdf.py). Every text of the book arrives as a JSON string and is placed as
// plain text, never evaluated as Typst markup.
#let data = json(bytes(sys.inputs.book))
#let s = data.settings

#set document(title: data.title, author: data.author)
#set text(font: "Libertinus Serif", lang: data.lang, hyphenate: true, size: s.font_size * 1pt)
#set par(justify: true, leading: 0.6em, spacing: 0.6em, first-line-indent: 1.2em)
#set page(
  width: s.width * 1in,
  height: s.height * 1in,
  margin: (inside: s.inside * 1in, outside: s.outside * 1in, top: s.top * 1in, bottom: s.bottom * 1in),
)

// One paragraph: runs of plain, bold and italic text
#let runs(rs) = {
  for r in rs {
    if r.bold and r.italic { strong(emph(r.text)) } else if r.bold { strong(r.text) } else if r.italic {
      emph(r.text)
    } else { r.text }
  }
}

// The first paragraph after a heading or a scene break is not indented. The marker at the
// end tells the header and footer that the page after it may be an empty left page.
#let body(paras) = {
  let first = true
  for p in paras {
    if p == "scene" {
      v(0.6em)
      align(center)[\* \* \*]
      v(0.6em)
      first = true
    } else {
      if first { par(first-line-indent: 0pt, runs(p)) } else { par(runs(p)) }
      first = false
    }
  }
  [#metadata("end") <section-end>]
}

// An empty page inserted before a chapter that has to start on a right page
#let empty-page() = {
  let page = here().page()
  let ends = query(<section-end>).any(e => e.location().page() == page - 1)
  let opens = query(heading.where(level: 1)).any(h => h.location().page() == page + 1)
  ends and opens
}

#show heading.where(level: 1): it => {
  v(18%)
  align(center, text(size: 1.4em, weight: "regular", it.body))
  v(2.5em)
}

#let opener(label, title) = {
  pagebreak(to: "odd", weak: true)
  heading(level: 1, {
    label
    if title != "" {
      linebreak()
      text(size: 0.8em, style: "italic", title)
    }
  })
}

// --- Title page and copyright page (no numbers, no header)
#align(center + horizon)[
  #text(size: 2.2em, data.title)
  #if data.subtitle != "" {
    v(0.8em)
    text(size: 1.2em, style: "italic", data.subtitle)
  }
  #if data.author != "" {
    v(3em)
    text(size: 1.2em, data.author)
  }
]
#pagebreak()
#align(bottom)[
  #set par(justify: false, first-line-indent: 0pt)
  #set text(size: 0.85em)
  #for line in data.copyright [#line #linebreak()]
]

// --- Front matter (content notes, "Previously", blurb in front)
#for section in data.front {
  opener(section.heading, "")
  body(section.paras)
}

// --- Main matter with page numbers and running heads
#set page(
  footer: context if not empty-page() {
    align(center, text(size: 0.85em, counter(page).display("1")))
  },
  header: context {
    let page = here().page()
    let opens = query(heading.where(level: 1)).any(h => h.location().page() == page)
    if not opens and not empty-page() {
      set text(size: 0.8em, style: "italic")
      if calc.even(page) { align(left, data.author) } else { align(right, data.title) }
    }
  },
)
#pagebreak(to: "odd", weak: true)
#counter(page).update(1)
#for chapter in data.chapters {
  opener(chapter.label, chapter.title)
  body(chapter.paras)
}

// --- Back matter (appendices, blurb at the back, acknowledgements, about the author)
#for section in data.back {
  opener(section.heading, "")
  body(section.paras)
}
