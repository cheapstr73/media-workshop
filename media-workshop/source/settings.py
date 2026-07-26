from dataclasses import dataclass
from pathlib import Path


APP_SETTINGS_VERSION = 7



@dataclass(frozen=True)
class StableTsDefaults:
    model: str = "medium"
    input_extension: str = "All"
    threads: int = 8
    concurrent_rips: int = 2
    threads_per_job: int = 8
    language: str = "en"
    output_format: str = "srt"
    word_level: bool = False
    suppress_silence: bool = True
    max_chars: int = 60
    max_words: int = 15
    regroup: bool = True
    skip_existing: bool = True
    timing_quality: str = "Normal"
    rip_subtitle_size_preset: str = "TV Shows"

    # Useful advanced options for stable-ts / Whisper.
    task: str = "transcribe"
    device: str = "cpu"
    fp16: bool = False
    verbose: bool = False
    refine: bool = False
    condition_on_previous_text: bool = False
    temperature: float = 0.0
    use_beam_search: bool = False
    beam_size: int = 5
    best_of: int = 5
    initial_prompt: str = ""

    # Post-processing options applied to newly generated SRT files.
    post_process_enabled: bool = True
    post_process_min_duration: float = 1.10
    post_process_max_gap: float = 0.75
    post_process_max_combined_chars: int = 90
    post_process_short_sub_max_chars: int = 25
    post_process_wrap_width: int = 42
    post_process_backup_dir: str = "sub_backups"
    post_process_detect_suspicious: bool = True
    post_process_suspicious_max_duration: float = 4.0
    post_process_suspicious_short_sub_max_chars: int = 25
    post_process_preset: str = "TV Shows"


DEFAULTS = StableTsDefaults()


MODELS = ["tiny", "base", "small", "medium", "large", "large-v2", "large-v3"]
OUTPUT_FORMATS = ["srt", "vtt", "ass", "json", "tsv", "txt"]
TASKS = ["transcribe", "translate"]
DEVICES = ["cpu", "cuda"]
INPUT_EXTENSIONS = ["All", "mkv", "mp4", "m4v", "ts", "avi", "mov", "webm"]
MEDIA_EXTENSIONS = {".mkv", ".mp4", ".m4v", ".ts", ".avi", ".mov", ".webm"}
TIMING_QUALITY_PRESETS = ["Fast", "Normal", "Accurate"]


RIP_SUBTITLE_SIZE_PRESETS = {
    "TV Shows": {
        "max_chars": 60,
        "max_words": 15,
    },
    "Movies": {
        "max_chars": 70,
        "max_words": 17,
    },
    "Conservative": {
        "max_chars": 50,
        "max_words": 12,
    },
    "Roomy": {
        "max_chars": 80,
        "max_words": 20,
    },
}
RIP_SUBTITLE_SIZE_PRESET_NAMES = ["TV Shows", "Movies", "Conservative", "Roomy", "Custom"]


POST_PROCESSING_PRESETS = {
    "TV Shows": {
        "post_process_min_duration": 1.10,
        "post_process_max_gap": 0.75,
        "post_process_max_combined_chars": 90,
        "post_process_short_sub_max_chars": 25,
        "post_process_wrap_width": 42,
    },
    "Movies": {
        "post_process_min_duration": 1.25,
        "post_process_max_gap": 0.60,
        "post_process_max_combined_chars": 100,
        "post_process_short_sub_max_chars": 30,
        "post_process_wrap_width": 45,
    },
    "Conservative": {
        "post_process_min_duration": 0.90,
        "post_process_max_gap": 0.50,
        "post_process_max_combined_chars": 80,
        "post_process_short_sub_max_chars": 20,
        "post_process_wrap_width": 40,
    },
    "Aggressive": {
        "post_process_min_duration": 1.50,
        "post_process_max_gap": 1.00,
        "post_process_max_combined_chars": 110,
        "post_process_short_sub_max_chars": 35,
        "post_process_wrap_width": 50,
    },
}
POST_PROCESSING_PRESET_NAMES = ["TV Shows", "Movies", "Conservative", "Aggressive", "Custom"]


def config_dir() -> Path:
    return Path.home() / ".config" / "media-workshop"


def settings_file_path() -> Path:
    return config_dir() / "settings.json"
