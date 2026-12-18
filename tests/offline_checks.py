"""Dependency-free smoke checks, useful when PyPI is inaccessible."""
import importlib.util
from pathlib import Path
import unittest
import ast

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("file_validation", ROOT/"backend/utils/file_validation.py")
validation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validation)

class OfflineChecks(unittest.TestCase):
    def test_supported_headers(self):
        self.assertEqual(validation.validate("x.wav", "audio/wav", b"RIFF1234WAVE"), (".wav", "audio"))
        self.assertEqual(validation.validate("x.mp4", "video/mp4", b"1234ftypisom"), (".mp4", "video"))
        self.assertEqual(validation.validate("x.webm", "audio/webm", b"\x1a\x45\xdf\xa3"), (".webm", "audio"))
    def test_invalid_headers(self):
        for name,mime,header in [("x.exe","application/octet-stream",b"abc"),("x.wav","audio/wav",b"abc"),("x.mp4","text/plain",b"1234ftypisom")]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                validation.validate(name,mime,header)
    def test_python_syntax(self):
        for f in (ROOT/"backend").rglob("*.py"):
            ast.parse(f.read_text())
    def test_frontend_resources(self):
        index = (ROOT/"frontend/index.html").read_text()
        for path in ["style.css","app.js"]:
            self.assertTrue((ROOT/"frontend"/path).is_file())
            self.assertIn('/'+path,index)
        for template in ["home","upload","processing","cookbook"]:
            self.assertIn('id="'+template+'"',index)
if __name__=="__main__":
    unittest.main()
