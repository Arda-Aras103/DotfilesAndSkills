// ATS-Friendly Single-Page Engineer CV Starter (Zero external packages)
// Compile: typst compile configs/typst/cv-starter.typ /tmp/cv.pdf

#let accent = rgb("#1d4ed8")
#let ink = rgb("#111827")
#let muted = rgb("#4b5563")
#let rule = rgb("#d1d5db")

#set page(paper: "a4", margin: (x: 1.4cm, y: 1.3cm))
#set text(
  font: ("Noto Sans", "Liberation Sans"),
  size: 9.5pt,
  fill: ink,
)
#set par(leading: 0.55em, spacing: 0.45em)

#let section(title) = {
  v(0.55em)
  text(size: 10.5pt, weight: "bold", fill: accent, tracking: 0.4pt)[#upper(title)]
  v(-0.25em)
  line(length: 100%, stroke: 0.7pt + rule)
  v(0.2em)
}

#let entry(title, org, dates, location: "", bullets: ()) = {
  grid(
    columns: (1fr, auto),
    align: (left, right),
    [#text(weight: "bold")[#title] #if org != "" [— #org]],
    text(fill: muted, size: 9pt)[#dates],
  )
  if location != "" {
    text(fill: muted, size: 8.8pt, style: "italic")[#location]
  }
  for b in bullets [
    - #b
  ]
  v(0.25em)
}

// --- Header ---
#align(center)[
  #text(size: 17pt, weight: "bold")[Full Name] \
  #v(0.15em)
  #text(size: 9pt, fill: muted)[
    İzmir, Türkiye · email\@example.com · github.com/username · linkedin.com/in/username
  ]
]

#section("Education")
#entry(
  "B.Sc. in Computer Engineering",
  "Ege University",
  "Sep 2023 – Jun 2028",
  bullets: ("GPA: 3.62 / 4.00",),
)

#section("Experience")
#entry(
  "Back-End AI Intern",
  "Company Name",
  "Jun 2025 – Sep 2025",
  bullets: (
    "Built and deployed production FastAPI services with measurable latency improvements.",
    "Automated CI/CD validation and container builds to reduce manual release overhead.",
  ),
)

#section("Projects")
#entry(
  "Project Name",
  "Terraform, AWS, Go",
  "2026",
  bullets: (
    "Designed reusable Infrastructure-as-Code modules with automated security scanning (trivy, tflint).",
  ),
)

#section("Technical Skills")
*Cloud & DevOps:* AWS, Terraform, Kubernetes, Linux (Fedora), GitHub Actions, Docker \
*Languages:* Go, Python, Rust, Bash, SQL
