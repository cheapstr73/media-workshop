import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


time_re = re.compile(r"(\d\d):(\d\d):(\d\d),(\d\d\d)")

SHORT_SINGLE_LINE_THRESHOLD = 30


@dataclass(frozen=True)
class PostProcessingOptions:
    enabled: bool = True
    min_duration: float = 1.10
    max_gap: float = 0.75
    max_combined_chars: int = 90
    short_sub_max_chars: int = 25
    wrap_width: int = 42
    backup_dir: str = "sub_backups"
    detect_suspicious: bool = True
    suspicious_max_duration: float = 4.0
    suspicious_short_sub_max_chars: int = 25


@dataclass(frozen=True)
class PostProcessingResult:
    input_path: Path
    backup_path: Optional[Path]
    original_count: int
    cleaned_count: int
    merged_count: int
    wrapped_count: int
    suspicious_count: int = 0
    suspicious_examples: tuple[str, ...] = ()


def to_seconds(t: str) -> float:
    match = time_re.match(t)
    if not match:
        raise ValueError(f"Invalid SRT timestamp: {t}")
    h, m, s, ms = map(int, match.groups())
    return h * 3600 + m * 60 + s + ms / 1000


def to_srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    h = ms // 3600000
    ms %= 3600000
    m = ms // 60000
    ms %= 60000
    s = ms // 1000
    ms %= 1000
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def clean_text(text: str) -> str:
    text = re.sub(r"</?font[^>]*>", "", text)
    text = re.sub(r"\s+", " ", text.replace("\n", " ")).strip()
    return text


def parse_srt(text: str) -> list[dict]:
    blocks = re.split(r"\n\s*\n", text.strip())
    subs = []

    for block in blocks:
        lines = block.strip().splitlines()
        if len(lines) < 3 or "-->" not in lines[1]:
            continue

        start, end = [x.strip() for x in lines[1].split("-->", 1)]
        subs.append({
            "start": to_seconds(start),
            "end": to_seconds(end),
            "text": "\n".join(lines[2:]).strip(),
        })

    return subs


def protect_abbreviations(text: str) -> str:
    protected = {
        "Mr.": "Mr<DOT>", "Mrs.": "Mrs<DOT>", "Ms.": "Ms<DOT>", "Dr.": "Dr<DOT>",
        "Prof.": "Prof<DOT>", "Rev.": "Rev<DOT>", "Jr.": "Jr<DOT>", "Sr.": "Sr<DOT>",
        "St.": "St<DOT>", "Mt.": "Mt<DOT>", "Capt.": "Capt<DOT>", "Lt.": "Lt<DOT>",
        "Col.": "Col<DOT>", "Gen.": "Gen<DOT>", "Sgt.": "Sgt<DOT>", "No.": "No<DOT>",
        "vs.": "vs<DOT>", "etc.": "etc<DOT>",
        "a.m.": "a<DOT>m<DOT>", "p.m.": "p<DOT>m<DOT>",
        "A.M.": "A<DOT>M<DOT>", "P.M.": "P<DOT>M<DOT>",
        "L.A.": "L<DOT>A<DOT>", "U.S.": "U<DOT>S<DOT>",
        "F.B.I.": "F<DOT>B<DOT>I<DOT>", "C.I.A.": "C<DOT>I<DOT>A<DOT>",
    }

    for original, replacement in protected.items():
        text = text.replace(original, replacement)

    return re.sub(r"\b([A-Z])\.", r"\1<DOT>", text)


def restore_abbreviations(text: str) -> str:
    return text.replace("<DOT>", ".")


def sentence_count(text: str) -> int:
    protected = protect_abbreviations(text)
    parts = re.findall(r'[^.!?]+[.!?]+(?:["\']?)', protected)
    return len(parts)


def ends_with_protected_abbreviation(text: str) -> bool:
    protected_endings = [
        "Mr<DOT>", "Mrs<DOT>", "Ms<DOT>", "Dr<DOT>", "Prof<DOT>", "Rev<DOT>",
        "Jr<DOT>", "Sr<DOT>", "St<DOT>", "Mt<DOT>", "Capt<DOT>", "Lt<DOT>",
        "Col<DOT>", "Gen<DOT>", "Sgt<DOT>", "No<DOT>",
    ]
    return any(text.strip().endswith(abbr) for abbr in protected_endings)


def split_two_sentences(text: str, wrap_width: int) -> Optional[str]:
    protected = protect_abbreviations(text)
    parts = re.findall(r'[^.!?]+[.!?]+(?:["\']?)', protected)

    if len(parts) != 2:
        return None

    first = restore_abbreviations(parts[0].strip())
    second = restore_abbreviations(parts[1].strip())

    if len(first) <= wrap_width and len(second) <= wrap_width:
        return first + "\n" + second

    return None


def balanced_two_line_wrap(text: str, wrap_width: int) -> str:
    protected = protect_abbreviations(text)
    words = protected.split()

    best_split = None
    best_score = None

    for i in range(1, len(words)):
        line1 = " ".join(words[:i])
        line2 = " ".join(words[i:])

        if ends_with_protected_abbreviation(line1):
            continue

        line1_len = len(restore_abbreviations(line1))
        line2_len = len(restore_abbreviations(line2))

        if line1_len > wrap_width or line2_len > wrap_width:
            continue

        score = abs(line1_len - line2_len)
        if best_score is None or score < best_score:
            best_score = score
            best_split = (line1, line2)

    if best_split:
        return restore_abbreviations(best_split[0]) + "\n" + restore_abbreviations(best_split[1])

    return restore_abbreviations(protected)


def wrap_text(text: str, options: PostProcessingOptions) -> tuple[str, bool]:
    text = clean_text(text)

    # Short subtitles read better as one line. This prevents awkward breaks like:
    # "I'll get\na divorce." or "At least\n$25,000."
    if len(text) <= SHORT_SINGLE_LINE_THRESHOLD:
        return text, False

    sentence_split = split_two_sentences(text, options.wrap_width)
    if sentence_split:
        return sentence_split, "\n" in sentence_split

    if len(text) <= options.wrap_width:
        return text, False

    wrapped = balanced_two_line_wrap(text, options.wrap_width)
    return wrapped, wrapped != text


def line_count_after_wrap(text: str, options: PostProcessingOptions) -> int:
    return len(wrap_text(text, options)[0].splitlines())


def should_merge(cur: dict, nxt: dict, options: PostProcessingOptions) -> bool:
    cur_text = clean_text(cur["text"])
    nxt_text = clean_text(nxt["text"])

    duration = cur["end"] - cur["start"]
    gap = nxt["start"] - cur["end"]
    combined_text = f"{cur_text} {nxt_text}".strip()

    if duration >= options.min_duration:
        return False
    if gap < 0 or gap > options.max_gap:
        return False
    if len(combined_text) > options.max_combined_chars:
        return False
    if len(cur_text) > options.short_sub_max_chars:
        return False
    if len(nxt_text) > options.short_sub_max_chars:
        return False
    if sentence_count(combined_text) > 2:
        return False
    if line_count_after_wrap(combined_text, options) > 2:
        return False
    return True


def enforce_min_duration(subs: list[dict], options: PostProcessingOptions) -> None:
    """
    Extend very short subtitles so they remain readable.

    This prevents quick flashes like:
        00:02:07,080 --> 00:02:07,220
        Fine.

    The subtitle is extended up to options.min_duration, but it will not
    overlap the next subtitle. A small 0.05 second gap is preserved when
    possible.
    """
    for i, sub in enumerate(subs):
        duration = sub["end"] - sub["start"]

        if duration >= options.min_duration:
            continue

        desired_end = sub["start"] + options.min_duration

        if i + 1 < len(subs):
            next_start = subs[i + 1]["start"]
            desired_end = min(desired_end, max(sub["end"], next_start - 0.05))

        sub["end"] = desired_end


def cleanup(subs: list[dict], options: PostProcessingOptions) -> tuple[list[dict], int, int]:
    cleaned = []
    i = 0
    merged_count = 0
    wrapped_count = 0

    while i < len(subs):
        cur = subs[i].copy()
        cur["text"] = clean_text(cur["text"])

        if i + 1 < len(subs):
            nxt = subs[i + 1].copy()
            nxt["text"] = clean_text(nxt["text"])

            if should_merge(cur, nxt, options):
                cur["end"] = nxt["end"]
                cur["text"], wrapped = wrap_text(f"{cur['text']} {nxt['text']}", options)
                cleaned.append(cur)
                merged_count += 1
                if wrapped:
                    wrapped_count += 1
                i += 2
                continue

        cur["text"], wrapped = wrap_text(cur["text"], options)
        if wrapped:
            wrapped_count += 1
        cleaned.append(cur)
        i += 1

    # Ensure very short subtitles stay visible long enough to read.
    enforce_min_duration(cleaned, options)

    return cleaned, merged_count, wrapped_count


def find_suspicious_subtitles(subs: list[dict], options: PostProcessingOptions) -> tuple[int, tuple[str, ...]]:
    if not options.detect_suspicious:
        return 0, ()

    examples: list[str] = []
    count = 0
    for sub in subs:
        duration = sub["end"] - sub["start"]
        text = clean_text(sub["text"])
        one_line_text = text.replace("\n", " ")
        if duration >= options.suspicious_max_duration and len(one_line_text) <= options.suspicious_short_sub_max_chars:
            count += 1
            if len(examples) < 10:
                examples.append(
                    f"{to_srt_time(sub['start'])} --> {to_srt_time(sub['end'])} | "
                    f"{duration:.1f}s | {one_line_text}"
                )

    return count, tuple(examples)


def write_srt(subs: list[dict]) -> str:
    output = []
    for idx, sub in enumerate(subs, start=1):
        output.append(str(idx))
        output.append(f"{to_srt_time(sub['start'])} --> {to_srt_time(sub['end'])}")
        output.append(sub["text"])
        output.append("")
    return "\n".join(output)


def post_process_srt(input_path: Path, options: PostProcessingOptions) -> PostProcessingResult:
    input_path = Path(input_path)
    backup_dir = input_path.parent / options.backup_dir
    backup_dir.mkdir(exist_ok=True)
    backup_path = backup_dir / input_path.name

    text = input_path.read_text(encoding="utf-8", errors="replace")
    subs = parse_srt(text)
    cleaned, merged_count, wrapped_count = cleanup(subs, options)
    suspicious_count, suspicious_examples = find_suspicious_subtitles(cleaned, options)

    if backup_path.exists():
        backup_path.unlink()

    input_path.rename(backup_path)
    input_path.write_text(write_srt(cleaned), encoding="utf-8")

    return PostProcessingResult(
        input_path=input_path,
        backup_path=backup_path,
        original_count=len(subs),
        cleaned_count=len(cleaned),
        merged_count=merged_count,
        wrapped_count=wrapped_count,
        suspicious_count=suspicious_count,
        suspicious_examples=suspicious_examples,
    )
