#!/usr/bin/env python3
"""Synthetic, offline regression checks. No Quark CLI or network."""
from pathlib import Path
import runpy

root = Path(__file__).resolve().parents[1] / "quark-movie-archive" / "scripts"
screen = runpy.run_path(str(root / "screen_share.py"))["screen"]
scrub = runpy.run_path(str(root / "quark_cli.py"))["scrub"]

rows = [
    ("北岸清晨.2025.mkv", "candidate"),
    ("北岸清晨.2025.trailer.mp4", "exclude"),
    ("北岸清晨.2024.mkv", "exclude"),
    ("北岸清晨.S01E01.2025.mp4", "exclude"),
    ("北岸清晨.2025.zh.srt", "subtitle"),
    ("北岸清晨.mkv", "review"),
    ("北岸清晨.2025.CD1.mkv", "review"),
]
record = {"type": "result", "action": "share-detail", "code": 0,
          "data": {"files": [{"filename": n, "fid": f"demo-{i}",
                              "size": 1234567890, "file_type": "1"}
                             for i, (n, _) in enumerate(rows)]}}
actual = screen([record], ["北岸清晨"], "2025")["items"]
for item, (_, expected) in zip(actual, rows):
    assert item["group"] == expected, item
assert len(actual) == len(rows)
assert "DEMO_SECRET" not in scrub("Authorization: Bearer DEMO_SECRET")
assert "DEMO_SECRET" not in scrub("access_token=DEMO_SECRET")
print("Offline checks passed: seven classification cases and two secret-redaction cases.")

# Scope guard tests; imports alone never call the official CLI.
import argparse
import contextlib
import io
from types import SimpleNamespace
scope = runpy.run_path(str(root / "quark_cli.py"))["check_scope"]
def allowed(command, args, write=False):
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            scope(SimpleNamespace(command=command, arguments=args, allow_write=write),
                  argparse.ArgumentParser())
        return True
    except SystemExit:
        return False
assert allowed("share-detail", ["--url", "https://pan.quark.cn/s/example"])
assert not allowed("share-detail", ["--url", "https://invalid.example/s/example"])
assert not allowed("share-search", ["--url", "https://pan.quark.cn.evil.example/s/example", "--keyword", "demo"])
assert not allowed("saveas", ["--url", "https://pan.quark.cn/s/example", "--fid-list", "demo"], False)
assert not allowed("saveas", ["--url", "https://pan.quark.cn/s/example", "--fid-list", "demo,demo"], True)
assert not allowed("saveas", ["--url", "https://pan.quark.cn/s/example", "--fid-list", "0"], True)
assert allowed("saveas", ["--url", "https://pan.quark.cn/s/example", "--fid-list", "demo"], True)
assert not allowed("create-folder", ["--dir-path", "../outside", "--parent-fid", "demo"], True)
assert not allowed("share-detail", ["--url", "https://pan.quark.cn/s/example", "--verbose"])
print("Nine additional offline scope checks passed.")
