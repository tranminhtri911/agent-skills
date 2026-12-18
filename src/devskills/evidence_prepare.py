"""`evidence prepare`: checks the framed step images in `<case>/output/` before the model judges them (E2E-018).

`<case>/output/<step name>` is the one framed image of a step, kept whole at its captured size (a 1440 px viewport at
device scale 2 is 2880 px wide): the report embeds it and the model opens it, never cropped or resized. Image
tokens follow the pixel count (about width × height / 750) after the model's own downscale to about 1.15
megapixels, so a 2880 × 1800 capture costs about 1,530 tokens.

The frames are the difference between the step image and its unframed original in `<case>/raw/`, so a step image
without frames is reported. The raw original is then stored as lossless WebP (about a third of the PNG, every
pixel kept).

`--case` also moves the step images of an older run from the case folder into output/ and removes the resized
copies the older layout kept in `<case>/ai/`. A tester's screenshots stay where they were given, unchanged: they are
judged as they are and have no frames or raw original to check.
"""

from __future__ import annotations

import argparse
import importlib.util
import math
import shutil
from pathlib import Path
from typing import Any

from devskills.evidence import IMAGE_NAME_PATTERN, IMAGE_SUFFIXES, OUTPUT_DIR, RAW_DIR, raw_original_path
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

LEGACY_REVIEW_DIR = "ai"  # <case>/ai/: resized copies of an older layout, replaced by output/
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


def is_step_image(image_path: Path) -> bool:
    """A step image the run framed (stepNN_/extra_ name), as opposed to a tester's screenshot kept as given."""
    return IMAGE_NAME_PATTERN.match(image_path.name) is not None


def images_in(folder: Path) -> list[Path]:
    """The image files directly in `folder` (none when it does not exist)."""
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES)


def move_into_output(image_path: Path) -> tuple[Path, list[Finding]]:
    """Move a step image of an older run from the case folder to `<case>/output/`; returns where it is now.

    An image already in output/ is used as it is. When output/ already holds the same name, output/ is kept and
    the older copy is reported, never deleted.
    """
    if image_path.parent.name == OUTPUT_DIR:
        return image_path, []
    target = image_path.parent / OUTPUT_DIR / image_path.name
    if target.exists():
        return target, [Finding("EVIDENCE-IMAGE-DUPLICATE", "low", f"{image_path.name}: also in {OUTPUT_DIR}/; the "
                                f"report uses {OUTPUT_DIR}/{image_path.name}, delete the older copy",
                                path=image_path.name)]
    target.parent.mkdir(exist_ok=True)
    shutil.move(str(image_path), target)
    return target, []


def remove_legacy_review_copies(case_dir: Path) -> list[Path]:
    """Delete the resized copies an older layout kept in `<case>/ai/`, then the folder once it is empty.

    Only images named like an image of the case (output/ or the case folder) are removed: they were made from it.
    Any other file keeps the folder.
    """
    review_dir = case_dir / LEGACY_REVIEW_DIR
    if not review_dir.is_dir():
        return []
    case_stems = {path.stem for path in images_in(case_dir) + images_in(case_dir / OUTPUT_DIR)}
    removed = [path for path in images_in(review_dir) if path.stem in case_stems]
    for path in removed:
        path.unlink()
    if not any(review_dir.iterdir()):
        review_dir.rmdir()
    return removed


def check_step_image(image_path: Path) -> tuple[dict[str, Any], list[Finding]]:
    """Check one framed step image in `<case>/output/` against its raw original; returns details and findings.

    The image itself is never changed: the report and the model use it as captured.
    """
    from PIL import Image

    case_dir = image_path.parent.parent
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
    details = {"image": str(image_path), "size": list(framed.size), "raw": str(stored_raw) if stored_raw else None,
               "tokens": estimated_tokens(*framed.size)}
    return details, findings


def step_images_to_check(args: argparse.Namespace) -> tuple[list[Path], list[Finding], list[Path]]:
    """(step images in output/, findings, removed ai/ copies) after moving older step images into output/.

    --case: every step image of the case. --image: that step image (in output/ or the case folder).
    """
    findings: list[Finding] = []
    if args.case:
        case_dir = Path(args.case).resolve()
        if not case_dir.is_dir() or case_dir.name in (OUTPUT_DIR, RAW_DIR, LEGACY_REVIEW_DIR):
            raise UsageError(f"--case {case_dir}: a case folder, <root>/<task>/<case-id>_<slug>")
        for image in images_in(case_dir):
            if is_step_image(image):
                findings += move_into_output(image)[1]
        removed = remove_legacy_review_copies(case_dir)
        return [image for image in images_in(case_dir / OUTPUT_DIR) if is_step_image(image)], findings, removed
    image = Path(args.image).resolve()
    if (not image.is_file() or image.suffix.lower() not in IMAGE_SUFFIXES
            or image.parent.name in (RAW_DIR, LEGACY_REVIEW_DIR) or not is_step_image(image)):
        raise UsageError(f"--image {image}: a step image in <case>/{OUTPUT_DIR}/ (stepNN_ or extra_ name), not one in "
                         f"{RAW_DIR}/ or {LEGACY_REVIEW_DIR}/; a tester's screenshot is judged as given")
    image, findings = move_into_output(image)
    return [image], findings, []


def cmd_prepare(args: argparse.Namespace) -> int:
    """Check the framed step images in <case>/output/ the model and the report use (E2E-005, E2E-018)."""
    repo_root = resolve_repo_root(getattr(args, "repo", None))
    images, findings, removed = step_images_to_check(args)
    moved_lines = [f"removed {len(removed)} older resized copies in {LEGACY_REVIEW_DIR}/"] if removed else []
    if importlib.util.find_spec("PIL") is None:
        result = CheckResult(check_id="evidence.prepare", tool="devskills.evidence", execution_status=EXEC_TOOL_ERROR,
                             gate_result=GATE_BLOCKED, summary="Pillow is not installed",
                             details={"install": ["python3 -m pip install pillow"],
                                      "images": [{"image": str(image)} for image in images]})
        return emit_result(args, repo_root, result, moved_lines + [
            f"prepare: BLOCKED — Pillow is missing; frames not checked, open {OUTPUT_DIR}/<name> as it is"])
    checked: list[dict[str, Any]] = []
    lines = list(moved_lines)
    for image in images:
        image_details, image_findings = check_step_image(image)
        checked.append(image_details)
        findings += image_findings
        lines.append(f"open: {image}  (about {image_details['tokens']} tokens)")
    lines += format_findings(findings)
    # One image keeps its details at the top level for its callers.
    details: dict[str, Any] = dict(checked[0]) if len(checked) == 1 else {}
    details["images"] = checked
    details["removed_review_copies"] = [str(path) for path in removed]
    summary = (f"{len(checked)} step image(s) in {OUTPUT_DIR}/, about "
               f"{sum(item['tokens'] for item in checked)} tokens in all" if checked else f"no step image in {OUTPUT_DIR}/")
    result = CheckResult(check_id="evidence.prepare", tool="devskills.evidence", execution_status=EXEC_COMPLETED,
                         gate_result=GATE_WARN if findings else GATE_PASS, summary=summary, findings=findings,
                         details=details, evidence_refs=[item["image"] for item in checked])
    return emit_result(args, repo_root, result, lines)
