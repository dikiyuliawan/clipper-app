from app.models import SubtitleStyle, WordItem
from app.services.subtitle_ass import (
    escape_ass_text,
    format_ass_time,
    generate_ass_content,
    hex_to_ass_color,
)


def test_hex_to_ass_color():
    assert hex_to_ass_color("#FFFFFF", 1.0) == "&H00FFFFFF"
    assert hex_to_ass_color("#FACC15", 1.0) == "&H0015CCFA"
    assert hex_to_ass_color("#000000", 0.5) == "&H80000000"


def test_format_ass_time():
    assert format_ass_time(0.0) == "0:00:00.00"
    assert format_ass_time(65.432) == "0:01:05.43"
    assert format_ass_time(3661.999) == "1:01:02.00"


def test_escape_ass_text():
    assert escape_ass_text("hello {world}\\n") == r"hello \{world\}\\n"


def test_generate_ass_karaoke_events():
    words = [
        WordItem(word="Halo", start=0.0, end=0.4),
        WordItem(word="semua", start=0.4, end=0.8),
        WordItem(word="keren!", start=0.8, end=1.3),
        WordItem(word="Ayo", start=1.5, end=1.8),
        WordItem(word="mulai", start=1.8, end=2.2),
    ]
    style = SubtitleStyle(words_per_line=3, uppercase=True, highlight_color="#FACC15")
    ass = generate_ass_content(words, style)

    assert "PlayResX: 1080" in ass
    assert "PlayResY: 1920" in ass
    dialogues = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert len(dialogues) == 5
    # Active word is highlighted in BBGGRR = 15CCFA and uppercased
    assert r"{\c&H15CCFA&\fscx110\fscy110}HALO{\c&HFFFFFF&\fscx100\fscy100} SEMUA KEREN!" in dialogues[0]
    assert r"{\c&H15CCFA&\fscx110\fscy110}MULAI{\c&HFFFFFF&\fscx100\fscy100}" in dialogues[4]
