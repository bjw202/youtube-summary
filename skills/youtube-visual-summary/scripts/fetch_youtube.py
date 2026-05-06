#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from common import require_executable, run, slugify, work_dir, write_json


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch YouTube metadata and captions quickly.")
    parser.add_argument("url")
    parser.add_argument("--run-root", default="runs")
    parser.add_argument("--sub-langs", default="ko.*,en.*")
    args = parser.parse_args()

    yt_dlp = require_executable("yt-dlp")
    run_root = Path(args.run_root)
    run_root.mkdir(parents=True, exist_ok=True)

    meta_proc = run([yt_dlp, "--dump-single-json", "--no-warnings", "--skip-download", args.url])
    metadata = json.loads(meta_proc.stdout)
    slug = slugify(metadata.get("title") or metadata.get("id") or "video")
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    run_dir = run_root / f"{stamp}_{slug}"
    run_dir.mkdir(parents=True, exist_ok=True)
    internal_dir = work_dir(run_dir)
    captions_dir = internal_dir / "captions"
    captions_dir.mkdir(parents=True, exist_ok=True)

    write_json(internal_dir / "input.json", {"url": args.url, "sub_langs": args.sub_langs})
    write_json(internal_dir / "metadata.json", metadata)

    outtmpl = str(captions_dir / "%(id)s.%(ext)s")
    subtitle_cmd = [
        yt_dlp,
        "--skip-download",
        "--write-subs",
        "--write-auto-subs",
        "--sub-langs",
        args.sub_langs,
        "--sub-format",
        "vtt/srv3/srv2/srv1/ttml/best",
        "-o",
        outtmpl,
        args.url,
    ]
    run(subtitle_cmd)

    print(run_dir.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
