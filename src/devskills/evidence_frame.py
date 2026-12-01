"""`evidence frame`: draw the red frames of a step onto a screenshot a developer took (E2E-004).

A tester's screenshots are their evidence and are never framed, moved or renamed; this command is for
screenshots a developer (or the user working as one) took by hand.

The agent only decides where the frames go and what they say (a small targets JSON in image pixels); this
command does the drawing with the same highlight.js the live runs use, so a manual run costs no tokens on
image handling. The original image is kept in `<case>/raw/`; the framed copy gets the step name.

Targets: [{"kind": "area" | "title" | "value", "rect": [x, y, width, height], "label": "..."}]
- area + label: the caption saying what the step checks, in the language of whoever asked for the run.
- value + label: the numbered tag with the title and the expected value, e.g. "Tổng tiền (合計) = 3,300円".
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
from pathlib import Path
from typing import Any

from devskills.evidence import IMAGE_NAME_PATTERN, IMAGE_SUFFIXES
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

TARGET_KINDS = ("area", "title", "value")
RAW_DIR = "raw"
HIGHLIGHT_ASSET = Path("assets") / "highlight.js"


def find_highlight_script() -> Path:
    """highlight.js of the e2e-evidence skill, from a source checkout or from any installed skill's runtime."""
    here = Path(__file__).resolve()
    for parent in here.parents[:6]:
        for candidate in (parent / "skills" / "e2e-evidence" / HIGHLIGHT_ASSET,
                          parent / "e2e-evidence" / HIGHLIGHT_ASSET,
                          parent / HIGHLIGHT_ASSET):
            if candidate.is_file():
                return candidate
    raise UsageError("highlight.js of the e2e-evidence skill was not found; pass --highlight-js <path>")


def load_targets(path: Path, width: int, height: int) -> list[dict[str, Any]]:
    """Read and check the targets: known kind, a rectangle inside the image, an optional text label."""
    try:
        targets = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise UsageError(f"cannot read targets {path}: {error}") from error
    if not isinstance(targets, list) or not targets:
        raise UsageError("targets: a non-empty JSON list of {kind, rect: [x, y, width, height], label}")
    problems = []
    for index, target in enumerate(targets):
        if not isinstance(target, dict):
            problems.append(f"targets[{index}]: must be an object")
            continue
        if target.get("kind", "value") not in TARGET_KINDS:
            problems.append(f"targets[{index}].kind: one of {', '.join(TARGET_KINDS)}")
        rect = target.get("rect")
        if (not isinstance(rect, list) or len(rect) != 4 or not all(isinstance(value, (int, float)) for value in rect)
                or rect[2] <= 0 or rect[3] <= 0 or rect[0] < 0 or rect[1] < 0
                or rect[0] + rect[2] > width or rect[1] + rect[3] > height):
            problems.append(f"targets[{index}].rect: [x, y, width, height] inside the {width}x{height} image")
        if "label" in target and not isinstance(target["label"], str):
            problems.append(f"targets[{index}].label: text")
    if problems:
        raise UsageError("\n  ".join(["targets are not valid:"] + problems))
    return targets


def keep_original(image: Path) -> Path:
    """Move the image into its folder's raw/ (the report ignores sub folders); reuse a copy already there."""
    if image.parent.name == RAW_DIR:
        return image
    raw = image.parent / RAW_DIR / image.name
    raw.parent.mkdir(exist_ok=True)
    if raw.exists():
        image.unlink()
    else:
        shutil.move(str(image), raw)
    return raw


def draw_frames(source: Path, output: Path, targets: list[dict[str, Any]], highlight_js: Path,
                width: int, height: int) -> list[dict[str, Any]]:
    """Show the image 1:1 in a blank page, draw the frames with highlight.js, save the framed image."""
    from playwright.sync_api import sync_playwright

    mime = "image/png" if source.suffix.lower() == ".png" else "image/jpeg" if source.suffix.lower() in (
        ".jpg", ".jpeg") else "image/webp"
    data = base64.b64encode(source.read_bytes()).decode("ascii")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.set_content(f'<body style="margin:0"><img id="shot" src="data:{mime};base64,{data}"></body>')
            page.wait_for_function("document.getElementById('shot').complete")
            page.add_script_tag(path=str(highlight_js))
            drawn = page.evaluate("(targets) => window.e2eHighlight(targets, { scroll: false })", targets)
            page.locator("#shot").screenshot(path=str(output))
        finally:
            browser.close()
    return drawn


def image_size(path: Path) -> tuple[int, int]:
    """Width and height from the file header (PNG), or via Pillow for JPEG/WebP."""
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    try:
        from PIL import Image
    except ImportError as error:
        raise UsageError(f"{path.name}: only PNG is read without Pillow (pip install pillow)") from error
    with Image.open(path) as image:
        return image.width, image.height


def cmd_frame(args: argparse.Namespace) -> int:
    """Frame one given screenshot as the step image `--output`; the original goes to raw/."""
    repo_root = resolve_repo_root(getattr(args, "repo", None))
    image = Path(args.image).resolve()
    output = Path(args.output).resolve()
    if not image.is_file() or image.suffix.lower() not in IMAGE_SUFFIXES:
        raise UsageError(f"--image {image}: a PNG, JPEG or WebP file")
    if not IMAGE_NAME_PATTERN.match(output.name) or output.suffix.lower() != ".png":
        raise UsageError(f"--output {output.name}: name it by step, stepNN[a-z]_<what-is-shown>.png")
    width, height = image_size(image)
    targets = load_targets(Path(args.targets), width, height)
    highlight_js = Path(args.highlight_js) if args.highlight_js else find_highlight_script()
    findings = []
    if not any(target.get("kind") == "area" and target.get("label") for target in targets):
        findings.append(Finding("EVIDENCE-FRAME-NO-CAPTION", "low", f"{output.name}: no area caption; add an area "
                                "target with a label saying what the step checks, in the prompt's language",
                                path=output.name))
    source = keep_original(image)
    try:
        drawn = draw_frames(source, output, targets, highlight_js, width, height)
    except ImportError:
        result = CheckResult(check_id="evidence.frame", tool="devskills.evidence", execution_status=EXEC_TOOL_ERROR,
                             gate_result=GATE_BLOCKED, summary="Playwright for Python is not installed",
                             details={"original": str(source),
                                      "install": ["python3 -m pip install playwright",
                                                  "python3 -m playwright install chromium"]})
        return emit_result(args, repo_root, result, [f"frame: BLOCKED — Playwright for Python is missing; "
                                                     f"the original is kept at {source}, no framed image was made"])
    missing = [item for item in drawn if not item.get("found")]
    for item in missing:
        findings.append(Finding("EVIDENCE-FRAME-NOT-PLACED", "high",
                                f"targets[{item['index']}]: {item.get('reason', 'not placed')}", path=output.name))
    gate = GATE_BLOCKED if missing else GATE_WARN if findings else GATE_PASS
    lines = [f"framed: {output}", f"original: {source}"] + [
        f"  {item['index']}: {item.get('kind', '?'):6} {item.get('text') or ''}" for item in drawn] + format_findings(findings)
    result = CheckResult(check_id="evidence.frame", tool="devskills.evidence", execution_status=EXEC_COMPLETED,
                         gate_result=gate, summary=f"{len(drawn) - len(missing)}/{len(drawn)} frame(s) drawn",
                         findings=findings, details={"framed": str(output), "original": str(source), "drawn": drawn},
                         evidence_refs=[str(output)])
    return emit_result(args, repo_root, result, lines)
