---
name: youtube-visual-summary
description: Create caption-first visual Markdown summaries for downloadable public YouTube videos. Use when the user gives a YouTube URL and asks for a short, normal, detailed, visual, image-backed, timestamped, or chaptered summary without using OpenAI APIs. The skill orchestrates local tools such as yt-dlp and ffmpeg while Codex performs chaptering, summarization, and visual frame matching from local transcript and image candidates.
---

# YouTube Visual Summary

## Operating Model

Use this as a Codex-orchestrated local harness, not as a fully autonomous remote AI pipeline.

- Do not call OpenAI APIs, OpenAI SDKs, or remote LLM/Vision endpoints.
- Use local scripts only for deterministic work: metadata/caption download, optional low-resolution frame-source download, caption normalization, frame extraction, contact sheets, and Markdown rendering.
- Perform LLM-like work directly in Codex: intent parsing, chaptering, summarization, visual query writing, and final frame selection.
- Treat captions as the default transcript source. Do not extract audio or run STT unless the user explicitly accepts the optional STT extension after captions are unavailable.

## Quick Start

Run commands from the project root unless paths are absolute.

1. Parse the user request into:

   - `url`: YouTube URL
   - `summary_level`: `short`, `normal`, or `detailed`; default to `normal`
   - `run_root`: default to the current workspace `runs/`

2. Prepare the project-root Python environment.

   Users are not expected to understand Python packaging. Keep dependencies inside the project root `.venv` instead of installing them into the system Python.

   ```bash
   python3 skills/youtube-visual-summary/scripts/setup_venv.py
   ```

   This creates or updates `.venv` in the project root using `uv` when available, otherwise standard `python -m venv`. Use `.venv/bin/python` for every later Python command. If package downloads require approval, explain that the packages are installed only inside the project-root virtual environment.

3. Check tools:

   ```bash
   .venv/bin/python skills/youtube-visual-summary/scripts/env_check.py --json
   ```

   If a required external tool is missing, explain what it is used for before installing or asking for approval. `ffmpeg` and `ffprobe` remain system tools; Python packages live in the project-root `.venv`.

4. Fetch metadata and captions first. This is the fast path and should happen before any video download:

   ```bash
   .venv/bin/python skills/youtube-visual-summary/scripts/fetch_youtube.py "URL" --run-root runs
   ```

   Read the emitted run directory path from stdout.

5. Build `_work/transcript.json` from downloaded captions:

   ```bash
   .venv/bin/python skills/youtube-visual-summary/scripts/build_transcript.py RUN_DIR
   ```

   If this fails because there are no captions, stop the default workflow and ask whether to use an optional local STT extension. Do not proceed to audio extraction by default.

6. Read `RUN_DIR/_work/transcript.json`. Create `RUN_DIR/_work/chapters.codex.json` yourself. Follow `references/summary-levels.md` for density and produce this schema:

   For `detailed`, write chapter notes that feel like a detailed walkthrough rather than a compressed recap.

   ```json
   {
     "summary_level": "normal",
     "chapters": [
       {
         "id": "chapter-01",
         "title": "Chapter title",
         "start": 12.0,
         "end": 145.5,
         "summary_bullets": ["..."],
         "visual_query": "specific scene or on-screen content to find"
       }
     ]
   }
   ```

7. By default, download a low-resolution video-only frame source so the summary can include explanation images. Only skip this step when the user explicitly asks for a text-only summary. Do not download audio and do not merge streams:

   ```bash
   .venv/bin/python skills/youtube-visual-summary/scripts/fetch_frame_source.py RUN_DIR
   ```

   Skip this step only for text-only summaries.

8. Extract candidate frames:

   ```bash
   .venv/bin/python skills/youtube-visual-summary/scripts/extract_frames.py RUN_DIR
   ```

9. Create contact sheets:

   ```bash
   .venv/bin/python skills/youtube-visual-summary/scripts/make_contact_sheets.py RUN_DIR
   ```

10. Select frames. Read `references/frame-selection-rubric.md`, inspect contact sheets and individual candidate images as needed, then write `RUN_DIR/_work/selected-frames.json`:

   ```json
   {
     "selections": [
       {
         "chapter_id": "chapter-01",
         "frame_id": "chapter-01-f003",
         "timestamp": 83.2,
         "image_path": "frames/chapter-01/chapter-01-f003.jpg",
         "reason": "The chart described in the summary is visible and readable."
       }
     ]
   }
   ```

11. Render Markdown:

   ```bash
   .venv/bin/python skills/youtube-visual-summary/scripts/render_markdown.py RUN_DIR
   ```

   Return the generated `summary.md` path and mention any limitations. The final user-facing files are `RUN_DIR/summary.md` and copied images under `RUN_DIR/images/`; intermediate harness files stay under `RUN_DIR/_work/`.

## Environment Policy

Use a project-root `.venv` for Python dependencies. Do not ask users to choose between Python versions, pip locations, or global package installs.

- Prefer `python3 skills/youtube-visual-summary/scripts/setup_venv.py` as the single setup command.
- Use `.venv/bin/python` after setup.
- Do not install packages globally unless the user explicitly asks for a global setup.
- If `uv` is installed, `setup_venv.py` uses it automatically. If not, it falls back to standard `venv` and `pip`.
- Keep external binaries separate: `ffmpeg` and `ffprobe` are still installed through the OS package manager, not pip.

## Caption Policy

Use captions in this order:

1. Manual captions matching the requested or detected language
2. Auto-generated captions
3. Other available captions if the user accepts cross-language output

When no captions exist, the default result is a clear failure with an optional STT offer. STT is intentionally outside the MVP because it requires audio extraction, model downloads, longer runtime, and more environment-specific failure handling.

## Frame Policy

Never use a single midpoint timestamp as the chapter image. Generate candidates across the chapter range and compare them visually.

Download video by default so explanation images can be included unless the user explicitly asks for text-only output. Use `fetch_frame_source.py`, which downloads a balanced 720p-or-lower video-only stream as `_work/frame-source.*`. This avoids the slow `bestvideo+bestaudio` path and avoids audio/video merging.

Prefer frames that show the thing the chapter summary discusses:

- slides, charts, tables, code, product screens, maps, demos, documents, or visible objects
- readable on-screen text or numbers when the summary depends on them
- speaker faces only when the chapter is actually about the speaker, emotion, interview context, or identity

If all candidates are weak, rerun extraction with denser sampling before choosing.

## References

- Read `references/workflow.md` for the full orchestration checklist.
- Read `references/summary-levels.md` before creating `chapters.codex.json`.
- Read `references/frame-selection-rubric.md` before selecting frames.
- Read `references/troubleshooting.md` when downloads, captions, or frames fail.
