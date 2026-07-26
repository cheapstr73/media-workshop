# Media Workshop

A small PyQt6 media-prep utility for renaming MakeMKV episode rips, generating subtitles with `stable-ts`, and post-processing `.srt` files.

## Workflow Tabs

The top of the application is split into four workflow tabs:

1. **Rename Episodes**
   - Load a MakeMKV season folder, `D1`/`D2` disk folders, or media files.
   - Rename queued files in table order using `Show Name S01E01.ext` naming.

2. **Consolidate Files**
   - Move or copy queued renamed episodes into one destination folder.
   - Can include matching `.srt` subtitle files with the same base filename.

3. **Rip Subtitles**
   - Load media files and run Stable-TS.
   - Supports the media Input Extension filter.
   - Can automatically post-process newly generated `.srt` subtitles.

4. **Process Subtitles**
   - Load existing `.srt` files or a folder of subtitles.
   - Runs only the post-processing cleanup step.
   - Does not run Stable-TS.

The **Rename Episodes**, **Consolidate Files**, and **Rip Subtitles** tabs share the same media queue, so you can load files, rename them, consolidate them into a season folder, then switch directly to subtitle ripping without reloading. Switching to or from **Process Subtitles** prompts to clear the queue because that workflow uses `.srt` files instead of videos.

## Features

- Drag/drop one folder, multiple folders, or individual files from Dolphin.
- Drag/drop behavior follows the selected workflow tab.
- Queue table with full source path, status, progress, and live duration.
- Startup column widths keep all column titles visible.
- Full file paths are visible in the File column, stored as tooltips, and available from the right-click menu.
- Completed subtitle files can be opened from the queue row right-click menu.
- MakeMKV-style season folders with `D1`, `D2`, `D3`, etc. are ordered by disk folder first and empty disk folders are ignored.
- General and Subtitle Formatting settings are shown side-by-side on the Rip Subtitles tab.
- Consolidate Files can move or copy queued media files and matching `.srt` subtitles into one destination folder.
- Advanced Stable-TS settings are available from the **Advanced Settings...** dialog.
- Post-processing options are shown directly on the **Process Subtitles** tab.
- Post-processing presets provide quick defaults for TV shows, movies, conservative cleanup, and aggressive cleanup.
- User preferences persist in `~/.config/media-workshop/settings.json`, including the selected icon style.
- Shared Clear List and Remove Selected buttons.
- Collapsible processing log with Clear Log, Select All, and Save Log controls.
- Session logs auto-save under `~/.local/share/media-workshop/logs/`.
- Stable-TS progress output is parsed into the Progress column when available.
- Bottom status summary.
- Stable-TS execution is handled inside the application with `QProcess`, so the GUI stays responsive.

## Defaults

```bash
MODEL="medium"
THREADS="8"
--language en
--output_format srt
--word_level false
--suppress_silence true
--max_chars 60
--max_words 15
--regroup true
```

The GUI always uses `--language en` internally.

## Install Requirements

```bash
python3 -m pip install PyQt6 stable-ts
```

Tested target Stable-TS version:

```text
stable-ts 2.19.1
```

## Run

From the project folder:

```bash
./run.sh
```

or:

```bash
python3 -m source.main
```

## Episode Renaming

Use the **Rename Episodes** tab.

Drag/drop a season folder or multiple disc folders into the queue, enter the show name, season, and starting episode on the tab, then click **Rename Episodes**.

For MakeMKV-style season folders, the app detects immediate disk folders named `D1`, `D2`, `D3`, `D010`, etc. It adds media from non-empty disk folders in natural disk order, then sorts files inside each disk folder naturally. Empty folders such as `D8` or `D010` are ignored.

The Rename Episodes tab asks for:

- Show Name
- Season Number
- Starting Episode

Files are renamed in the current table order. Single-digit seasons and episodes are padded automatically, for example:

```text
Perry Mason S03E01.mkv
Perry Mason S03E02.mkv
Perry Mason S03E03.mkv
```

The original file extension is preserved. The rename operation is blocked if a generated output filename already exists.

## Consolidate Files

Use the **Consolidate Files** tab after renaming episodes when files are still spread across multiple disc folders.

Options:

- **Destination Folder** selects the final season folder.
- **Move Files** moves queued media into the destination.
- **Copy Files** copies queued media into the destination.
- **Include Matching Subtitles** also moves/copies `.srt` files with the same base filename as each queued media file.
- **Create Destination Folder If Missing** creates the destination folder before consolidating.

The table is updated to point at the destination media files after consolidation, so the same queue can be used for subtitle ripping.

## Subtitle Ripping

Use the **Rip Subtitles** tab.

Notes:

- The Threads control automatically uses the detected logical CPU thread count as its maximum.
- The app can run multiple Stable-TS jobs in parallel using **Concurrent Rips** and **Threads per Job**.
- Existing subtitle skipping is available with the `Skip if subtitle already exists` checkbox.
- If skipping is disabled and the target subtitle already exists, the app removes the existing output before launching Stable-TS so Stable-TS does not stop for an interactive overwrite prompt.
- Previously skipped rows can be processed later: delete the existing subtitle and press **Start Subtitle Rip** again.
- Output filenames are generated beside the source media file, using the selected output format.
- **Use Beam Search** is off by default. When enabled in Advanced Settings, Media Workshop adds `--beam_size` and `--best_of` to the Stable-TS command. Higher beam/best-of values may significantly increase processing time.

## Subtitle Post Processing

Post-processing can run in two ways:

1. Automatically after Stable-TS creates a new `.srt` file on the **Rip Subtitles** tab.
2. Manually against existing `.srt` files on the **Process Subtitles** tab.

Post-processing:

- Backs up the original subtitle to a `sub_backups` folder beside the subtitle.
- Rewrites the subtitle with cleaned text and balanced two-line wrapping.
- Merges very short nearby subtitle blocks when they meet the configured safety rules.
- Logs whether post-processing ran, was skipped, completed, or failed.

Post-processing settings are shown directly on the **Process Subtitles** tab. The **Preset** dropdown updates the main cleanup values:

| Preset | Best For | Behavior |
| --- | --- | --- |
| TV Shows | Default DVD/TV episode workflow | Balanced cleanup for fast dialog and Plex viewing. |
| Movies | Slower-paced movie dialog | Slightly longer minimum duration and wider wrapping. |
| Conservative | Already-good subtitles | Makes fewer changes and avoids aggressive merging. |
| Aggressive | Noisy/fragmented subtitles | Merges more short subtitles and allows wider combined text. |
| Custom | Manual tuning | Selected automatically when you edit one of the preset-controlled values. |

Preset-controlled settings:

- Minimum Subtitle Duration
- Maximum Merge Gap
- Max Combined Characters
- Short Subtitle Max Chars
- Wrap Width

Additional settings:

- Backup Folder
- Detect suspicious long short subtitles
- Suspicious Duration
- Suspicious Short Max Chars

The **Rip Subtitles** tab has a simple **Post-process generated subtitles** checkbox for enabling or skipping automatic cleanup after Stable-TS.

## Timing Quality

The **Rip Subtitles** tab includes a **Timing Quality** preset:

- **Fast**: disables silence suppression and timestamp refinement.
- **Normal**: enables silence suppression and leaves timestamp refinement off.
- **Accurate**: enables silence suppression and timestamp refinement.

Use **Accurate** when a subtitle occasionally appears too early or timestamp boundaries look inconsistent. It may take longer, but it is usually a better first fix than changing to a larger model for timing-only issues.

## Suspicious Timing Diagnostics

The **Process Subtitles** tab includes a diagnostic option to detect suspicious long-duration short subtitles. This does not change subtitle timing. It only logs entries that look suspicious, for example a very short subtitle that remains on screen for several seconds.

Related settings:

- Detect suspicious long short subtitles
- Suspicious Duration
- Suspicious Short Max Chars

A future duration clamp/limit feature may be added later, but it is intentionally not enabled now because blind clamping can make early-start timestamp problems worse.

## Persistent Settings

Media Workshop saves user preferences to:

```text
~/.config/media-workshop/settings.json
```

Saved settings include icon style, timing quality, subtitle post-processing preset and values, window size, log visibility, and common rip-subtitle options. A default reference file is also included at:

```text
resources/default_settings.json
```

Use:

```text
View -> Restore Default Settings
```

to reset saved preferences.

## Icons

The application includes selectable icon styles from the top menu:

```text
View -> Icon Style
```

Available styles:

- **Color**: bundled high-contrast color SVG icons. This is the default.
- **Outline**: bundled monochrome outline SVG icons.
- **System Theme**: native Qt/KDE theme icons.

Bundled icons live under:

```text
resources/icons/color/
resources/icons/outline/
```

No third-party icon assets are bundled. The included SVGs are small project-local UI icons. The selected icon style is saved and restored automatically when the app starts.


## Single Instance

Media Workshop uses a local Qt single-instance guard so launching the application again will focus the existing window instead of opening a second copy.
