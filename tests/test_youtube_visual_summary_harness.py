from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "youtube-visual-summary"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

from build_transcript import clean_text, collapse_rolling_segments, parse_vtt, score_caption  # noqa: E402
from common import existing_work_dir, format_ts, parse_ts, read_json, work_dir, write_json  # noqa: E402
from extract_frames import find_frame_source, sample_times  # noqa: E402
from fetch_frame_source import DEFAULT_FORMAT  # noqa: E402
from setup_venv import PACKAGES, venv_python  # noqa: E402


class CommonTests(unittest.TestCase):
    def test_timestamp_helpers_round_trip_common_shapes(self) -> None:
        self.assertEqual(parse_ts("00:01.500"), 1.5)
        self.assertEqual(parse_ts("01:02:03,250"), 3723.25)
        self.assertEqual(format_ts(65), "01:05")
        self.assertEqual(format_ts(3661), "01:01:01")

    def test_work_dir_helpers_prefer_new_internal_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            self.assertEqual(work_dir(run_dir), run_dir / "_work")
            self.assertEqual(existing_work_dir(run_dir), run_dir)
            (run_dir / "_work").mkdir()
            self.assertEqual(existing_work_dir(run_dir), run_dir / "_work")


class TranscriptTests(unittest.TestCase):
    def test_clean_text_removes_tags_entities_and_extra_space(self) -> None:
        text = clean_text(["<c>Revenue &amp; margin</c>", "   increased   "])
        self.assertEqual(text, "Revenue & margin increased")

    def test_parse_vtt_extracts_segments_and_merges_duplicate_cues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.ko.vtt"
            path.write_text(
                "\n".join(
                    [
                        "WEBVTT",
                        "",
                        "00:00:01.000 --> 00:00:02.000 align:start position:0%",
                        "<c>Hello &amp; welcome</c>",
                        "",
                        "00:00:01.010 --> 00:00:02.500",
                        "Hello &amp; welcome",
                        "",
                        "00:00:03.000 --> 00:00:05.000",
                        "Next topic",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            segments = parse_vtt(path)

        self.assertEqual(
            segments,
            [
                {"start": 1.0, "end": 2.5, "text": "Hello & welcome"},
                {"start": 3.0, "end": 5.0, "text": "Next topic"},
            ],
        )

    def test_score_caption_prefers_korean_then_english_then_other(self) -> None:
        paths = [Path("video.en.vtt"), Path("video.ja.vtt"), Path("video.ko.vtt")]
        ordered = sorted(paths, key=score_caption)
        self.assertEqual([p.name for p in ordered], ["video.ko.vtt", "video.en.vtt", "video.ja.vtt"])

    def test_collapse_rolling_segments_appends_only_new_words(self) -> None:
        collapsed = collapse_rolling_segments(
            [
                {"start": 0.0, "end": 3.0, "text": "risk is the most important"},
                {"start": 3.0, "end": 6.0, "text": "risk is the most important part to manage."},
                {"start": 6.0, "end": 9.0, "text": "part to manage. Keep position sizing simple."},
            ],
            max_duration=20.0,
        )
        self.assertEqual(
            collapsed,
            [
                {
                    "start": 0.0,
                    "end": 6.0,
                    "text": "risk is the most important part to manage.",
                },
                {"start": 6.0, "end": 9.0, "text": "Keep position sizing simple."},
            ],
        )

    def test_build_transcript_cli_writes_caption_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            internal_dir = run_dir / "_work"
            captions_dir = internal_dir / "captions"
            captions_dir.mkdir(parents=True)
            write_json(internal_dir / "metadata.json", {"title": "Fixture Video"})
            (captions_dir / "fixture.ko.vtt").write_text(
                "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n첫 번째 내용\n",
                encoding="utf-8",
            )

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "build_transcript.py"), str(run_dir)],
                text=True,
                capture_output=True,
            )

            self.assertEqual(proc.returncode, 0, proc.stderr)
            transcript = read_json(internal_dir / "transcript.json")
            self.assertEqual(transcript["source"], "caption")
            self.assertEqual(transcript["language"], "ko")
            self.assertEqual(transcript["segments"][0]["text"], "첫 번째 내용")

    def test_build_transcript_cli_fails_without_captions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            write_json(run_dir / "metadata.json", {"title": "No Captions"})

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "build_transcript.py"), str(run_dir)],
                text=True,
                capture_output=True,
            )

            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("no VTT captions found", proc.stderr)


class FrameExtractionTests(unittest.TestCase):
    def test_sample_times_uses_multiple_points_with_margins(self) -> None:
        self.assertEqual(sample_times(10, 70, 8), [12.0, 26.0, 40.0, 54.0, 68.0])

    def test_sample_times_respects_max_frames(self) -> None:
        times = sample_times(0, 300, 4)
        self.assertEqual(len(times), 4)
        self.assertGreater(times[0], 0)
        self.assertLess(times[-1], 300)

    def test_find_frame_source_prefers_frame_source_over_legacy_preview(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            legacy = run_dir / "video-preview.mp4"
            current = run_dir / "frame-source.webm"
            legacy.write_bytes(b"legacy")
            current.write_bytes(b"current")
            self.assertEqual(find_frame_source(run_dir), current)


class RenderMarkdownTests(unittest.TestCase):
    def test_render_markdown_copies_selected_images_and_writes_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            internal_dir = run_dir / "_work"
            frame_dir = internal_dir / "frames" / "chapter-01"
            frame_dir.mkdir(parents=True)
            image = frame_dir / "chapter-01-f001.jpg"
            image.write_bytes(b"fake image bytes")
            write_json(internal_dir / "input.json", {"url": "https://youtu.be/example"})
            write_json(
                internal_dir / "metadata.json",
                {
                    "title": "Fixture Video",
                    "channel": "Fixture Channel",
                    "duration": 125,
                    "webpage_url": "https://youtu.be/example",
                },
            )
            write_json(
                internal_dir / "chapters.codex.json",
                {
                    "summary_level": "normal",
                    "chapters": [
                        {
                            "id": "chapter-01",
                            "title": "Revenue Chart",
                            "start": 0,
                            "end": 65,
                            "summary_bullets": ["Revenue increased."],
                            "visual_query": "revenue chart",
                        }
                    ],
                },
            )
            write_json(
                internal_dir / "selected-frames.json",
                {
                    "selections": [
                        {
                            "chapter_id": "chapter-01",
                            "frame_id": "chapter-01-f001",
                            "timestamp": 12.0,
                            "image_path": "frames/chapter-01/chapter-01-f001.jpg",
                            "reason": "The chart is readable.",
                        }
                    ]
                },
            )

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "render_markdown.py"), str(run_dir)],
                text=True,
                capture_output=True,
            )

            self.assertEqual(proc.returncode, 0, proc.stderr)
            summary = (run_dir / "summary.md").read_text(encoding="utf-8")
            self.assertIn("# Fixture Video", summary)
            self.assertIn("![revenue chart](images/chapter-01.jpg)", summary)
            self.assertIn("*Frame: 00:12. The chart is readable.*", summary)
            self.assertEqual((run_dir / "images" / "chapter-01.jpg").read_bytes(), b"fake image bytes")


class MetadataTests(unittest.TestCase):
    def test_skill_frontmatter_and_agent_metadata_exist(self) -> None:
        skill_md = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill_md.startswith("---\nname: youtube-visual-summary"))
        agent_yaml = (SKILL / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("YouTube Visual Summary", agent_yaml)

    def test_skill_guides_users_to_local_venv_commands(self) -> None:
        skill_md = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("python3 skills/youtube-visual-summary/scripts/setup_venv.py", skill_md)
        self.assertIn(".venv/bin/python skills/youtube-visual-summary/scripts/env_check.py --json", skill_md)
        self.assertIn(".venv/bin/python skills/youtube-visual-summary/scripts/fetch_frame_source.py RUN_DIR", skill_md)
        self.assertIn("By default, download a low-resolution video-only frame source", skill_md)
        self.assertNotIn("python3 scripts/fetch_youtube.py", skill_md)

    def test_setup_venv_declares_runtime_packages(self) -> None:
        self.assertIn("yt-dlp", PACKAGES)
        self.assertIn("Pillow", PACKAGES)
        self.assertIn("pydantic", PACKAGES)
        self.assertIn("height<=720", DEFAULT_FORMAT)
        self.assertEqual(venv_python(Path("/tmp/example-venv")).as_posix(), "/tmp/example-venv/bin/python")


class SummaryLevelsTests(unittest.TestCase):
    def test_detailed_level_requires_note_like_density(self) -> None:
        levels = (SKILL / "references" / "summary-levels.md").read_text(encoding="utf-8")
        self.assertIn("Write the chapter like detailed notes, not a compressed recap.", levels)
        self.assertIn("Use 6-10 bullets per chapter", levels)
        self.assertIn("Keep separate facts separate.", levels)


if __name__ == "__main__":
    unittest.main()
