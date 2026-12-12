import io
import json
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "transcribe.py"


class WhisperTest(unittest.TestCase):
    def invoke(self, args, key="unused-test-key", status=200, ok=False):
        self.assertTrue(SCRIPT.is_file(), "Missing transcription CLI")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("http.client.HTTPSConnection") as constructor, patch.dict(
                "os.environ", {"GROQ_API_KEY": key}, clear=True), patch.object(
                    sys, "argv", [str(SCRIPT), *args]), redirect_stdout(stdout), redirect_stderr(stderr):
            conn = constructor.return_value
            conn.getresponse.return_value.status = status
            conn.getresponse.return_value.read.return_value = b'{"text":"hello","x_groq":{"id":"internal"}}'
            if ok:
                runpy.run_path(str(SCRIPT), run_name="__main__")
            else:
                with self.assertRaises(SystemExit) as exc:
                    runpy.run_path(str(SCRIPT), run_name="__main__")
                self.assertNotEqual(exc.exception.code, 0)
                self.assertFalse(stdout.getvalue())
        self.assertNotIn("unused-test-key", stdout.getvalue() + stderr.getvalue())
        return constructor, stdout.getvalue()

    def test_check_is_offline(self):
        for key in ("", "unused-test-key"):
            connection, output = self.invoke(["--check"], key=key, ok=True)
            connection.assert_not_called()
            self.assertEqual(json.loads(output), {"configured": bool(key), "network": False})

    def test_requires_file_key_and_explicit_upload_consent(self):
        for args in (["clip.mp3"], ["--send-to-groq", "https://example.org/a.mp3"],
                     ["--send-to-groq", __file__]):
            self.invoke(args)[0].assert_not_called()
        self.invoke(["--send-to-groq", "a.mp3"], key="")[0].assert_not_called()

    def test_upload_to_fixed_host_does_not_expose_local_name(self):
        with tempfile.TemporaryDirectory() as folder:
            audio = Path(folder) / "private-name.mp3"
            audio.write_bytes(b"ID3test")
            self.invoke(["--s", str(audio)])[0].assert_not_called()
            args = ["--send-to-groq", str(audio)]
            self.invoke(args, key="unused-test-key\nextra")[0].assert_not_called()
            constructor, output = self.invoke(args, ok=True)
            self.assertEqual(constructor.call_args.args[0], "api.groq.com")
            call = constructor.return_value.request.call_args
            self.assertEqual(call.args, ("POST", "/openai/v1/audio/transcriptions"))
            self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer unused-test-key")
            self.assertIn(b"ID3test", call.kwargs["body"])
            self.assertNotIn(b"private-name", call.kwargs["body"])
            self.assertIn(b"whisper-large-v3-turbo", call.kwargs["body"])
            self.assertEqual(json.loads(output)["text"], "hello")
            self.assertNotIn("internal", output)
            self.assertEqual(self.invoke(args, status=307)[0].call_count, 1)
