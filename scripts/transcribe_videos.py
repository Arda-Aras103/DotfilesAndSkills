#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.12.*"
# dependencies = [
#   "faster-whisper>=1.2.0,<2",
#   "av>=11,<16",
#   "nvidia-cublas-cu12>=12.0,<13",
#   "nvidia-cudnn-cu12>=9.0,<10",
# ]
# ///
"""Transcribe local videos into timestamped Markdown and SRT files using faster-whisper."""

from __future__ import annotations

import argparse
import importlib.util
import inspect
import os
import re
import sys
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_DIR = WORKSPACE_ROOT / "videos"
DEFAULT_OUTPUT_DIR = DEFAULT_INPUT_DIR / "transcripts"
DEFAULT_MODEL = "turbo"
DEFAULT_LANGUAGE = "auto"
AWS_PROMPT = (
    "AWS Eğitimi dersi. EC2, VPC, Subnet, S3, EBS, EFS, IAM, Route 53, "
    "CloudFront, ALB, NLB, NAT Gateway, Internet Gateway, Auto Scaling, "
    "ECS, EKS, Docker, Kubernetes, Lambda, RDS, WAF, CloudWatch, CodeBuild, "
    "CodeDeploy, Elastic IP, Snapshot, Availability Zone, Region, On-prem, "
    "Cost Optimization, Serverless, Terraform."
)
PROMPT_PRESETS: dict[str, str] = {"aws": AWS_PROMPT}
MEDIA_EXTENSIONS = {".mp4", ".mkv", ".webm", ".mov", ".m4a", ".mp3", ".wav"}
CUDA_PACKAGE_MODULES = ("nvidia.cublas.lib", "nvidia.cudnn.lib")
_REEXEC_ENV = "_TRANSCRIBE_LD_REEXEC"


@dataclass(frozen=True)
class SegmentData:
    """Normalized transcription segment."""

    start: float
    end: float
    text: str


def natural_sort_key(path: Path) -> tuple[tuple[int, int | str], ...]:
    """Return a sort key that orders numeric prefixes naturally."""
    normalized = unicodedata.normalize("NFC", path.name).casefold()
    parts = re.split(r"(\d+)", normalized)
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part)
        for part in parts
        if part
    )


def normalize_stem(path: Path) -> str:
    """Return the NFC-normalized filename stem."""
    return unicodedata.normalize("NFC", path.stem)


def discover_videos(input_dir: Path, only: str | None = None) -> list[Path]:
    """Discover supported media files in input_dir sorted naturally."""
    if not input_dir.exists() or not input_dir.is_dir():
        return []

    needle = unicodedata.normalize("NFC", only).casefold() if only else None
    matched: list[Path] = []
    for entry in input_dir.iterdir():
        if not entry.is_file() or entry.suffix.lower() not in MEDIA_EXTENSIONS:
            continue
        if needle:
            raw_cf = entry.name.casefold()
            nfc_cf = unicodedata.normalize("NFC", entry.name).casefold()
            if needle not in raw_cf and needle not in nfc_cf:
                continue
        matched.append(entry)

    matched.sort(key=natural_sort_key)
    return matched


def resolve_targets(
    targets: list[Path],
    input_dir: Path | None = None,
    output_dir: Path | None = None,
    only: str | None = None,
) -> list[tuple[Path, Path]]:
    """Resolve positional files/dirs or fallback input_dir into (media_path, output_dir) pairs."""
    pairs: list[tuple[Path, Path]] = []
    seen: set[Path] = set()

    def _add(media_path: Path, out_dir: Path) -> None:
        resolved = media_path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            pairs.append((media_path, out_dir))

    if targets:
        for target in targets:
            if target.is_file():
                _add(target, output_dir if output_dir is not None else target.parent / "transcripts")
            elif target.is_dir():
                dest = output_dir if output_dir is not None else target / "transcripts"
                for video in discover_videos(target, only):
                    _add(video, dest)
    else:
        base_dir = input_dir if input_dir is not None else DEFAULT_INPUT_DIR
        dest = output_dir if output_dir is not None else base_dir / "transcripts"
        for video in discover_videos(base_dir, only):
            _add(video, dest)

    return pairs


def resolve_language(language: str) -> str | None:
    """Convert 'auto' or blank language into None for Whisper auto-detection."""
    cleaned = language.strip().lower()
    if not cleaned or cleaned == "auto":
        return None
    return cleaned


def resolve_prompt(prompt: str | None, preset: str) -> str | None:
    """Resolve effective initial_prompt from explicit --prompt or named preset."""
    if prompt is not None and prompt.strip():
        return prompt.strip()
    if preset and preset != "none":
        return PROMPT_PRESETS.get(preset)
    return None


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS,mmm using integer millisecond rounding."""
    total_ms = round(max(0.0, seconds) * 1000)
    hours, rem_ms = divmod(total_ms, 3_600_000)
    minutes, rem_ms = divmod(rem_ms, 60_000)
    secs, ms = divmod(rem_ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def format_md_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS using integer second rounding."""
    total_sec = round(max(0.0, seconds))
    hours, rem_sec = divmod(total_sec, 3600)
    minutes, secs = divmod(rem_sec, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def build_srt(segments: Iterable[SegmentData]) -> str:
    """Render segments into 1-indexed SRT subtitle text."""
    blocks: list[str] = []
    index = 1
    for seg in segments:
        cleaned = seg.text.strip()
        if not cleaned:
            continue
        start_str = format_srt_timestamp(seg.start)
        end_str = format_srt_timestamp(max(seg.end, seg.start))
        blocks.append(f"{index}\n{start_str} --> {end_str}\n{cleaned}")
        index += 1
    return ("\n\n".join(blocks) + "\n") if blocks else ""


def _yaml_quote(value: str) -> str:
    """Escape a scalar string for safe single-line YAML double-quoting."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def build_markdown(
    title: str,
    source_name: str,
    duration_sec: float,
    model_name: str,
    language: str,
    segments: Iterable[SegmentData],
    paragraph_gap_sec: float = 2.0,
    max_paragraph_sec: float = 45.0,
) -> str:
    """Render segments into YAML-frontmattered Markdown grouped into readable paragraphs."""
    clean_segments = [
        SegmentData(seg.start, max(seg.end, seg.start), seg.text.strip())
        for seg in segments
        if seg.text.strip()
    ]

    paragraphs: list[tuple[float, list[str]]] = []
    current_start: float | None = None
    last_end: float = 0.0
    current_texts: list[str] = []

    for seg in clean_segments:
        if current_start is None:
            current_start = seg.start
            current_texts = [seg.text]
            last_end = seg.end
            continue

        gap = seg.start - last_end
        span = seg.end - current_start
        if gap >= paragraph_gap_sec or span >= max_paragraph_sec:
            paragraphs.append((current_start, current_texts))
            current_start = seg.start
            current_texts = [seg.text]
        else:
            current_texts.append(seg.text)
        last_end = max(last_end, seg.end)

    if current_start is not None and current_texts:
        paragraphs.append((current_start, current_texts))

    transcribed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "---",
        f"title: {_yaml_quote(title)}",
        f"source: {_yaml_quote(source_name)}",
        f"duration: {_yaml_quote(format_md_timestamp(duration_sec))}",
        f"language: {_yaml_quote(language)}",
        f"model: {_yaml_quote(model_name)}",
        f"transcribed_at: {_yaml_quote(transcribed_at)}",
        "---",
        "",
        f"# {title}",
        "",
    ]
    for start_ts, texts in paragraphs:
        lines.append(f"**[{format_md_timestamp(start_ts)}]** {' '.join(texts)}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def is_already_transcribed(srt_path: Path, md_path: Path) -> bool:
    """Return True when valid outputs exist, allowing empty SRT for completed silent clips."""
    if not (srt_path.is_file() and md_path.is_file()):
        return False
    md_size = md_path.stat().st_size
    if md_size <= 0:
        return False
    if srt_path.stat().st_size > 0:
        return True
    try:
        with md_path.open("r", encoding="utf-8", errors="replace") as fh:
            return "transcribed_at:" in fh.read(512)
    except OSError:
        return False


def atomic_write_outputs(
    srt_path: Path,
    md_path: Path,
    srt_content: str,
    md_content: str,
) -> None:
    """Atomically write SRT and Markdown outputs via sibling temporary files."""
    srt_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)

    srt_tmp = srt_path.with_name(f"{srt_path.name}.tmp")
    md_tmp = md_path.with_name(f"{md_path.name}.tmp")
    try:
        srt_tmp.write_text(srt_content, encoding="utf-8")
        md_tmp.write_text(md_content, encoding="utf-8")
        os.replace(srt_tmp, srt_path)
        os.replace(md_tmp, md_path)
    finally:
        for tmp in (srt_tmp, md_tmp):
            if tmp.exists():
                tmp.unlink(missing_ok=True)


def collect_cuda_lib_dirs() -> list[Path]:
    """Locate NVIDIA cuBLAS and cuDNN shared library directories in the active Python env."""
    found: list[Path] = []
    seen: set[str] = set()

    def _add(candidate: Path) -> None:
        resolved = str(candidate.resolve())
        if candidate.is_dir() and resolved not in seen:
            seen.add(resolved)
            found.append(candidate.resolve())

    for mod_name in CUDA_PACKAGE_MODULES:
        try:
            spec = importlib.util.find_spec(mod_name)
        except (ImportError, ModuleNotFoundError, ValueError):
            spec = None
        if spec is None:
            continue
        if spec.submodule_search_locations:
            for loc in spec.submodule_search_locations:
                _add(Path(loc))
        elif spec.origin:
            _add(Path(spec.origin).parent)

    for entry in sys.path:
        if not entry:
            continue
        base = Path(entry)
        for rel in ("nvidia/cublas/lib", "nvidia/cudnn/lib"):
            _add(base / rel)

    return found


def ensure_cuda_library_path() -> list[Path]:
    """Prepend CUDA library directories to LD_LIBRARY_PATH and re-exec once if needed."""
    lib_dirs = collect_cuda_lib_dirs()
    if not lib_dirs:
        return []

    current_raw = os.environ.get("LD_LIBRARY_PATH", "")
    current_parts = [p for p in current_raw.split(os.pathsep) if p]
    current_resolved = {str(Path(p).resolve()) for p in current_parts if Path(p).exists()}
    missing = [str(d) for d in lib_dirs if str(d) not in current_resolved]

    if missing and os.environ.get(_REEXEC_ENV) != "1":
        updated = os.pathsep.join([*missing, *current_parts])
        os.environ["LD_LIBRARY_PATH"] = updated
        os.environ[_REEXEC_ENV] = "1"
        os.execv(sys.executable, [sys.executable, *sys.argv])

    return lib_dirs


def _resolve_device_and_compute(
    device_arg: str,
    compute_arg: str,
    batch_arg: int,
    ctranslate2_mod: object,
) -> tuple[str, str, int]:
    """Resolve effective device, compute type, and batch size."""
    if device_arg == "auto":
        cuda_count = ctranslate2_mod.get_cuda_device_count()  # type: ignore[attr-defined]
        device = "cuda" if cuda_count > 0 else "cpu"
    else:
        device = device_arg

    if compute_arg == "auto":
        compute_type = "int8_float16" if device == "cuda" else "int8"
    else:
        compute_type = compute_arg

    if batch_arg <= 0:
        batch_size = 8 if device == "cuda" else 1
    else:
        batch_size = batch_arg

    return device, compute_type, batch_size


def _run_dry_run(args: argparse.Namespace) -> int:
    """Print discovered videos, output paths, and CUDA lib discovery without loading models."""
    missing_targets = [target for target in args.targets if not target.exists()]
    if missing_targets:
        for missing in missing_targets:
            print(f"Target not found: {missing}", file=sys.stderr)
        return 1
    pairs = resolve_targets(args.targets, args.input_dir, args.output_dir, args.only)
    cuda_dirs = collect_cuda_lib_dirs()
    effective_prompt = resolve_prompt(args.prompt, args.preset)
    print(f"Targets         : {len(args.targets)} positional | input_dir={args.input_dir or DEFAULT_INPUT_DIR}")
    print(f"Language/Preset : language={args.language} | preset={args.preset} | prompt={'yes' if effective_prompt else 'no'}")
    print(f"CUDA lib dirs   : {', '.join(str(p) for p in cuda_dirs) or 'none found'}")
    print(f"Matched videos  : {len(pairs)}")

    if not pairs:
        return 1 if (args.only or args.targets) else 0

    for idx, (video, out_dir) in enumerate(pairs, start=1):
        stem = normalize_stem(video)
        srt_path = out_dir / f"{stem}.srt"
        md_path = out_dir / f"{stem}.md"
        if not args.force and is_already_transcribed(srt_path, md_path):
            status = "SKIP (exists)"
        else:
            status = "PENDING"
        print(f"  [{idx}/{len(pairs)}] {status:13s} | {video.name} -> {out_dir / md_path.name}")
    return 0


def _run_check_env(args: argparse.Namespace) -> int:
    """Verify faster-whisper, ctranslate2, av, and CUDA shared libraries."""
    cuda_dirs = ensure_cuda_library_path() if args.device != "cpu" else []
    import av  # type: ignore[import-not-found]
    import ctranslate2  # type: ignore[import-not-found]
    import faster_whisper  # type: ignore[import-not-found]
    from faster_whisper import BatchedInferencePipeline, WhisperModel  # type: ignore[import-not-found]

    cublas_hits = [str(d / "libcublas.so.12") for d in cuda_dirs if (d / "libcublas.so.12").exists()]
    cudnn_hits = [str(d / "libcudnn_ops.so.9") for d in cuda_dirs if (d / "libcudnn_ops.so.9").exists()]
    cuda_count = ctranslate2.get_cuda_device_count()

    print(f"Python          : {sys.version.split()[0]}")
    print(f"faster-whisper  : {getattr(faster_whisper, '__version__', 'installed')}")
    print(f"ctranslate2     : {getattr(ctranslate2, '__version__', 'installed')}")
    print(f"av              : {getattr(av, '__version__', 'installed')}")
    print(f"CUDA devices    : {cuda_count}")
    print(f"LD_LIBRARY_PATH : {os.environ.get('LD_LIBRARY_PATH', '<unset>')}")
    print(f"libcublas.so.12 : {cublas_hits or 'NOT FOUND'}")
    print(f"libcudnn_ops.so.9: {cudnn_hits or 'NOT FOUND'}")
    print(
        "WhisperModel.transcribe params: "
        f"{list(inspect.signature(WhisperModel.transcribe).parameters.keys())}"
    )
    print(
        "BatchedInferencePipeline.transcribe params: "
        f"{list(inspect.signature(BatchedInferencePipeline.transcribe).parameters.keys())}"
    )
    return 0


def _transcribe_single(
    video: Path,
    idx: int,
    total: int,
    transcriber: object,
    use_batched: bool,
    batch_size: int,
    args: argparse.Namespace,
) -> tuple[list[SegmentData], float, str]:
    """Run transcription for one media file and stream progress."""
    raw_kwargs: dict[str, object] = {
        "language": resolve_language(args.language),
        "vad_filter": True,
        "vad_parameters": {"min_silence_duration_ms": 500},
        "condition_on_previous_text": False,
        "batch_size": batch_size,
    }
    effective_prompt = resolve_prompt(args.prompt, args.preset)
    if effective_prompt:
        raw_kwargs["initial_prompt"] = effective_prompt

    supported = set(inspect.signature(transcriber.transcribe).parameters.keys())  # type: ignore[attr-defined]
    call_kwargs = {
        k: v
        for k, v in raw_kwargs.items()
        if k in supported and (use_batched or k != "batch_size")
    }

    t0 = time.monotonic()
    segments_iter, info = transcriber.transcribe(str(video), **call_kwargs)  # type: ignore[attr-defined]
    duration_sec = float(getattr(info, "duration", 0.0) or 0.0)
    detected_language = str(getattr(info, "language", None) or args.language)
    dur_label = format_md_timestamp(duration_sec) if duration_sec > 0 else "??:??:??"
    title = normalize_stem(video)

    collected: list[SegmentData] = []
    last_print = 0.0
    for seg in segments_iter:
        collected.append(SegmentData(float(seg.start), float(seg.end), str(seg.text)))
        now = time.monotonic()
        if now - last_print >= 1.5:
            elapsed = max(0.001, now - t0)
            pct = (seg.end / duration_sec * 100.0) if duration_sec > 0 else 0.0
            speed = seg.end / elapsed
            print(
                f"\r[{idx}/{total}] {title} | {pct:5.1f}% "
                f"({format_md_timestamp(seg.end)} / {dur_label}) | {speed:4.1f}x realtime",
                end="",
                flush=True,
            )
            last_print = now

    elapsed = max(0.001, time.monotonic() - t0)
    speed = (duration_sec / elapsed) if duration_sec > 0 else 0.0
    print(
        f"\r[{idx}/{total}] {title} | 100.0% ({dur_label} / {dur_label}) | "
        f"{speed:4.1f}x realtime ({elapsed:.1f}s)"
    )
    return collected, duration_sec, detected_language


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(
        description="Transcribe local video/audio files to timestamped .md and .srt files."
    )
    parser.add_argument(
        "targets",
        nargs="*",
        type=Path,
        help="Optional media file(s) or directory(ies). Defaults to --input-dir.",
    )
    parser.add_argument("--input-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "-l",
        "--language",
        default=DEFAULT_LANGUAGE,
        help="Spoken language code (e.g. tr, en) or 'auto' for auto-detection.",
    )
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    parser.add_argument(
        "--compute-type",
        choices=("auto", "int8_float16", "float16", "int8", "float32"),
        default="auto",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=0,
        help="Batch size (0 = auto: 8 on CUDA, 1 on CPU).",
    )
    parser.add_argument(
        "--preset",
        choices=("none", "aws"),
        default="none",
        help="Optional terminology prompt preset.",
    )
    parser.add_argument("--prompt", default=None, help="Custom Whisper initial prompt.")
    parser.add_argument("--only", default=None, help="Case-insensitive filename substring filter.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing transcripts.")
    parser.add_argument("--dry-run", action="store_true", help="List files and exit without running.")
    parser.add_argument("--check-env", action="store_true", help="Inspect CUDA/Whisper runtime and exit.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    if args.dry_run:
        return _run_dry_run(args)
    if args.check_env:
        return _run_check_env(args)

    missing_targets = [target for target in args.targets if not target.exists()]
    if missing_targets:
        for missing in missing_targets:
            print(f"Target not found: {missing}", file=sys.stderr)
        return 1

    pairs = resolve_targets(args.targets, args.input_dir, args.output_dir, args.only)
    if not pairs:
        print("No matching media files found.", file=sys.stderr)
        return 1

    pending: list[tuple[Path, Path, Path]] = []
    skipped_stems: list[str] = []
    for video, out_dir in pairs:
        stem = normalize_stem(video)
        srt_path = out_dir / f"{stem}.srt"
        md_path = out_dir / f"{stem}.md"
        if not args.force and is_already_transcribed(srt_path, md_path):
            skipped_stems.append(stem)
        else:
            pending.append((video, srt_path, md_path))

    if not pending:
        for stem in skipped_stems:
            print(f"[SKIP] {stem} (already transcribed)")
        print(f"All {len(skipped_stems)} video(s) already transcribed.")
        return 0

    if args.device != "cpu":
        ensure_cuda_library_path()

    for stem in skipped_stems:
        print(f"[SKIP] {stem} (already transcribed)")

    import ctranslate2  # type: ignore[import-not-found]
    from faster_whisper import BatchedInferencePipeline, WhisperModel  # type: ignore[import-not-found]

    device, compute_type, batch_size = _resolve_device_and_compute(
        args.device, args.compute_type, args.batch_size, ctranslate2
    )
    print(
        f"Loading model={args.model} device={device} compute_type={compute_type} "
        f"batch_size={batch_size} language={args.language} pending={len(pending)} skipped={len(skipped_stems)}"
    )

    try:
        model = WhisperModel(args.model, device=device, compute_type=compute_type)
        use_batched = batch_size > 1
        transcriber = BatchedInferencePipeline(model=model) if use_batched else model

        completed = 0
        total_start = time.monotonic()
        for idx, (video, srt_path, md_path) in enumerate(pending, start=1):
            segments, duration_sec, detected_language = _transcribe_single(
                video, idx, len(pending), transcriber, use_batched, batch_size, args
            )
            title = normalize_stem(video)
            source_nfc = unicodedata.normalize("NFC", video.name)
            srt_content = build_srt(segments)
            md_content = build_markdown(
                title=title,
                source_name=source_nfc,
                duration_sec=duration_sec,
                model_name=args.model,
                language=detected_language,
                segments=segments,
            )
            atomic_write_outputs(srt_path, md_path, srt_content, md_content)
            completed += 1

        total_elapsed = time.monotonic() - total_start
        print(
            f"Done: {completed} transcribed, {len(skipped_stems)} skipped in {total_elapsed:.1f}s"
        )
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted by user. Completed videos are saved; re-run to resume.", file=sys.stderr)
        return 130
    except RuntimeError as exc:
        msg = str(exc)
        if "out of memory" in msg.lower() or "cuda" in msg.lower():
            print(
                f"\nCUDA/runtime error: {msg}\n"
                "Retry with lower VRAM usage: --batch-size 4 --compute-type int8",
                file=sys.stderr,
            )
            return 2
        raise


if __name__ == "__main__":
    raise SystemExit(main())
