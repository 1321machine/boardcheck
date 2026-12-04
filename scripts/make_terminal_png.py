"""把一段终端文本渲染成深色主题 PNG（用于 README / 文档配图）。

    python scripts/make_terminal_png.py <输入文本> <输出.png>

中文字体优先用微软雅黑，找不到时退回 PIL 默认字体（英文仍可读）。
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
]

BG = (13, 17, 23)
FG = (201, 209, 217)
ACCENT = (88, 166, 255)
DIM = (139, 148, 158)


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def main() -> int:
    if len(sys.argv) < 3:
        print("用法: make_terminal_png.py <输入文本> <输出.png>", file=sys.stderr)
        return 2
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    text = src.read_text(encoding="utf-8")
    lines = text.splitlines()

    font = load_font(20)
    small = load_font(17)
    pad_x, pad_y = 28, 44
    line_h = 28

    tmp = Image.new("RGB", (10, 10))
    draw = ImageDraw.Draw(tmp)
    width = max((draw.textlength(line, font=font) for line in lines), default=400)
    width = int(min(max(width + pad_x * 2, 720), 1600))
    height = pad_y + line_h * max(len(lines), 1) + pad_y

    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)

    # 标题栏
    d.rounded_rectangle([16, 12, 40, 32], radius=6, fill=(248, 81, 73))
    d.rounded_rectangle([50, 12, 74, 32], radius=6, fill=(210, 168, 25))
    d.rounded_rectangle([84, 12, 108, 32], radius=6, fill=(63, 185, 80))
    d.text((width - 240, 12), "boardcheck — demo", font=small, fill=DIM)

    y = pad_y
    for line in lines:
        color = FG
        if line.startswith("=") or line.startswith("②") or line.startswith("④") or line.startswith("⑤"):
            color = ACCENT
        elif line.strip().startswith("[warn]"):
            color = (210, 168, 25)
        elif "演示通过" in line:
            color = (63, 185, 80)
        d.text((pad_x, y), line, font=font, fill=color)
        y += line_h

    dst.parent.mkdir(parents=True, exist_ok=True)
    img.save(dst)
    print(f"saved {dst} ({width}x{height})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())