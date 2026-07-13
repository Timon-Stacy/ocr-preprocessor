from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from ocr_preprocessor.core import extract_image_text


class ImageTextTests(unittest.TestCase):
    @patch("ocr_preprocessor.core.subprocess.run")
    def test_extract_image_text_invokes_tesseract(self, run) -> None:
        run.return_value = subprocess.CompletedProcess([], 0, stdout="  recovered text  ", stderr="")

        result = extract_image_text("page.png", language="eng", timeout_seconds=45)

        self.assertEqual(result, "recovered text")
        run.assert_called_once_with(
            ["tesseract", "page.png", "stdout", "-l", "eng"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=45,
        )


if __name__ == "__main__":
    unittest.main()
