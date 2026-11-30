"""Console output: devskills prints Vietnamese/Japanese text and symbols on any console code page."""

import io
import unittest

from tests._support import SRC_DIR  # noqa: F401  (puts src/ on sys.path)

from devskills import cli


class ConsoleOutputTest(unittest.TestCase):
    def test_non_ascii_output_survives_a_windows_code_page(self):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict", newline="\n")
        cli.use_utf8_output(stream)
        stream.write("Xóa dữ liệu → 合計 ⛔\n")
        stream.flush()
        self.assertEqual(raw.getvalue().decode("utf-8"), "Xóa dữ liệu → 合計 ⛔\n")

    def test_streams_without_reconfigure_are_left_alone(self):
        cli.use_utf8_output(io.StringIO())


if __name__ == "__main__":
    unittest.main()
