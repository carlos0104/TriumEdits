"""Text clips are drawn to transparent PNGs with Pillow, then overlaid like images.

This keeps wrapping, background boxes, alignment and rotation identical to an
image layer, and avoids escaping user text into an FFmpeg filter string.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from trium.project_format import TextClip

_FONT_DIRS = [Path("/usr/share/fonts/opentype/inter"), Path("/usr/share/fonts/truetype/inter")]
_FALLBACKS = [
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
]


class FontNotFound(RuntimeError):
    pass


@lru_cache
def font_path(bold: bool) -> Path:
    name = "Inter-Bold.otf" if bold else "Inter-Regular.otf"
    for directory in _FONT_DIRS:
        if (directory / name).is_file():
            return directory / name
    for fallback in _FALLBACKS:
        if fallback.is_file():
            return fallback
    raise FontNotFound("instale fonts-inter (ou fonts-dejavu-core) no servidor de render")


def _rgba(hex_color: str) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    alpha = int(h[6:8], 16) if len(h) == 8 else 255
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: float) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split(" ")
        current = ""
        for word in words:
            candidate = f"{current} {word}" if current else word
            if current and draw.textlength(candidate, font=font) > max_width:
                lines.append(current)
                current = word
            else:
                current = candidate
        lines.append(current)
    return lines


def render_text(clip: TextClip, canvas_width: int, output: Path, active: int | None = None) -> Path:
    """Draw the text block (90% of the canvas wide, like the editor preview).

    ``active`` is the index of the word drawn in the highlight colour (animated captions).
    """
    style = clip.style
    size = max(1, round(style.font_size))
    font = ImageFont.truetype(str(font_path(style.bold)), size)
    block_width = canvas_width * 0.9
    scratch = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = _wrap(scratch, clip.text, font, block_width)
    line_height = round(size * 1.2)
    pad_x = round(size * 0.3) if style.background else 0
    height = max(1, line_height * len(lines))
    image = Image.new("RGBA", (round(block_width), height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = _rgba(style.color)
    highlight = _rgba(style.highlight)
    stroke = max(1, round(size * 0.08)) if style.outline else 0
    word_index = 0
    for i, line in enumerate(lines):
        width = draw.textlength(line, font=font)
        if style.align == "left":
            x = pad_x
        elif style.align == "right":
            x = block_width - width - pad_x
        else:
            x = (block_width - width) / 2
        top = i * line_height
        if style.background and line:
            draw.rectangle(
                [x - pad_x, top + size * 0.05, x + width + pad_x, top + line_height - size * 0.05],
                fill=_rgba(style.background),
            )
        # Vertically centre the glyphs in the 1.2 line box, like CSS does.
        y = top + line_height / 2
        words = line.split(" ")
        if active is None:
            draw.text((x, y), line, font=font, fill=color, anchor="lm", stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
        else:
            space = draw.textlength(" ", font=font)
            for word in words:
                if word:
                    fill = highlight if word_index == active else color
                    draw.text((x, y), word, font=font, fill=fill, anchor="lm", stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
                    word_index += 1
                x += draw.textlength(word, font=font) + space
    image.save(output)
    return output
