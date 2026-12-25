#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "google-genai>=3.8.0",
# ]
# ///
"""Free-tier pre-triage & opportunity filter powered by Gemini Decision 2.

Uses the Gemini Decisions API (v1beta, model="gemini-decision-2") which produces
0 output tokens and has a Google AI Studio Free Tier.

Privacy guardrail: Free Tier requests may be used by Google to improve products.
This script blocks private/PII file paths by default and scrubs obvious personal
identifiers from pasted web captures.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
import sys

MODEL = "gemini-decision-2"
ENV_FILE = Path.home() / ".config" / "gemini-api" / "env"

PRIVATE_PATH_MARKERS = (
    "profile.md",
    "documents/",
    "30-reports/",
    "50-personal/",
    ".env",
    "cv",
    "resume",
)

PII_PATTERNS = (
    re.compile(r"\barda\s+aras\s+[cç]avdur\b", re.IGNORECASE),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
)

PRESETS: dict[str, dict] = {
    "inbox": {
        "keep": {
            "type": "noul",
            "instructions": (
                "Is this item worth keeping for a 3rd-year Computer Engineering student in Turkey "
                "focused on DevOps/Cloud (AWS, Terraform, Kubernetes), Backend (Go, Rust, Python), "
                "AI/ML, Linux/Fedora, or English fluency?"
            ),
            "criteria": {
                "true_description": (
                    "Actionable, technically valuable, or directly relevant and eligible for a "
                    "Turkish CS student targeting DevOps/Cloud/Backend/AI."
                ),
                "false_description": (
                    "Clickbait, low-effort fluff, generic/empty TBA event, unpaid translation requiring "
                    "a foreign native language (e.g. Portuguese), or unrelated."
                ),
            },
        },
        "bucket": {
            "type": "choice",
            "instructions": "Which vault bucket best fits this item?",
            "criteria": {
                "career": "Relevant jobs, internships, scholarships, hackathons, or career events.",
                "drop": "Low-value clutter, ineligible program, or irrelevant item to discard.",
                "engineering": "DevOps, Cloud, AWS, Kubernetes, Backend, AI/ML, Linux, tools, or repos.",
                "media": "Films, series, games, or entertainment.",
                "study": "University coursework, research papers, or English learning.",
            },
        },
        "priority": {
            "type": "score",
            "instructions": "How high is the priority to act on or save this item?",
            "criteria": [
                "Drop: ineligible, irrelevant, or no value.",
                "Low: weak fit or vague/TBA details, archive or skip.",
                "Normal: useful reference or decent career event worth considering.",
                "High: actionable soon, strong technical or DevOps/Cloud/Backend career impact.",
            ],
        },
    },
    "opportunity": {
        "relevant": {
            "type": "noul",
            "instructions": (
                "Is this public listing relevant and eligible for a 3rd-year Computer Engineering student "
                "in Turkey (native Turkish, intermediate English) targeting DevOps/Cloud, Backend, or AI/ML "
                "internships, scholarships, or hackathons?"
            ),
            "criteria": {
                "true_description": (
                    "Matches student/junior/intern level or open scholarship/hackathon in Cloud/DevOps/Backend/AI, "
                    "accessible from Turkey or remote, with no disqualifying native-language or demographic barrier."
                ),
                "false_description": (
                    "Requires 3+ years senior experience, unrelated field, unpaid translation requiring another "
                    "native language (e.g. Portuguese), or restricted to an ineligible region."
                ),
            },
        },
        "category": {
            "type": "choice",
            "instructions": "Classify this opportunity.",
            "criteria": {
                "ai_ml": "AI, ML, LLM, or Data Engineering role/program.",
                "backend": "Backend or systems software engineering (Go, Rust, Python, distributed systems).",
                "devops_cloud": "DevOps, SRE, Cloud, AWS, Terraform, Kubernetes, or Platform Engineering.",
                "scholarship_event": "Scholarship, fellowship, hackathon, career summit, or student program.",
                "unrelated": "Outside software/cloud/engineering, wrong seniority, or ineligible.",
            },
        },
        "fit": {
            "type": "score",
            "instructions": "Rate overall fit for a 3rd-year DevOps/Cloud-leaning CS student in Turkey.",
            "criteria": [
                "No fit: ineligible or irrelevant.",
                "Weak fit: generic career event (e.g. TBA speakers) or tangential skills.",
                "Good fit: solid match on stack, level, or useful internship/event pipeline.",
                "Strong fit: direct DevOps/Cloud/Backend/AWS match at student/intern level.",
            ],
        },
    },
}


def load_env_key() -> None:
    """Load GEMINI_API_KEY from ~/.config/gemini-api/env if not already set."""
    if os.environ.get("GEMINI_API_KEY") or not ENV_FILE.is_file():
        return
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if line.startswith("GEMINI_API_KEY="):
            val = line.split("=", 1)[1].strip().strip('"').strip("'")
            if val:
                os.environ["GEMINI_API_KEY"] = val
            return


def check_private_path(path_str: str, allow_private: bool) -> None:
    if allow_private:
        return
    normalized = str(Path(path_str)).lower()
    for marker in PRIVATE_PATH_MARKERS:
        if marker in normalized:
            sys.exit(
                f"Blocked: '{path_str}' looks private/PII ('{marker}'). "
                "Free Tier data is used by Google to improve products. "
                "Pass --allow-private only if you are using a Paid Tier key or sanitized text."
            )


def scrub_pii(text: str) -> str:
    cleaned = text
    for pat in PII_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


def clean_web_paste(block: str, max_chars: int = 3500) -> str:
    """Strip noisy navbar/image-only markdown lines from pasted web captures."""
    out_lines: list[str] = []
    for raw in block.splitlines():
        s = raw.strip()
        if not s:
            continue
        # Skip pure image/icon/nav links
        if re.fullmatch(r"(\[?!\[[^\]]*\]\([^)]+\)\]?(\([^)]+\))?\s*)+", s):
            continue
        if re.fullmatch(r"-?\s*\[\s*\]\([^)]+\)", s):
            continue
        if s in {"TBA", "##### TBA", "Help", "Donate"}:
            continue
        out_lines.append(s)
    text = "\n".join(out_lines)
    if len(text) > max_chars:
        text = text[:max_chars] + "\n...[truncated]"
    return scrub_pii(text)


def extract_inbox_sections(raw_text: str) -> list[dict[str, str]]:
    """Extract pasted capture items from markdown (e.g. notes/00-inbox.md)."""
    body = raw_text
    # Skip frontmatter
    if body.startswith("---"):
        parts = body.split("---", 2)
        if len(parts) == 3:
            body = parts[2]
    # If there's a horizontal rule after personal checklist sections, start after it
    hr_match = re.search(r"\n---\s*\n", body)
    if hr_match and "Açık Profil" in body[: hr_match.start()]:
        body = body[hr_match.end() :]
    elif "<!-- Yakalama -->" in body:
        body = body.split("<!-- Yakalama -->", 1)[1]

    # Split by H1 headings (`# Title`) which mark pasted web pages/articles
    h1_matches = list(re.finditer(r"(?m)^#\s+(.+)$", body))
    if h1_matches:
        items: list[dict[str, str]] = []
        for idx, m in enumerate(h1_matches):
            start = m.start()
            end = h1_matches[idx + 1].start() if idx + 1 < len(h1_matches) else len(body)
            title = m.group(1).strip()
            snippet = clean_web_paste(body[start:end])
            if snippet:
                items.append({"title": title, "text": snippet})
        return items

    # Fallback: non-empty bullet/line items
    return extract_lines(body)


def extract_lines(raw_text: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for raw in raw_text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or s == "---":
            continue
        s = re.sub(r"^[-*]\s+(\[[ xX]\]\s+)?", "", s).strip()
        if not s:
            continue
        title = s.split("|", 1)[0].strip()[:90]
        items.append({"title": title, "text": scrub_pii(s)})
    return items


def format_result(preset: str, result, title: str | None = None) -> dict:
    out: dict = {"model": MODEL, "preset": preset}
    if title is not None:
        out["title"] = title
    out["answers"] = {}
    for q_name, ans in result.answers.items():
        if ans.type == "noul":
            out["answers"][q_name] = {
                "type": "noul",
                "p_yes": round(float(ans.noul), 4),
                "confidence": round(float(ans.confidence), 4),
            }
        elif ans.type == "choice":
            out["answers"][q_name] = {
                "type": "choice",
                "choice": ans.choice,
                "confidence": round(float(ans.confidence), 4),
                "probabilities": {
                    k: round(float(v), 4) for k, v in ans.probabilities.items()
                },
            }
        elif ans.type == "score":
            top_level = max(ans.probabilities, key=ans.probabilities.get)
            out["answers"][q_name] = {
                "type": "score",
                "score": round(float(ans.score), 4),
                "top_level": int(top_level),
                "top_label": ans.legend[top_level],
                "confidence": round(float(ans.confidence), 4),
            }
    return out


def passes_thresholds(item_res: dict, min_yes: float | None, min_score: float | None) -> bool:
    answers = item_res["answers"]
    if min_yes is not None:
        for ans in answers.values():
            if ans["type"] == "noul" and ans["p_yes"] < min_yes:
                return False
    if min_score is not None:
        for ans in answers.values():
            if ans["type"] == "score" and ans["score"] < min_score:
                return False
    return True


def eval_one(client, preset: str, text: str, title: str | None = None) -> dict:
    result = client.decisions.create(
        model=MODEL,
        input=text,
        questions=PRESETS[preset],
    )
    return format_result(preset, result, title=title)


def print_single_text(formatted: dict) -> None:
    header = f"[{formatted['model']} | preset={formatted['preset']}]"
    if formatted.get("title"):
        header += f" {formatted['title']}"
    print(header)
    for name, data in formatted["answers"].items():
        if data["type"] == "noul":
            print(f"  {name}: P(yes)={data['p_yes']:.2f} (conf={data['confidence']:.2f})")
        elif data["type"] == "choice":
            print(f"  {name}: {data['choice']} (conf={data['confidence']:.2f})")
        elif data["type"] == "score":
            print(
                f"  {name}: {data['score']:.2f}/3 -> [{data['top_level']}] {data['top_label']} "
                f"(conf={data['confidence']:.2f})"
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Free-tier triage/scoring with Gemini Decision 2 (0 output tokens)."
    )
    parser.add_argument(
        "--preset",
        choices=sorted(PRESETS.keys()),
        default="inbox",
        help="Question preset to run in a single pass (default: inbox).",
    )
    parser.add_argument("--file", help="Read public text input from a file.")
    parser.add_argument("--stdin", action="store_true", help="Read text input from stdin.")
    parser.add_argument("--batch", action="store_true", help="Evaluate multiple items from file/stdin.")
    parser.add_argument(
        "--split-mode",
        choices=("auto", "sections", "lines"),
        default="auto",
        help="How --batch splits input (default: auto).",
    )
    parser.add_argument("--min-yes", type=float, default=None, help="Filter threshold for noul P(yes).")
    parser.add_argument("--min-score", type=float, default=None, help="Filter threshold for score (0..3).")
    parser.add_argument("--workers", type=int, default=4, help="Max concurrent Free Tier requests (default: 4).")
    parser.add_argument("--dry-run", action="store_true", help="Print payload offline without calling API.")
    parser.add_argument("--json", action="store_true", help="Emit compact JSON output.")
    parser.add_argument(
        "--allow-private",
        action="store_true",
        help="Override private-path guard (use only with sanitized data or Paid Tier).",
    )
    parser.add_argument("text", nargs="*", help="Inline text to evaluate.")
    args = parser.parse_args()

    if args.file:
        check_private_path(args.file, args.allow_private)
        raw_text = Path(args.file).read_text(encoding="utf-8")
    elif args.stdin:
        raw_text = sys.stdin.read()
    elif args.text:
        raw_text = " ".join(args.text)
    else:
        sys.exit("Provide text as positional args, --stdin, or --file <path>.")

    if not raw_text.strip():
        sys.exit("Input text is empty.")

    if args.batch:
        mode = args.split_mode
        if mode == "auto":
            mode = "sections" if (args.file and args.file.endswith(".md")) or "\n# " in raw_text else "lines"
        items = extract_inbox_sections(raw_text) if mode == "sections" else extract_lines(raw_text)
        if not items:
            if args.json:
                print(json.dumps({"model": MODEL, "preset": args.preset, "count": 0, "items": []}))
            else:
                print("No items extracted.")
            return
        if args.dry_run:
            preview = [
                {"title": it["title"], "chars": len(it["text"]), "preview": it["text"][:160]}
                for it in items
            ]
            print(json.dumps({"dry_run": True, "model": MODEL, "preset": args.preset, "count": len(items), "items": preview}, indent=2, ensure_ascii=False))
            return

        load_env_key()
        if not os.environ.get("GEMINI_API_KEY"):
            sys.exit(
                "GEMINI_API_KEY is not set (checked env and ~/.config/gemini-api/env).\n"
                "Get a Free Tier key (no billing linked) from https://aistudio.google.com/apikey"
            )

        from google import genai

        client = genai.Client(http_options={"api_version": "v1beta"})
        results: list[dict] = [None] * len(items)  # type: ignore[list-item]
        with ThreadPoolExecutor(max_workers=max(1, min(args.workers, len(items)))) as pool:
            fut_map = {
                pool.submit(eval_one, client, args.preset, it["text"], it["title"]): idx
                for idx, it in enumerate(items)
            }
            for fut in as_completed(fut_map):
                idx = fut_map[fut]
                res = fut.result()
                res["passed_filter"] = passes_thresholds(res, args.min_yes, args.min_score)
                results[idx] = res

        filtered = [r for r in results if r["passed_filter"]] if (args.min_yes is not None or args.min_score is not None) else results
        if args.json:
            print(json.dumps({"model": MODEL, "preset": args.preset, "total": len(results), "matched": len(filtered), "items": filtered}, ensure_ascii=False, indent=2))
            return

        for r in filtered:
            print_single_text(r)
        return

    # Single-item mode
    text = scrub_pii(raw_text.strip())
    if args.dry_run:
        payload = {
            "dry_run": True,
            "api_version": "v1beta",
            "model": MODEL,
            "preset": args.preset,
            "input_preview": text[:200],
            "questions": PRESETS[args.preset],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    load_env_key()
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit(
            "GEMINI_API_KEY is not set (checked env and ~/.config/gemini-api/env).\n"
            "Get a Free Tier key (no billing linked) from https://aistudio.google.com/apikey"
        )

    from google import genai

    client = genai.Client(http_options={"api_version": "v1beta"})
    formatted = eval_one(client, args.preset, text)
    if args.json:
        print(json.dumps(formatted, ensure_ascii=False))
        return
    print_single_text(formatted)


if __name__ == "__main__":
    main()
