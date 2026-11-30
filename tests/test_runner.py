"""run-tests end to end with real child processes: env allowlist, timeouts, network guard, reports."""

import ctypes
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from devskills import codegraph, native
from devskills import runner as runner_module
from devskills.junit import JUnitSummary, parse_junit_files
from devskills.models import UsageError
from devskills.runner import (
    BASE_ENV_ALLOWLIST,
    AttemptOutcome,
    build_environment,
    classify_attempt,
    cmd_shell_refusal,
    decide_outcome,
    execute_check,
    execute_once,
    tz_enforcement,
    validate_portable_check_id,
    windows_shim_for,
)
from tests._support import make_temp_dir, run_cli, write

PY = sys.executable


def junit_xml(passed=1, failed=0):
    cases = "".join(f'<testcase classname="t" name="ok{index}"/>' for index in range(passed))
    cases += "".join(f'<testcase classname="t" name="bad{index}"><failure message="boom"/></testcase>' for index in range(failed))
    return f'<?xml version="1.0"?><testsuite tests="{passed + failed}">{cases}</testsuite>'


def run_tests(repo, *args, env=None):
    completed = run_cli("run-tests", "--repo", str(repo), "--json", *args, env=env)
    try:
        return completed.returncode, json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise AssertionError(f"exit {completed.returncode}\n{completed.stdout}\n{completed.stderr}") from error


SLEEPER_ARGV = "[sys.executable, '-c', 'import time; time.sleep(60)']"
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259
ERROR_ACCESS_DENIED = 5


def pid_alive(pid):
    """Portable liveness probe: on Windows os.kill(pid, 0) would terminate the process."""
    if os.name == "nt":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ctypes.get_last_error() == ERROR_ACCESS_DENIED
        try:
            exit_code = ctypes.c_uint32()
            return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))) and exit_code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class ClassificationTest(unittest.TestCase):
    def attempt(self, exit_code=0, junit=None, timed_out=False):
        return AttemptOutcome(1, exit_code, timed_out, 0.1, "o", "e", 0, 0, False, False, True, junit)

    def test_mapping(self):
        self.assertEqual(classify_attempt(self.attempt(0), False, ["npm", "test"])[2], "warn")
        self.assertEqual(classify_attempt(self.attempt(1), False, ["npm", "test"])[2], "fail")
        self.assertEqual(classify_attempt(self.attempt(5), False, ["python", "-m", "pytest"])[1], "no_tests")
        self.assertEqual(classify_attempt(self.attempt(0, JUnitSummary(files=["r.xml"])), True, ["x"])[1], "no_tests")
        self.assertEqual(classify_attempt(self.attempt(0, JUnitSummary()), True, ["x"])[1], "no_report")
        self.assertEqual(classify_attempt(self.attempt(0, JUnitSummary(tests=2, skipped=2, files=["r"])), True, ["x"])[1], "all_skipped")
        self.assertEqual(classify_attempt(self.attempt(1, JUnitSummary(tests=2, files=["r"])), True, ["x"])[1], "nonzero_exit")
        self.assertEqual(classify_attempt(self.attempt(0, JUnitSummary(tests=2, files=["r"])), True, ["x"])[2], "pass")
        self.assertEqual(classify_attempt(self.attempt(None, timed_out=True), True, ["x"])[2], "blocked")

    def test_pass_after_retry_is_flaky(self):
        attempts = [self.attempt(1), self.attempt(0, JUnitSummary(tests=1, files=["r"]))]
        self.assertEqual(decide_outcome(attempts, True, ["x"])[1:3], ("flaky", "blocked"))

    def test_partially_unparseable_reports_never_pass(self):
        report = JUnitSummary(tests=1, files=["ok.xml", "broken.xml"], parse_errors=["broken XML"])
        self.assertEqual(classify_attempt(self.attempt(0, report), True, ["x"])[2], "blocked")


class JUnitEvidenceTest(unittest.TestCase):
    def test_records_every_case_with_identity_and_outcome(self):
        root = make_temp_dir(self)
        report = write(root, "report.xml", '''<testsuite>
          <testcase file="tests/test_orders.py" classname="tests.test_orders.Orders" name="test_ok"/>
          <testcase classname="tests.test_orders.Orders" name="test_skip"><skipped/></testcase>
          <testcase classname="tests.test_orders.Orders" name="test_fail"><failure message="boom"/></testcase>
          <testcase classname="tests.test_orders.Orders" name="test_error"><error/></testcase>
        </testsuite>''')
        summary = parse_junit_files([report]).to_dict()
        self.assertEqual((summary["tests"], summary["passed"], summary["skipped"]), (4, 1, 1))
        self.assertEqual(summary["cases"][0], {"file": "tests/test_orders.py", "classname": "tests.test_orders.Orders",
                                               "name": "test_ok", "outcome": "passed"})
        self.assertEqual([case["outcome"] for case in summary["cases"]], ["passed", "skipped", "failure", "error"])

    def test_non_junit_xml_is_not_a_valid_report(self):
        root = make_temp_dir(self)
        report = write(root, "other.xml", '<document><testcase name="invented"/></document>')
        summary = parse_junit_files([report])
        self.assertEqual(summary.tests, 0)
        self.assertTrue(summary.parse_errors)


class RunTestsProcessTest(unittest.TestCase):
    def setUp(self):
        self.repo = make_temp_dir(self)

    def test_environment_allowlist_strips_secrets(self):
        write(self.repo, "probe.py", "import os\nprint('TOKEN=' + ('present' if 'MY_SECRET_TOKEN' in os.environ else 'absent'))\nprint('TZ=' + os.environ.get('TZ', ''))\n")
        code, record = run_tests(self.repo, "--", PY, "probe.py", env={"MY_SECRET_TOKEN": "s3cr3t"})
        self.assertEqual(code, 0)
        stdout = Path(record["details"]["attempts"][0]["stdout_log"]).read_text(encoding="utf-8")
        self.assertIn("TOKEN=absent", stdout)
        self.assertIn("TZ=UTC", stdout)
        self.assertEqual(record["gate_result"], "warn", "exit 0 without a report is unverified")
        code, record = run_tests(self.repo, "--env", "MY_SECRET_TOKEN", "--", PY, "probe.py", env={"MY_SECRET_TOKEN": "s3cr3t"})
        self.assertIn("TOKEN=present", Path(record["details"]["attempts"][0]["stdout_log"]).read_text(encoding="utf-8"))
        self.assertEqual(record["details"]["env_passed_explicitly"], ["MY_SECRET_TOKEN"])

    def test_timeout_kills_the_whole_process_tree(self):
        write(self.repo, "slow.py", (
            "import subprocess, sys, time\n"
            f"child = subprocess.Popen({SLEEPER_ARGV})\n"
            "open('grandchild.pid', 'w').write(str(child.pid))\n"
            "time.sleep(60)\n"))
        started = time.monotonic()
        code, record = run_tests(self.repo, "--timeout", "2", "--", PY, "slow.py")
        self.assertLess(time.monotonic() - started, 30)
        self.assertEqual(code, 4)
        self.assertEqual(record["execution_status"], "timed_out")
        grandchild = int((self.repo / "grandchild.pid").read_text(encoding="utf-8"))
        time.sleep(0.3)
        self.assertFalse(pid_alive(grandchild), "grandchild must be terminated with the group")

    def test_leftover_background_process_is_terminated(self):
        write(self.repo, "leak.py", (
            "import subprocess, sys\n"
            f"child = subprocess.Popen({SLEEPER_ARGV})\n"
            "open('leak.pid', 'w').write(str(child.pid))\n"))
        _code, record = run_tests(self.repo, "--", PY, "leak.py")
        self.assertTrue(record["details"]["attempts"][0]["leftover_processes_terminated"])
        time.sleep(0.3)
        self.assertFalse(pid_alive(int((self.repo / "leak.pid").read_text(encoding="utf-8"))))

    def test_network_guard_blocks_outbound_but_allows_loopback(self):
        write(self.repo, "net.py", (
            "import socket, time\n"
            "server = socket.socket(); server.bind(('127.0.0.1', 0)); server.listen(1)\n"
            "client = socket.create_connection(server.getsockname(), timeout=2); print('LOOPBACK_OK')\n"
            "started = time.monotonic()\n"
            "try:\n"
            "    socket.create_connection(('203.0.113.1', 9), timeout=3)\n"
            "    print('NOT_BLOCKED')\n"
            "except OSError as error:\n"
            "    print('BLOCKED', type(error).__name__, round(time.monotonic() - started, 2))\n"))
        _code, record = run_tests(self.repo, "--", PY, "net.py")
        output = Path(record["details"]["attempts"][0]["stdout_log"]).read_text(encoding="utf-8")
        self.assertIn("LOOPBACK_OK", output)
        self.assertIn("BLOCKED", output)
        self.assertNotIn("NOT_BLOCKED", output)

    @unittest.skipUnless(sys.platform == "darwin", "macOS sandbox-exec enforcement")
    def test_os_sandbox_blocks_even_without_python_guard(self):
        write(self.repo, "raw.py", (
            "import socket\n"
            "try:\n"
            "    socket.create_connection(('203.0.113.1', 9), timeout=3); print('NOT_BLOCKED')\n"
            "except OSError as error:\n"
            "    print('BLOCKED', type(error).__name__)\n"))
        # -I ignores PYTHONPATH, so the sitecustomize guard is not loaded: only the OS sandbox can block.
        _code, record = run_tests(self.repo, "--", PY, "-I", "raw.py")
        output = Path(record["details"]["attempts"][0]["stdout_log"]).read_text(encoding="utf-8")
        self.assertIn("BLOCKED PermissionError", output)
        self.assertTrue(record["details"]["network_enforcement"].startswith("os_sandbox"))

    def test_junit_results_map_to_gates(self):
        write(self.repo, "report.py", "import sys\nopen('junit.xml', 'w').write(sys.argv[1])\nsys.exit(int(sys.argv[2]))\n")
        code, record = run_tests(self.repo, "--junit", "junit.xml", "--", PY, "report.py", junit_xml(2, 1), "1")
        self.assertEqual((code, record["gate_result"], record["domain_result"]), (3, "fail", "failed"))
        self.assertEqual(record["details"]["attempts"][0]["junit"]["failed_cases"][0]["message"], "boom")
        code, record = run_tests(self.repo, "--junit", "junit.xml", "--", PY, "report.py", junit_xml(3, 0), "0")
        self.assertEqual((code, record["gate_result"]), (0, "pass"))
        code, record = run_tests(self.repo, "--junit", "junit.xml", "--", PY, "report.py", junit_xml(0, 0), "0")
        self.assertEqual(record["domain_result"], "no_tests")

    def test_good_and_broken_reports_block_the_run(self):
        write(self.repo, "report.py", "from pathlib import Path\n"
              "Path('good.xml').write_text('<testsuite><testcase name=\"ok\"/></testsuite>')\n"
              "Path('broken.xml').write_text('<testsuite><testcase')\n")
        code, record = run_tests(self.repo, "--junit", "*.xml", "--", PY, "report.py")
        self.assertEqual((code, record["gate_result"]), (4, "blocked"))
        self.assertTrue(record["details"]["attempts"][0]["junit"]["parse_errors"])

    def test_stale_report_from_earlier_run_is_ignored(self):
        report = write(self.repo, "old.xml", junit_xml(5, 0))
        old = time.time() - 3600
        os.utime(report, (old, old))
        write(self.repo, "noop.py", "print('did nothing')\n")
        code, record = run_tests(self.repo, "--junit", "old.xml", "--", PY, "noop.py")
        self.assertEqual((code, record["domain_result"]), (4, "no_report"))
        self.assertTrue(record["details"]["attempts"][0]["stale_reports_ignored"])

    def test_preflight_blocks_before_anything_runs(self):
        write(self.repo, ".env.test", "DATABASE_URL=postgres://u:p@orders.prod.example.com/app\n")  # devskills:allow-secret fake fixture credential for preflight tests
        write(self.repo, "touch.py", "open('ran.marker', 'w').write('x')\n")
        code, record = run_tests(self.repo, "--", PY, "touch.py")
        self.assertEqual((code, record["execution_status"]), (4, "not_run"))
        self.assertFalse((self.repo / "ran.marker").exists())

    def test_output_is_capped(self):
        write(self.repo, ".devskills.toml", "[testing]\nmax_output_bytes = 10000\n")
        write(self.repo, "loud.py", "for index in range(20000):\n    print('line', index, 'x' * 20)\n")
        _code, record = run_tests(self.repo, "--", PY, "loud.py")
        attempt = record["details"]["attempts"][0]
        self.assertTrue(attempt["truncated"])
        self.assertGreater(attempt["stdout_bytes"], 100000)
        self.assertLess(Path(attempt["stdout_log"]).stat().st_size, 12000)

    def test_retry_that_passes_is_reported_flaky(self):
        write(self.repo, "flaky.py", (
            "import os, sys\n"
            "first = not os.path.exists('attempted')\n"
            "open('attempted', 'w').write('1')\n"
            "sys.exit(1 if first else 0)\n"))
        code, record = run_tests(self.repo, "--retries", "1", "--", PY, "flaky.py")
        self.assertEqual((code, record["domain_result"]), (4, "flaky"))
        self.assertEqual(len(record["details"]["attempts"]), 2)

    def test_missing_executable_is_blocked(self):
        code, record = run_tests(self.repo, "--", "definitely-not-a-real-tool-xyz")
        self.assertEqual((code, record["domain_result"]), (4, "executable_not_found"))

    def test_command_is_required(self):
        completed = run_cli("run-tests", "--repo", str(self.repo))
        self.assertEqual(completed.returncode, 2)


class PortableCheckIdTest(unittest.TestCase):
    def test_windows_device_names_are_rejected_on_every_os(self):
        for name in ("con", "NUL", "aux", "prn", "com1", "COM9", "lpt1", "lpt9", "con.txt", "nul.log.old"):
            with self.subTest(name=name), self.assertRaises(UsageError):
                validate_portable_check_id(name)

    def test_names_that_only_contain_a_device_name_are_fine(self):
        for name in ("tests.unit", "native.lint.con", "console", "com10", "auxiliary", "tests.nul"):
            with self.subTest(name=name):
                validate_portable_check_id(name)

    def test_trailing_dot_is_rejected_because_windows_strips_it(self):
        with self.assertRaises(UsageError):
            validate_portable_check_id("tests.")

    def test_execute_check_refuses_a_reserved_id_before_creating_anything(self):
        repo = make_temp_dir(self)
        with self.assertRaises(UsageError):
            execute_check(repo, [PY, "-c", "pass"], check_id="nul")
        self.assertFalse((repo / ".devskills").exists())


class WindowsEnvironmentTest(unittest.TestCase):
    def build(self, windows, extra_env=(), environ=None):
        repo = make_temp_dir(self)
        with patch.dict(os.environ, environ or {}, clear=False):
            for name in ("PYTHONUTF8", "PYTHONIOENCODING"):
                if not environ or name not in environ:
                    os.environ.pop(name, None)
            return build_environment(list(extra_env), [], repo, False, windows=windows)

    def test_allowlist_has_windows_essentials(self):
        for name in ("USERNAME", "SYSTEMDRIVE", "PROGRAMW6432", "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)",
                     "COMPUTERNAME", "USERDOMAIN", "ALLUSERSPROFILE", "OS", "PATHEXT"):
            self.assertIn(name, BASE_ENV_ALLOWLIST)

    def test_windows_child_writes_utf8(self):
        environment, added = self.build(windows=True)
        self.assertEqual(environment["PYTHONUTF8"], "1")
        self.assertEqual(environment["PYTHONIOENCODING"], "utf-8")
        self.assertEqual(added, {}, "defaults are not reported as variables the user passed")

    def test_explicit_encoding_choice_wins(self):
        environment, _added = self.build(windows=True, extra_env=["PYTHONIOENCODING=cp1252"])
        self.assertEqual(environment["PYTHONIOENCODING"], "cp1252")

    def test_posix_environment_is_unchanged(self):
        environment, _added = self.build(windows=False)
        self.assertNotIn("PYTHONUTF8", environment)
        self.assertNotIn("PYTHONIOENCODING", environment)

    def test_time_zone_enforcement_is_reported_honestly(self):
        self.assertEqual(tz_enforcement(keep_tz=False, added={}, windows=False), {"tz_enforced": True})
        windows = tz_enforcement(keep_tz=False, added={}, windows=True)
        self.assertFalse(windows["tz_enforced"])
        self.assertIn("Windows", windows["tz_note"])
        self.assertFalse(tz_enforcement(keep_tz=True, added={}, windows=False)["tz_enforced"])
        self.assertFalse(tz_enforcement(keep_tz=False, added={"TZ": "Asia/Tokyo"}, windows=False)["tz_enforced"])

    def test_execute_check_records_tz_enforcement(self):
        repo = make_temp_dir(self)
        write(repo, "noop.py", "print('x')\n")
        result, _lines = execute_check(repo, [PY, "noop.py"], check_id="tests.tz")
        self.assertEqual(result.details["tz_enforced"], os.name != "nt")


class WindowsShimTest(unittest.TestCase):
    def setUp(self):
        self.bin_dir = make_temp_dir(self) / "node_modules" / ".bin"
        self.bin_dir.mkdir(parents=True)

    def touch(self, *names):
        for name in names:
            (self.bin_dir / name).write_text("x", encoding="utf-8")

    def test_prefers_a_runnable_sibling_over_the_extensionless_shell_script(self):
        self.touch("tsc", "tsc.cmd", "tsc.ps1")
        self.assertEqual(windows_shim_for(self.bin_dir / "tsc", windows=True), self.bin_dir / "tsc.cmd")

    def test_exe_beats_cmd_beats_bat(self):
        self.touch("phpunit", "phpunit.bat", "phpunit.cmd")
        self.assertEqual(windows_shim_for(self.bin_dir / "phpunit", windows=True), self.bin_dir / "phpunit.cmd")
        self.touch("phpunit.exe")
        self.assertEqual(windows_shim_for(self.bin_dir / "phpunit", windows=True), self.bin_dir / "phpunit.exe")

    def test_bat_only_shim_is_found(self):
        self.touch("phpunit", "phpunit.bat")
        self.assertEqual(windows_shim_for(self.bin_dir / "phpunit", windows=True), self.bin_dir / "phpunit.bat")

    def test_unchanged_when_no_sibling_or_already_has_a_suffix(self):
        self.touch("eslint", "eslint.cmd")
        self.assertEqual(windows_shim_for(self.bin_dir / "eslint.cmd", windows=True), self.bin_dir / "eslint.cmd")
        self.touch("lonely")
        self.assertEqual(windows_shim_for(self.bin_dir / "lonely", windows=True), self.bin_dir / "lonely")

    def test_posix_never_rewrites_the_path(self):
        self.touch("tsc", "tsc.cmd")
        self.assertEqual(windows_shim_for(self.bin_dir / "tsc", windows=False), self.bin_dir / "tsc")

    def test_runner_resolves_relative_program_to_the_shim(self):
        self.touch("tsc", "tsc.cmd")
        with patch.object(runner_module, "_is_windows", return_value=True):
            found = runner_module._resolve_executable([str(self.bin_dir / "tsc")], {"PATH": ""}, self.bin_dir)
        self.assertEqual(found, str(self.bin_dir / "tsc.cmd"))

    def test_node_plan_uses_the_cmd_shim_on_windows(self):
        repo = make_temp_dir(self)
        write(repo, "package.json", '{"name": "app"}')
        write(repo, "tsconfig.json", "{}")
        write(repo, "node_modules/.bin/tsc", "#!/bin/sh\n")
        write(repo, "node_modules/.bin/tsc.cmd", "@echo off\n")
        with patch.object(runner_module, "_is_windows", return_value=True):
            checks = native.plan_checks(repo, {"typecheck"})
        self.assertEqual(len(checks), 1)
        self.assertTrue(checks[0].argv[0].endswith("tsc.cmd"), checks[0].argv)
        self.assertIsNone(checks[0].blocked_reason)

    def test_php_plan_uses_the_bat_shim_on_windows(self):
        repo = make_temp_dir(self)
        write(repo, "composer.json", "{}")
        write(repo, "phpunit.xml", "<phpunit/>")
        write(repo, "vendor/bin/phpunit", "#!/usr/bin/env php\n")
        write(repo, "vendor/bin/phpunit.bat", "@echo off\n")
        with patch.object(runner_module, "_is_windows", return_value=True):
            checks = native.plan_checks(repo, {"test"})
        self.assertTrue(any(check.argv and check.argv[0].endswith("phpunit.bat") for check in checks), checks)


class CmdShellRefusalTest(unittest.TestCase):
    def test_metacharacters_are_refused_for_cmd_and_bat_targets(self):
        for item in ("a&b", "a|b", "a<b", "a>b", "a^b", "%PATH%", 'say "hi"', "line\nbreak", "line\rbreak"):
            for program in ("C:/tools/npm.cmd", "build.BAT"):
                with self.subTest(item=item, program=program):
                    reason = cmd_shell_refusal(program, ["run", item], windows=True)
                    self.assertIn("cmd.exe", reason)

    def test_plain_arguments_and_real_executables_are_allowed(self):
        self.assertIsNone(cmd_shell_refusal("npm.cmd", ["run", "build", "--flag=value", "path/to file"], windows=True))
        self.assertIsNone(cmd_shell_refusal("node.exe", ["a&b", "%x%"], windows=True))

    def test_posix_runs_cmd_named_files_directly_so_nothing_is_refused(self):
        self.assertIsNone(cmd_shell_refusal("tool.cmd", ["a&b"], windows=False))

    def test_execute_check_blocks_before_launching(self):
        repo = make_temp_dir(self)
        write(repo, "tool.cmd", "@echo off\n")
        with patch.object(runner_module, "_is_windows", return_value=True), \
                patch.object(runner_module, "execute_once") as spawn:
            result, lines = execute_check(repo, [str(repo / "tool.cmd"), "a&calc"], check_id="tests.cmd")
        spawn.assert_not_called()
        self.assertEqual((result.execution_status, result.gate_result), ("not_run", "blocked"))
        self.assertEqual(result.domain_result, "unsafe_cmd_argument")
        self.assertIn("cmd.exe", result.summary)
        self.assertTrue(any("cmd.exe" in line for line in lines))

    def test_codegraph_refuses_without_spawning(self):
        with patch.object(runner_module, "_is_windows", return_value=True), \
                patch.object(codegraph.subprocess, "run") as spawn:
            self.assertIsNone(codegraph._run("codegraph.cmd", ["explore", "a&b"], Path(".")))
        spawn.assert_not_called()


class LaunchFailureTest(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "POSIX exec-permission failure")
    def test_unlaunchable_program_is_a_recorded_tool_error_not_a_crash(self):
        repo = make_temp_dir(self)
        write(repo, "tool", "#!/bin/sh\nexit 0\n")  # present but not executable
        with patch.object(runner_module, "plan_network_enforcement", return_value=([], "none")):
            result, lines = execute_check(repo, ["./tool"], check_id="tests.launch")
        self.assertEqual((result.execution_status, result.gate_result), ("tool_error", "blocked"))
        self.assertEqual(result.domain_result, "executable_launch_failed")
        self.assertIn("could not start", result.summary)
        self.assertTrue(lines)


class ProcessTreeCleanupTest(unittest.TestCase):
    def run_interrupted(self, script):
        """Run `script` under execute_once; Ctrl-C arrives once the child has written its pid."""
        repo = make_temp_dir(self)
        write(repo, "child.py", script)
        pid_file = repo / "child.pid"
        original_wait = subprocess.Popen.wait

        def interrupted_wait(process, timeout=None):
            if timeout is not None and not getattr(interrupted_wait, "fired", False):
                interrupted_wait.fired = True
                deadline = time.monotonic() + 15
                while not pid_file.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                time.sleep(0.2)
                raise KeyboardInterrupt
            return original_wait(process, timeout)

        log_directory = repo / "logs"
        log_directory.mkdir()
        with patch.object(subprocess.Popen, "wait", interrupted_wait), self.assertRaises(KeyboardInterrupt):
            execute_once(1, [PY, "child.py"], repo, dict(os.environ), 60, 100000, log_directory, [], [repo])
        return int(pid_file.read_text(encoding="utf-8"))

    def test_keyboard_interrupt_terminates_the_child(self):
        pid = self.run_interrupted("import os, time\nopen('child.pid', 'w').write(str(os.getpid()))\ntime.sleep(60)\n")
        time.sleep(0.3)
        self.assertFalse(pid_alive(pid), "an interrupted run must not leave its child running")

    def test_attempt_reports_how_the_tree_is_controlled(self):
        repo = make_temp_dir(self)
        write(repo, "noop.py", "print('x')\n")
        log_directory = repo / "logs"
        log_directory.mkdir()
        attempt = execute_once(1, [PY, "noop.py"], repo, dict(os.environ), 30, 100000, log_directory, [], [repo])
        self.assertEqual(attempt.to_dict()["process_tree_control"], "process_group" if os.name != "nt" else "job_object")
        self.assertTrue(attempt.streams_complete)


class JobObjectLayoutTest(unittest.TestCase):
    """The Win32 structs are plain ctypes, so their layout is checkable on any 64-bit host."""

    @unittest.skipUnless(ctypes.sizeof(ctypes.c_void_p) == 8, "x64 layout")
    def test_struct_sizes_match_the_win32_x64_definitions(self):
        self.assertEqual(ctypes.sizeof(runner_module._JobBasicLimitInformation), 64)
        self.assertEqual(ctypes.sizeof(runner_module._IoCounters), 48)
        self.assertEqual(ctypes.sizeof(runner_module._JobExtendedLimitInformation), 144)
        self.assertEqual(ctypes.sizeof(runner_module._JobBasicAccountingInformation), 48)

    def test_module_is_import_safe_and_job_attach_is_windows_only(self):
        if os.name != "nt":
            self.assertIsNone(runner_module._WindowsJob.attach(None))

    @unittest.skipUnless(os.name == "nt", "Windows Job Object")
    def test_job_object_reports_and_kills_the_tree(self):
        child = subprocess.Popen([PY, "-c", "import time; time.sleep(60)"])
        self.addCleanup(child.kill)
        job = runner_module._WindowsJob.attach(child)
        self.assertIsNotNone(job)
        self.assertEqual(job.active_processes(), 1)
        self.assertTrue(job.terminate())
        child.wait(timeout=10)
        job.close()


class NativePythonDiscoveryTest(unittest.TestCase):
    def test_windows_prefers_the_running_interpreter(self):
        found = native.system_python(windows=True, current=r"C:\Python312\python.exe",
                                     which=lambda name: r"C:\Users\a\AppData\Local\Microsoft\WindowsApps\python3.exe",
                                     launcher=lambda: None)
        self.assertEqual(found, r"C:\Python312\python.exe")

    def test_windows_skips_the_store_stub_then_uses_the_launcher(self):
        stub = r"C:\Users\a\AppData\Local\Microsoft\WindowsApps\python3.exe"
        found = native.system_python(windows=True, current=stub, which=lambda name: stub,
                                     launcher=lambda: r"C:\Python311\python.exe")
        self.assertEqual(found, r"C:\Python311\python.exe")
        self.assertIsNone(native.system_python(windows=True, current=stub, which=lambda name: stub, launcher=lambda: None))

    def test_posix_keeps_python3_then_python_from_path(self):
        found = native.system_python(windows=False, current="/venv/bin/python", launcher=lambda: "x",
                                     which=lambda name: {"python3": "/usr/bin/python3"}.get(name))
        self.assertEqual(found, "/usr/bin/python3")
        found = native.system_python(windows=False, current="/venv/bin/python", launcher=lambda: "x",
                                     which=lambda name: {"python": "/usr/bin/python"}.get(name))
        self.assertEqual(found, "/usr/bin/python")

    def test_global_install_layout_is_found_next_to_the_interpreter(self):
        root = make_temp_dir(self)
        (root / "Lib" / "site-packages" / "ruff").mkdir(parents=True)
        (root / "python.exe").write_text("", encoding="utf-8")
        self.assertTrue(native._python_has(str(root / "python.exe"), "ruff", probe=False))
        self.assertFalse(native._python_has(str(root / "python.exe"), "mypy", probe=False))

    def test_probe_finds_modules_the_file_layout_cannot_see(self):
        self.assertTrue(native._python_has(PY, "json", probe=True))
        self.assertFalse(native._python_has(PY, "no_such_module_xyz", probe=True))


if __name__ == "__main__":
    unittest.main()
