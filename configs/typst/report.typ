// Clean Academic / Technical Report Template (Zero external packages)
// Compile: typst compile configs/typst/report.typ /tmp/report.pdf
// Watch:   typst watch configs/typst/report.typ /tmp/report.pdf

#let accent = rgb("#3b5bdb")
#let ink = rgb("#1f2328")
#let muted = rgb("#57606a")
#let surface = rgb("#f6f8fa")
#let border = rgb("#d0d7de")

#set document(title: "Teknik Rapor Şablonu", author: "Arda Aras Çavdur")
#set page(
  paper: "a4",
  margin: (x: 2.2cm, y: 2.2cm),
  header: align(right, text(size: 8.5pt, fill: muted)[BIM / Engineering Report]),
  footer: context align(right, text(size: 8.5pt, fill: muted)[#counter(page).display("1 / 1", both: true)]),
)
#set text(
  font: ("Noto Sans", "Liberation Sans"),
  size: 10.5pt,
  fill: ink,
  lang: "tr",
)
#set par(justify: true, leading: 0.65em)
#set heading(numbering: "1.1")

#show heading.where(level: 1): it => {
  v(0.8em)
  text(size: 13.5pt, weight: "bold", fill: accent)[#it]
  v(0.3em)
}
#show heading.where(level: 2): it => {
  v(0.6em)
  text(size: 11.5pt, weight: "semibold", fill: ink)[#it]
  v(0.2em)
}
#show raw.where(block: true): it => block(
  width: 100%,
  fill: surface,
  stroke: 0.6pt + border,
  radius: 4pt,
  inset: 10pt,
  text(font: ("JetBrainsMono NF", "DejaVu Sans Mono"), size: 9pt, it),
)
#show raw.where(block: false): it => box(
  fill: surface,
  inset: (x: 3pt, y: 1pt),
  outset: (y: 1.5pt),
  radius: 2pt,
  text(font: ("JetBrainsMono NF", "DejaVu Sans Mono"), size: 9.2pt, it),
)

#let callout(title, body) = block(
  width: 100%,
  fill: surface,
  stroke: (left: 3pt + accent, rest: 0.5pt + border),
  radius: (right: 4pt),
  inset: 10pt,
  [
    #text(weight: "bold", fill: accent)[#title] \
    #body
  ],
)

// --- Title Block ---
#block(width: 100%, below: 1.2em)[
  #text(size: 19pt, weight: "bold", fill: ink)[Rapor Başlığı] \
  #v(0.2em)
  #text(size: 10pt, fill: muted)[Arda Aras Çavdur · Ege Üniversitesi Bilgisayar Mühendisliği · #datetime.today().display()]
  #v(0.4em)
  #line(length: 100%, stroke: 0.8pt + border)
]

= Özet
Bu şablon harici paket gerektirmez; `typst compile` ile milisaniyeler içinde temiz PDF üretir.

#callout("Not", [Tablo, kod bloğu ve matematiksel ifadeler (`$O(n log n)$`) doğrudan desteklenir.])

= Mimari ve Uygulama
Örnek kod bloğu:

```bash
typst watch report.typ report.pdf
```

#table(
  columns: (auto, 1fr, auto),
  inset: 7pt,
  stroke: 0.5pt + border,
  fill: (_, row) => if row == 0 { surface } else { none },
  [*Bileşen*], [*Açıklama*], [*Durum*],
  [`typst`], [Hızlı PDF derleyici], [Hazır],
  [`d2`], [Koddan mimari diyagram], [Hazır],
)
