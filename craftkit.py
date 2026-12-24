#!/usr/bin/env python3
"""craftkit - a small open-source Swiss Army knife for everyday file/text tasks.

Zero third-party dependencies: Python 3.9+ standard library only.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import http.server
import io
import json
import os
import re
import secrets
import socketserver
import string
import sys
from collections import defaultdict
from pathlib import Path

__version__ = "1.0.0"


def cmd_hash(args: argparse.Namespace) -> int:
    algo = args.algo.lower()
    if algo not in hashlib.algorithms_guaranteed:
        print(f"Unsupported algorithm: {algo}", file=sys.stderr)
        return 2
    h = hashlib.new(algo)
    if args.text is not None:
        h.update(args.text.encode("utf-8"))
    else:
        path = Path(args.file)
        if not path.is_file():
            print(f"Not a file: {path}", file=sys.stderr)
            return 1
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
    print(h.hexdigest())
    return 0


def cmd_dedupe(args: argparse.Namespace) -> int:
    root = Path(args.path)
    if not root.is_dir():
        print(f"Not a directory: {root}", file=sys.stderr)
        return 1
    by_size: dict[int, list[Path]] = defaultdict(list)
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            by_size[path.stat().st_size].append(path)
    groups: list[list[Path]] = []
    for candidates in by_size.values():
        if len(candidates) < 2:
            continue
        by_digest: dict[str, list[Path]] = defaultdict(list)
        for path in candidates:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            by_digest[digest].append(path)
        groups.extend(group for group in by_digest.values() if len(group) > 1)
    if not groups:
        print("No duplicates found.")
        return 0
    wasted = 0
    for group in sorted(groups, key=lambda g: str(g[0])):
        print("Duplicate set:")
        for path in group:
            print(f"  {path.stat().st_size:>10} bytes  {path}")
        wasted += (len(group) - 1) * group[0].stat().st_size
    print(f"\n{len(groups)} duplicate group(s), {wasted} bytes reclaimable.")
    return 0


def cmd_convert(args: argparse.Namespace) -> int:
    src, dst = Path(args.input), Path(args.output)
    if not src.is_file():
        print(f"Not a file: {src}", file=sys.stderr)
        return 1
    text = src.read_text(encoding="utf-8")
    if args.format == "csv2json":
        rows = list(csv.DictReader(io.StringIO(text)))
        payload = json.dumps(rows, ensure_ascii=False, indent=2)
    else:
        data = json.loads(text)
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            print("json2csv expects a JSON array of objects", file=sys.stderr)
            return 1
        fieldnames: list[str] = []
        for row in data:
            for key in row:
                if key not in fieldnames:
                    fieldnames.append(key)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)
        payload = buf.getvalue()
    dst.write_text(payload + "\n", encoding="utf-8")
    print(f"Wrote {dst}")
    return 0


def cmd_rename(args: argparse.Namespace) -> int:
    folder = Path(args.path)
    if not folder.is_dir():
        print(f"Not a directory: {folder}", file=sys.stderr)
        return 1
    files = sorted(p for p in folder.iterdir() if p.is_file())
    if args.regex:
        pattern = re.compile(args.regex)
    else:
        pattern = None
    changed = 0
    for idx, path in enumerate(files, start=args.start):
        stem = path.stem
        if pattern:
            stem = pattern.sub(args.replace, stem)
        new_name = args.template.format(n=idx, name=stem, ext=path.suffix)
        if new_name == path.name:
            continue
        target = folder / new_name
        if target.exists():
            print(f"Skip (exists): {path.name} -> {new_name}", file=sys.stderr)
            continue
        print(f"{'DRY-RUN ' if args.dry_run else ''}{path.name} -> {new_name}")
        if not args.dry_run:
            path.rename(target)
        changed += 1
    print(f"{changed} file(s) {'would be ' if args.dry_run else ''}renamed.")
    return 0


def cmd_passgen(args: argparse.Namespace) -> int:
    alphabet = string.ascii_letters + string.digits
    if args.symbols:
        alphabet += "!@#$%^&*()-_=+[]{}"
    if args.length < 4:
        print("Length must be at least 4", file=sys.stderr)
        return 2
    required = [
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.digits),
    ]
    if args.symbols:
        required.append(secrets.choice("!@#$%^&*()-_=+[]{}"))
    chars = required + [secrets.choice(alphabet) for _ in range(args.length - len(required))]
    secrets.SystemRandom().shuffle(chars)
    print("".join(chars))
    return 0


def cmd_encode(args: argparse.Namespace) -> int:
    raw = args.text.encode("utf-8")
    if args.codec == "base64":
        out = base64.b64encode(raw).decode("ascii") if args.mode == "encode" else base64.b64decode(args.text, validate=True).decode("utf-8")
    else:
        from urllib.parse import quote, unquote

        out = quote(args.text, safe="") if args.mode == "encode" else unquote(args.text)
    print(out)
    return 0


def cmd_json(args: argparse.Namespace) -> int:
    text = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    data = json.loads(text)
    out = json.dumps(data, ensure_ascii=False, indent=None if args.compact else 2, sort_keys=args.sort_keys)
    if args.output:
        Path(args.output).write_text(out + "\n", encoding="utf-8")
    else:
        print(out)
    return 0


def cmd_tree(args: argparse.Namespace) -> int:
    root = Path(args.path)
    if not root.is_dir():
        print(f"Not a directory: {root}", file=sys.stderr)
        return 1
    max_depth = args.depth
    count = 0

    def walk(folder: Path, prefix: str, depth: int) -> None:
        nonlocal count
        if max_depth is not None and depth > max_depth:
            return
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            return
        entries = [e for e in entries if not args.hidden and not e.name.startswith(".")]
        for idx, entry in enumerate(entries):
            last = idx == len(entries) - 1
            print(f"{prefix}{'└── ' if last else '├── '}{entry.name}{'/' if entry.is_dir() else ''}")
            count += 1
            if entry.is_dir():
                walk(entry, prefix + ("    " if last else "│   "), depth + 1)

    print(f"{root}/")
    walk(root, "", 1)
    if args.summary:
        print(f"\n{count} item(s)")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    text = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
    lines = text.splitlines()
    words = re.findall(r"\b\w+\b", text, flags=re.UNICODE)
    print(
        json.dumps(
            {
                "bytes": len(text.encode("utf-8")),
                "chars": len(text),
                "lines": len(lines),
                "words": len(words),
            },
            indent=2,
        )
    )
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    folder = Path(args.path).resolve()
    if not folder.is_dir():
        print(f"Not a directory: {folder}", file=sys.stderr)
        return 1
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(folder), **kw)

        def log_message(self, fmt, *values):
            print(f"[{self.address_string()}] {fmt % values}")

    with socketserver.TCPServer((args.host, args.port), QuietHandler) as httpd:
        print(f"Serving {folder} at http://{args.host}:{args.port}  (Ctrl+C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nBye!")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="craftkit", description="A tiny open-source toolbox that does (almost) everything.")
    parser.add_argument("--version", action="version", version=f"craftkit {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("hash", help="Hash a file or a text string")
    p.add_argument("file", nargs="?", help="Path to file")
    p.add_argument("--text", help="Hash this text instead of a file")
    p.add_argument("--algo", default="sha256", help="Algorithm (default: sha256)")
    p.set_defaults(func=cmd_hash)

    p = sub.add_parser("dedupe", help="Find duplicate files recursively")
    p.add_argument("path", nargs="?", default=".", help="Folder to scan")
    p.set_defaults(func=cmd_dedupe)

    p = sub.add_parser("convert", help="Convert between CSV and JSON")
    p.add_argument("format", choices=["csv2json", "json2csv"])
    p.add_argument("input")
    p.add_argument("output")
    p.set_defaults(func=cmd_convert)

    p = sub.add_parser("rename", help="Batch rename files in a folder")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--template", default="{n:03d}{ext}", help="Python format with n, name, ext")
    p.add_argument("--regex", help="Regex to replace in stem before templating")
    p.add_argument("--replace", default="")
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_rename)

    p = sub.add_parser("passgen", help="Generate a strong random password")
    p.add_argument("--length", type=int, default=20)
    p.add_argument("--symbols", action="store_true")
    p.set_defaults(func=cmd_passgen)

    p = sub.add_parser("encode", help="Base64 / URL encode or decode")
    p.add_argument("mode", choices=["encode", "decode"])
    p.add_argument("text")
    p.add_argument("--codec", choices=["base64", "url"], default="base64")
    p.set_defaults(func=cmd_encode)

    p = sub.add_parser("json", help="Pretty-print, compact or sort JSON")
    p.add_argument("input", nargs="?", default="-")
    p.add_argument("--output")
    p.add_argument("--compact", action="store_true")
    p.add_argument("--sort-keys", action="store_true")
    p.set_defaults(func=cmd_json)

    p = sub.add_parser("tree", help="Show a directory tree")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--depth", type=int)
    p.add_argument("--hidden", action="store_true")
    p.add_argument("--summary", action="store_true")
    p.set_defaults(func=cmd_tree)

    p = sub.add_parser("stats", help="Count bytes, chars, lines and words")
    p.add_argument("input", nargs="?", default="-")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("serve", help="Serve a folder over HTTP")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
