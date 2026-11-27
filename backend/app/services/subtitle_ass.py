from __future__ import annotations

from app.models import SubtitleStyle, WordItem
from app.services.transcriber import group_words_to_segments


PLAY_RES_X = 1080
PLAY_RES_Y = 1920


def hex_to_ass_color(hex_color: str, opacity: float = 1.0) -> str:
    """Convert #RRGGBB and opacity (0.0 transparent .. 1.0 opaque) to ASS &HAABBGGRR."""
    clean = hex_color.strip().lstrip("#")
    if len(clean) != 6:
        clean = "FFFFFF"
    r = clean[0:2].upper()
    g = clean[2:4].upper()
    b = clean[4:6].upper()
    clamped = max(0.0, min(1.0, float(opacity)))
    alpha = int(round((1.0 - clamped) * 255))
    return f"&H{alpha:02X}{b}{g}{r}"


def format_ass_time(seconds: float) -> str:
    total_cs = max(0, int(round(float(seconds) * 100)))
    hours = total_cs // 360000
    rem = total_cs % 360000
    minutes = rem // 6000
    rem = rem % 6000
    secs = rem // 100
    cs = rem % 100
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def escape_ass_text(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\n", " ")
        .strip()
    )


def generate_ass_content(words: list[WordItem], style: SubtitleStyle) -> str:
    primary_ass = hex_to_ass_color(style.primary_color, 1.0)
    highlight_ass = hex_to_ass_color(style.highlight_color, 1.0)
    outline_ass = hex_to_ass_color(style.outline_color, 1.0)

    if style.background_box:
        border_style = 3
        back_ass = hex_to_ass_color(style.background_color, style.background_opacity)
        outline_for_style = max(6.0, style.outline_width)
        shadow_for_style = 0.0
    else:
        border_style = 1
        back_ass = hex_to_ass_color("#000000", 0.55)
        outline_for_style = style.outline_width
        shadow_for_style = style.shadow_depth

    margin_v = int(round((1.0 - style.position_y) * PLAY_RES_Y))
    margin_v = max(80, min(PLAY_RES_Y - 140, margin_v))

    header = "\n".join(
        [
            "[Script Info]",
            "Title: Clipper App Subtitles",
            "ScriptType: v4.00+",
            f"PlayResX: {PLAY_RES_X}",
            f"PlayResY: {PLAY_RES_Y}",
            "ScaledBorderAndShadow: yes",
            "WrapStyle: 2",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding",
            (
                f"Style: Default,{style.font_family},{style.font_size},{primary_ass},{highlight_ass},"
                f"{outline_ass},{back_ass},-1,0,0,0,100,100,0,0,{border_style},"
                f"{outline_for_style:.1f},{shadow_for_style:.1f},2,64,64,{margin_v},1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    if not words:
        return header + "\n"

    segments = group_words_to_segments(words, words_per_line=style.words_per_line)
    events: list[str] = []

    highlight_color_tag = hex_to_ass_color(style.highlight_color, 1.0)[4:]  # BBGGRR
    primary_color_tag = hex_to_ass_color(style.primary_color, 1.0)[4:]  # BBGGRR

    for seg in segments:
        seg_words = seg.words
        if not seg_words:
            continue

        for active_idx, active_word in enumerate(seg_words):
            evt_start = active_word.start
            if active_idx + 1 < len(seg_words):
                evt_end = max(active_word.end, seg_words[active_idx + 1].start)
            else:
                evt_end = max(active_word.end, seg.end)

            if evt_end <= evt_start + 0.01:
                evt_end = evt_start + 0.08

            rendered_tokens: list[str] = []
            for idx, w in enumerate(seg_words):
                raw_text = w.word.upper() if style.uppercase else w.word
                safe_text = escape_ass_text(raw_text)
                if not safe_text:
                    continue
                if idx == active_idx:
                    if style.pop_animation:
                        token = (
                            f"{{\\c&H{highlight_color_tag}&\\fscx110\\fscy110}}"
                            f"{safe_text}"
                            f"{{\\c&H{primary_color_tag}&\\fscx100\\fscy100}}"
                        )
                    else:
                        token = f"{{\\c&H{highlight_color_tag}&}}{safe_text}{{\\c&H{primary_color_tag}&}}"
                else:
                    token = safe_text
                rendered_tokens.append(token)

            line_text = " ".join(rendered_tokens)
            events.append(
                f"Dialogue: 0,{format_ass_time(evt_start)},{format_ass_time(evt_end)},Default,,0,0,0,,{line_text}"
            )

    return header + "\n" + "\n".join(events) + "\n"
