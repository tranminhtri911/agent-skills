"""`evidence prepare`: the image the model opens to judge a step (E2E-005), made locally in `<case>/ai/`.

Image tokens follow the pixel count (about width × height / 750), not the file size, and the model scales any
image above about 1.15 megapixels down by itself. A 2880 px step image (1440 px viewport at device scale 2) is
therefore scaled by the model in a way nobody controls, at about 1,530 tokens. This command makes the balance
explicit: the whole framed screen, never cut, scaled from the 2x capture to 1280 px wide (about 1,370 tokens,
13 px text stays about 12 px and readable). Below the model's own limit, the model sees exactly this image.

It also checks the step: the frames are the difference between the step image and its unframed original in
`raw/`, so a step image without frames is reported. The raw original is then stored as lossless WebP (about a
third of the PNG, every pixel kept). The report ignores sub folders; the full step image stays for the report.

`--case` makes the review image of every image in a case folder whose `ai/` copy is missing or older (E2E-018), a
tester's screenshots included: they keep their own names and have no frames or raw original to check.
"""

from __future__ import annotations

import argparse
import importlib.util
import math
from pathlib import Path
from typing import Any

from devskills.evidence import IMAGE_NAME_PATTERN, IMAGE_SUFFIXES, RAW_DIR, raw_original_path
from devskills.fsutil import resolve_repo_root
from devskills.models import (
    EXEC_COMPLETED,
    EXEC_TOOL_ERROR,
    GATE_BLOCKED,
    GATE_PASS,
    GATE_WARN,
    CheckResult,
    Finding,
    UsageError,
)
from devskills.output import emit_result, format_findings

AI_DIR = "ai"  # <case>/ai/: the image the model opens; never shown in the report
REVIEW_WIDTH = 1280  # px: the whole screen, text readable, under the model's own downscale (1280 × 800 ≈ 1.02 MP)
MODEL_MAX_PIXELS = 1_150_000  # the model scales larger images down to about this many pixels
MODEL_MAX_SIDE = 1568  # ... and to at most this long side
DIFFERENCE_THRESHOLD = 24  # per channel: ignores encoder noise, catches the red frames and their tags
LOSSY_REVIEW_QUALITY = 95  # JPEG / WebP review images: looks like the original; Pillow's default 75-80 blurs text
LOSSY_SUFFIXES = (".jpg", ".jpeg", ".webp")


def estimated_tokens(width: int, height: int) -> int:
    """About what the model charges for an image of this size, after its own downscale."""
    scale = min(1.0, MODEL_MAX_SIDE / max(width, height), math.sqrt(MODEL_MAX_PIXELS / (width * height)))
    return round(width * scale * height * scale / 750)


def has_frames(framed: Any, raw: Any) -> bool:
    """True when the step image differs from its raw original: the red frames were drawn."""
    from PIL import ImageChops

    difference = ImageChops.difference(framed, raw).convert("L")
    return difference.point(lambda value: 255 if value > DIFFERENCE_THRESHOLD else 0).getbbox() is not None


def compact_raw(raw_path: Path, pixels: Any) -> Path:
    """Store the raw original as lossless WebP (about a third of the PNG) once its pixels are proven identical.

    Lossless, never resized: a smaller copy would lose detail and, with its in-between colours, even weigh more.
    The PNG is removed only after the WebP decodes to exactly the same pixels; without WebP support it stays.
    """
    from PIL import Image, features

    if raw_path.suffix.lower() == ".webp" or not features.check("webp"):
        return raw_path
    webp_path = raw_path.with_suffix(".webp")
    pixels.save(webp_path, format="WEBP", lossless=True, method=6)
    with Image.open(webp_path) as stored:
        identical = stored.convert("RGB").tobytes() == pixels.tobytes()
    if not identical:
        webp_path.unlink()
        return raw_path
    raw_path.unlink()
    return webp_path


def review_image(framed: Any) -> Any:
    """The whole framed screen at REVIEW_WIDTH (a narrower capture keeps its size)."""
    from PIL import Image

    if framed.width <= REVIEW_WIDTH:
        return framed
    height = round(framed.height * REVIEW_WIDTH / framed.width)
    return framed.resize((REVIEW_WIDTH, height), Image.Resampling.LANCZOS)


def is_step_image(image_path: Path) -> bool:
    """A step image the run framed (stepNN_/extra_ name), as opposed to a tester's screenshot kept as given."""
    return IMAGE_NAME_PATTERN.match(image_path.name) is not None


def review_is_current(image_path: Path) -> bool:
    """True when <case>/ai/ already holds this image's review copy, written after the image last changed."""
    review_path = image_path.parent / AI_DIR / image_path.name
    return review_path.is_file() and review_path.stat().st_mtime_ns >= image_path.stat().st_mtime_ns


def case_images(case_dir: Path) -> list[Path]:
    """The images directly in a case folder: step images and a tester's screenshots, never raw/ or ai/."""
    return sorted(path for path in case_dir.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)


def prepare(image_path: Path) -> tuple[Path, dict[str, Any], list[Finding]]:
    """Write the review image of one image in a case folder; returns it, details for the result and findings.

    Step images are checked against their raw original (frames drawn, same size); a tester's screenshot is only
    resized, since it has neither.
    """
    from PIL import Image

    case_dir = image_path.parent
    findings: list[Finding] = []
    with Image.open(image_path) as source:
        framed = source.convert("RGB")
    step_image = is_step_image(image_path)  # a tester's screenshot has no frames and no raw original (E2E-004)
    raw_path = raw_original_path(case_dir, image_path.name) if step_image else None
    stored_raw = None
    if step_image and raw_path is None:
        findings.append(Finding("EVIDENCE-RAW-MISSING", "low", f"{image_path.name}: no unframed original in raw/; "
                                "capture it before drawing the frames", path=image_path.name))
    elif raw_path is not None:
        with Image.open(raw_path) as raw_source:
            raw = raw_source.convert("RGB")
        stored_raw = compact_raw(raw_path, raw)
        if raw.size != framed.size:
            findings.append(Finding("EVIDENCE-PREPARE-SIZE", "medium", f"{image_path.name}: {raw.size} in raw/ vs "
                                    f"{framed.size}; retake both images of the step", path=image_path.name))
        elif not has_frames(framed, raw):
            findings.append(Finding("EVIDENCE-PREPARE-NO-FRAMES", "medium", f"{image_path.name}: no red frame differs "
                                    "from the raw original; draw the frames, then capture again", path=image_path.name))
    ai_dir = case_dir / AI_DIR
    ai_dir.mkdir(exist_ok=True)
    review = review_image(framed)
    review_path = ai_dir / image_path.name
    save_options: dict[str, Any] = {"optimize": True}
    if review_path.suffix.lower() in LOSSY_SUFFIXES:
        save_options["quality"] = LOSSY_REVIEW_QUALITY
    review.save(review_path, **save_options)
    details = {"review": str(review_path), "size": list(review.size), "raw": str(stored_raw) if stored_raw else None,
               "tokens": estimated_tokens(*review.size), "full_image_tokens": estimated_tokens(*framed.size)}
    return review_path, details, findings


def images_to_prepare(args: argparse.Namespace) -> list[Path]:
    """--image: that one image. --case: every image of the folder whose ai/ copy is missing or older."""
    if args.case:
        case_dir = Path(args.case).resolve()
        if not case_dir.is_dir() or case_dir.name in (AI_DIR, RAW_DIR):
            raise UsageError(f"--case {case_dir}: a case folder, <root>/<task>/<case-id>_<slug>")
        return [image for image in case_images(case_dir) if not review_is_current(image)]
    image = Path(args.image).resolve()
    if not image.is_file() or image.suffix.lower() not in IMAGE_SUFFIXES or image.parent.name in (AI_DIR, RAW_DIR):
        raise UsageError(f"--image {image}: an image directly in a case folder (a step image or a tester's "
                         "screenshot), not one in raw/ or ai/")
    return [image]


def cmd_prepare(args: argparse.Namespace) -> int:
    """Make the <case>/ai/ review images; the agent opens them instead of the full-size images (E2E-005, E2E-018)."""
    repo_root = resolve_repo_root(getattr(args, "repo", None))
    images = images_to_prepare(args)
    if importlib.util.find_spec("PIL") is None:
        result = CheckResult(check_id="evidence.prepare", tool="devskills.evidence", execution_status=EXEC_TOOL_ERROR,
                             gate_result=GATE_BLOCKED, summary="Pillow is not installed",
                             details={"install": ["python3 -m pip install pillow"]})
        return emit_result(args, repo_root, result, ["prepare: BLOCKED — Pillow is missing; open the step image itself"])
    if args.case and not images:
        result = CheckResult(check_id="evidence.prepare", tool="devskills.evidence", execution_status=EXEC_COMPLETED,
                             gate_result=GATE_PASS, summary="every review image in ai/ is current",
                             details={"reviews": []})
        return emit_result(args, repo_root, result, [f"ai/ is current: open {Path(args.case).resolve() / AI_DIR}/<name>"])
    reviews: list[dict[str, Any]] = []
    findings: list[Finding] = []
    lines: list[str] = []
    for image in images:
        review_path, image_details, image_findings = prepare(image)
        reviews.append(image_details)
        findings += image_findings
        lines += [f"open: {review_path}",
                  f"tokens: about {image_details['tokens']} (the image itself: about {image_details['full_image_tokens']})"]
    lines += format_findings(findings)
    # One image keeps the details of earlier versions (review, size, tokens) at the top level for its callers.
    details: dict[str, Any] = dict(reviews[0]) if len(reviews) == 1 else {}
    details["reviews"] = reviews
    first = reviews[0]
    summary = (f"review image {first['size'][0]}x{first['size'][1]}, about {first['tokens']} tokens" if len(reviews) == 1
               else f"{len(reviews)} review images, about {sum(review['tokens'] for review in reviews)} tokens in all")
    result = CheckResult(check_id="evidence.prepare", tool="devskills.evidence", execution_status=EXEC_COMPLETED,
                         gate_result=GATE_WARN if findings else GATE_PASS, summary=summary, findings=findings,
                         details=details, evidence_refs=[review["review"] for review in reviews])
    return emit_result(args, repo_root, result, lines)
