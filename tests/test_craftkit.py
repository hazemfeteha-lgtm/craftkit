import contextlib
import io
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import craftkit  # noqa: E402


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = craftkit.main(list(argv))
    return code, out.getvalue().strip()


class CraftkitTests(unittest.TestCase):
    def test_hash_text_and_file(self):
        code, out = run("hash", "--text", "hello")
        self.assertEqual(code, 0)
        self.assertEqual(out, hashlib_sha256("hello"))
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.txt"
            f.write_bytes(b"hello")
            self.assertEqual(run("hash", str(f))[1], hashlib_sha256("hello"))

    def test_dedupe(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.txt").write_text("same")
            (root / "sub").mkdir()
            (root / "sub" / "b.txt").write_text("same")
            (root / "c.txt").write_text("different")
            code, out = run("dedupe", str(root))
            self.assertEqual(code, 0)
            self.assertIn("1 duplicate group", out)

    def test_convert_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            csv_path, json_path, back_path = root / "in.csv", root / "out.json", root / "back.csv"
            csv_path.write_text("name,qty\npen,3\nbook,1\n", encoding="utf-8")
            self.assertEqual(run("convert", "csv2json", str(csv_path), str(json_path))[0], 0)
            self.assertEqual(json.loads(json_path.read_text()), [{"name": "pen", "qty": "3"}, {"name": "book", "qty": "1"}])
            self.assertEqual(run("convert", "json2csv", str(json_path), str(back_path))[0], 0)
            self.assertIn("pen,3", back_path.read_text())

    def test_rename_dry_run_and_real(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "photo one.jpg").write_bytes(b"x")
            (root / "photo two.jpg").write_bytes(b"y")
            code, out = run("rename", str(root), "--template", "img-{n:03d}{ext}", "--dry-run")
            self.assertEqual(code, 0)
            self.assertIn("DRY-RUN", out)
            self.assertTrue((root / "photo one.jpg").exists())
            run("rename", str(root), "--template", "img-{n:03d}{ext}")
            self.assertTrue((root / "img-001.jpg").exists())
            self.assertTrue((root / "img-002.jpg").exists())

    def test_passgen(self):
        code, out = run("passgen", "--length", "24", "--symbols")
        self.assertEqual(code, 0)
        self.assertEqual(len(out), 24)
        self.assertTrue(any(c in "!@#$%^&*()-_=+[]{}" for c in out))
        self.assertNotEqual(out, run("passgen", "--length", "24", "--symbols")[1])

    def test_encode_decode(self):
        code, encoded = run("encode", "encode", "مرحبا world")
        self.assertEqual(code, 0)
        self.assertEqual(run("encode", "decode", encoded)[1], "مرحبا world")
        code, url = run("encode", "encode", "a b&c", "--codec", "url")
        self.assertEqual(code, 0)
        self.assertEqual(run("encode", "decode", url, "--codec", "url")[1], "a b&c")

    def test_json_and_stats(self):
        with mock.patch("sys.stdin", io.StringIO('{"b": 2, "a": 1}')):
            code, out = run("json", "-", "--compact", "--sort-keys")
        self.assertEqual(code, 0)
        self.assertEqual(out, '{"a": 1, "b": 2}')
        with mock.patch("sys.stdin", io.StringIO("hello world\nsecond line\n")):
            code, out = run("stats", "-")
        self.assertEqual(code, 0)
        stats = json.loads(out)
        self.assertEqual(stats["lines"], 2)
        self.assertEqual(stats["words"], 4)

    def test_tree(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "one").mkdir()
            (root / "one" / "file.txt").write_text("x")
            code, out = run("tree", str(root), "--summary")
            self.assertEqual(code, 0)
            self.assertIn("one/", out)
            self.assertIn("file.txt", out)
            self.assertIn("item(s)", out)


def hashlib_sha256(text):
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


if __name__ == "__main__":
    unittest.main()
