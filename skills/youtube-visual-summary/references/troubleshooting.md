# Troubleshooting

## Missing `yt-dlp`

First run:

```bash
python3 skills/youtube-visual-summary/scripts/setup_venv.py
```

Then rerun:

```bash
.venv/bin/python skills/youtube-visual-summary/scripts/env_check.py --json
```

Explain that `yt-dlp` is required to read metadata and captions from YouTube and should live inside the project-root `.venv`, not the user's system Python.

## Missing `ffmpeg`

Explain that `ffmpeg` is required to extract candidate frames from the downloaded frame-source video.

## No Captions

Default behavior:

- Stop the workflow.
- Tell the user no manual or auto captions were available.
- Offer optional local STT only if they accept audio extraction, model download, and longer runtime.

Do not silently fall back to STT.

## Download Failure

Try:

```bash
yt-dlp -F URL
```

For caption failures, retry `fetch_youtube.py` with narrower subtitle languages, such as `--sub-langs "en.*"`.

For frame-source failures, retry with a smaller video-only format:

```bash
.venv/bin/python skills/youtube-visual-summary/scripts/fetch_frame_source.py RUN_DIR --format "worstvideo[ext=mp4]/worstvideo"
```

Private, region-limited, members-only, age-restricted, or bot-protected videos may not be supported.

## Slow Video Download

Do not use `bestvideo+bestaudio` for frame extraction. Images do not need audio, and merging separate audio/video streams is slow. Use:

```bash
.venv/bin/python skills/youtube-visual-summary/scripts/fetch_frame_source.py RUN_DIR
```

This downloads only a video-only frame source as `_work/frame-source.*`.

The default format targets a balanced 720p-or-lower video-only stream so screenshots are readable without downloading full-quality video or audio.

## Contact Sheet Failure

Run `python3 skills/youtube-visual-summary/scripts/setup_venv.py` to install `Pillow` inside the project-root `.venv`. The rest of the pipeline can still inspect individual frame files, but contact sheets are strongly preferred.

## Weak Frame Candidates

Rerun extraction with denser sampling:

```bash
.venv/bin/python skills/youtube-visual-summary/scripts/extract_frames.py RUN_DIR --max-frames-per-chapter 16
.venv/bin/python skills/youtube-visual-summary/scripts/make_contact_sheets.py RUN_DIR
```
