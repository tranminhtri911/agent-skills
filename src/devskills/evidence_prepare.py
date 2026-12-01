"""`evidence prepare`: the image the model opens to judge a step (E2E-005), made locally in `<case>/ai/`.

Image tokens follow the pixel count (about width × height / 750), not the file size, and the model scales any
image above about 1.15 megapixels down by itself. A 2880 px step image (1440 px viewport at device scale 2) is
therefore scaled by the model in a way nobody controls, at about 1,530 tokens. This command makes the balance
explicit: the whole framed screen, never cut, scaled from the 2x capture to 1280 px wide (about 1,370 tokens,
13 px text stays about 12 px and readable). Below the model's own limit, the model sees exactly this image.

It also checks the step: the frames are the difference between the step image and its unframed original in
`raw/`, so a step image without frames is reported. The raw original is then stored as lossless WebP (about a
third of the PNG, every pixel kept). The report ignores sub folders; the full step image stays for the report.
"""

from __future__ import annotations

import argparse
import importlib.util
import math
from pathlib import Path
from typing import Any

from devskills.evidence import IMAGE_NAME_PATTERN, raw_original_path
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


def prepare(image_path: Path) -> tuple[Path, dict[str, Any], list[Finding]]:
    """Write the review image of one step image; returns it, details for the result and findings."""
    from PIL import Image

    case_dir = image_path.parent
    findings: list[Finding] = []
    with Image.open(image_path) as source:
        framed = source.convert("RGB")
    raw_path = raw_original_path(case_dir, image_path.name)
    stored_raw = None
    if raw_path is None:
        findings.append(Finding("EVIDENCE-RAW-MISSING", "low", f"{image_path.name}: no unframed original in raw/; "
                                "capture it before drawing the frames", path=image_path.name))
    else:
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
    review.save(review_path, optimize=True)
    details = {"review": str(review_path), "size": list(review.size), "raw": str(stored_raw) if stored_raw else None,
               "tokens": estimated_tokens(*review.size), "full_image_tokens": estimated_tokens(*framed.size)}
    return review_path, details, findings


def cmd_prepare(args: argparse.Namespace) -> int:
    """Make the <case>/ai/ review image of one framed step image; the agent opens it instead of the step image."""
    repo_root = resolve_repo_root(getattr(args, "repo", None))
    image = Path(args.image).resolve()
    if not image.is_file() or not IMAGE_NAME_PATTERN.match(image.name):
        raise UsageError(f"--image {image}: a step image in a case folder, stepNN[a-z]_<what-is-shown>.png")
    if importlib.util.find_spec("PIL") is None:
        result = CheckResult(check_id="evidence.prepare", tool="devskills.evidence", execution_status=EXEC_TOOL_ERROR,
                             gate_result=GATE_BLOCKED, summary="Pillow is not installed",
                             details={"install": ["python3 -m pip install pillow"]})
        return emit_result(args, repo_root, result, ["prepare: BLOCKED — Pillow is missing; open the step image itself"])
    review_path, details, findings = prepare(image)
    lines = [f"open: {review_path}",
             f"tokens: about {details['tokens']} (the step image itself: about {details['full_image_tokens']})"]
    lines += format_findings(findings)
    result = CheckResult(check_id="evidence.prepare", tool="devskills.evidence", execution_status=EXEC_COMPLETED,
                         gate_result=GATE_WARN if findings else GATE_PASS,
                         summary=f"review image {details['size'][0]}x{details['size'][1]}, about {details['tokens']} tokens",
                         findings=findings, details=details, evidence_refs=[str(review_path)])
    return emit_result(args, repo_root, result, lines)
