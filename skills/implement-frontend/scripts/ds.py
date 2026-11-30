#!/usr/bin/env python3
"""Run the devskills runtime bundled with this skill: python3 scripts/ds.py <command> [options].

Canonical copy: tools/ds_shim.py. `python3 agent-skills.py sync` copies it into every
skills/*/scripts/ds.py; a test checks the copies stay identical. The syntax stays
compatible with old interpreters so it can print a clear message (or re-launch a
newer Python) instead of failing with a SyntaxError inside a project virtualenv.

Interpreter choice: DEVSKILLS_PYTHON, else the skills' own interpreter recorded at
install time (scripts/_runtime/PYTHON, usually ~/.devskills/venv), else the repo's
.venv for a source checkout, else the interpreter that started this script. The
skills therefore keep their optional packages (Playwright, Pillow, pypdf) even when
an agent runs them inside a project whose own virtualenv is active.
"""
import io
import os
import shutil
import subprocess
import sys

MIN_PYTHON = (3, 11)
HERE = os.path.dirname(os.path.realpath(__file__))


def find_runtime():
    """Vendored runtime (installed skill) or <repo>/src (source checkout / symlinked install)."""
    vendored = os.path.join(HERE, "_runtime")
    if os.path.isfile(os.path.join(vendored, "devskills", "__init__.py")):
        return vendored
    current = HERE
    for _ in range(6):
        current = os.path.dirname(current)
        candidate = os.path.join(current, "src")
        if os.path.isfile(os.path.join(candidate, "devskills", "__init__.py")):
            return candidate
    return None


def venv_python(venv_dir):
    for relative in (os.path.join("bin", "python"), os.path.join("Scripts", "python.exe")):
        candidate = os.path.join(venv_dir, relative)
        if os.path.isfile(candidate):
            return candidate
    return None


def preferred_python(runtime):
    """The interpreter the skills should use, or None to keep the current one."""
    configured = os.environ.get("DEVSKILLS_PYTHON")
    if configured:
        return configured
    recorded = os.path.join(HERE, "_runtime", "PYTHON")
    if os.path.isfile(recorded):
        with io.open(recorded, encoding="utf-8") as handle:
            candidate = handle.read().strip()
        # A path recorded on another machine (project install committed to git) is simply skipped.
        return candidate if candidate and os.path.isfile(candidate) else None
    if runtime and os.path.basename(runtime) == "src":
        return venv_python(os.path.join(os.path.dirname(runtime), ".venv"))
    return None


def relaunch(interpreter):
    os.environ["DEVSKILLS_RELAUNCHED"] = "1"  # never relaunch twice
    arguments = [interpreter, os.path.realpath(__file__)] + sys.argv[1:]
    if os.name == "nt":
        # Windows execv starts a new process and returns at once: the exit code is lost and
        # arguments with spaces are split. Wait for the child and pass its exit code on instead.
        sys.exit(subprocess.call(arguments))
    os.execv(interpreter, arguments)


def same_path(first, second):
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))


def newer_pythons():
    """Interpreters of a supported version: python3.1x names, or the `py -3.1x` launcher on Windows."""
    for minor in range(15, MIN_PYTHON[1] - 1, -1):
        found = shutil.which("python3.%d" % minor)
        if found:
            yield found
        elif os.name == "nt" and shutil.which("py"):
            try:
                output = subprocess.check_output(["py", "-3.%d" % minor, "-c", "import sys; print(sys.executable)"],
                                                 stderr=subprocess.DEVNULL, timeout=10)
            except (OSError, subprocess.SubprocessError):
                continue
            yield output.decode("utf-8", "replace").strip()


RUNTIME = find_runtime()
if not os.environ.get("DEVSKILLS_RELAUNCHED"):
    PREFERRED = preferred_python(RUNTIME)
    # Compare unresolved paths: a venv's python is a symlink to the base interpreter but a different environment.
    if PREFERRED and not same_path(PREFERRED, sys.executable):
        relaunch(PREFERRED)
    if sys.version_info[:2] < MIN_PYTHON:
        for candidate in newer_pythons():
            if candidate and os.path.realpath(candidate) != os.path.realpath(sys.executable):
                relaunch(candidate)

if sys.version_info[:2] < MIN_PYTHON:
    sys.stderr.write("devskills needs Python >= %d.%d (found %s at %s). Set DEVSKILLS_PYTHON to a newer python3.\n"
                     % (MIN_PYTHON[0], MIN_PYTHON[1], sys.version.split()[0], sys.executable))
    sys.exit(4)
if RUNTIME is None:
    sys.stderr.write("devskills runtime not found next to %s; reinstall the skills (python3 agent-skills.py install)\n" % HERE)
    sys.exit(4)
sys.path.insert(0, RUNTIME)

from devskills.cli import main  # noqa: E402  (import after sys.path setup)

sys.exit(main())
