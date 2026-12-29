#!/usr/bin/env python3
"""Render the Estate Docker Services logo set (header logo, app icon, favicons).

Palette matches the generated page (docker-services.html CSS variables).
    python3 scripts/make_logos.py [outdir]
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

BG0, BG1 = (14, 22, 32), (11, 15, 20)
PANEL, LINE = (18, 25, 35), (30, 41, 55)
TX, DIM = (219, 228, 238), (139, 155, 176)
ACC, OK, AUTH, PROTO = (76, 194, 255), (61, 220, 151), (255, 200, 97), (126, 166, 201)

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def vgrad(size, top, bottom):
    w, h = size
    img = Image.new("RGB", size, top)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return img


def icon(size=512, radius_ratio=0.22, tiles=2, dot_ratio=0.13):
    """Rounded-square app icon: a 2x2 grid of service tiles with status dots."""
    ss = 4  # supersample for crisp edges
    S = size * ss
    img = vgrad((S, S), BG0, BG1).convert("RGBA")
    d = ImageDraw.Draw(img)
    r = int(S * radius_ratio)
    # border
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=r, outline=LINE, width=max(1, S // 128))
    # 2x2 tiles
    pad = int(S * 0.16)
    gap = int(S * 0.07)
    tw = (S - 2 * pad - gap * (tiles - 1)) // tiles
    colors = [OK, ACC, AUTH, PROTO]
    tr = int(tw * 0.16)
    for i in range(tiles):
        for j in range(tiles):
            x0 = pad + j * (tw + gap)
            y0 = pad + i * (tw + gap)
            d.rounded_rectangle([x0, y0, x0 + tw, y0 + tw], radius=tr, fill=PANEL, outline=LINE,
                                width=max(1, S // 220))
            # status dot bottom-left
            dr = int(tw * dot_ratio)
            cx = x0 + int(tw * 0.26)
            cy = y0 + int(tw * 0.74)
            d.ellipse([cx - dr, cy - dr, cx + dr, cy + dr], fill=colors[(i * tiles + j) % len(colors)])
            # "container bar" top-right
            bw, bh = int(tw * 0.34), int(tw * 0.09)
            bx0 = x0 + int(tw * 0.44)
            by0 = y0 + int(tw * 0.24)
            d.rounded_rectangle([bx0, by0, bx0 + bw, by0 + bh], radius=bh // 2, fill=LINE)
            by1 = by0 + int(tw * 0.18)
            d.rounded_rectangle([bx0, by1, bx0 + int(bw * 0.7), by1 + bh], radius=bh // 2, fill=LINE)
    return img.resize((size, size), Image.LANCZOS)


def _fit(draw, text, path, max_w, max_size):
    size = max_size
    while size > 8:
        f = ImageFont.truetype(path, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return ImageFont.truetype(path, 8)


def logo(width=1200, height=280):
    """Header wordmark: icon + ESTATE DOCKER SERVICES + subtitle, fitted to width."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    isz = int(height * 0.80)
    ic = icon(isz)
    iy = (height - isz) // 2
    img.alpha_composite(ic, (int(height * 0.14), iy))
    x = int(height * 0.14) + isz + int(height * 0.16)
    max_w = width - x - int(height * 0.10)
    title = "ESTATE DOCKER SERVICES"
    f1 = _fit(d, title, FONT_BOLD, max_w, int(height * 0.34))
    sub = "FLEET CENSUS  \u00b7  LIVE HTTP PROBES  \u00b7  TAILSCALE INDEX"
    f2 = _fit(d, sub, FONT_REG, max_w, int(height * 0.115))
    h1 = d.textbbox((0, 0), title, font=f1)[3]
    h2 = d.textbbox((0, 0), sub, font=f2)[3]
    gap = int(height * 0.07)
    top = (height - (h1 + gap + h2)) // 2
    # two-tone title: ESTATE DOCKER in TX, SERVICES in ACC
    part1, part2 = "ESTATE DOCKER", " SERVICES"
    d.text((x, top), part1, font=f1, fill=TX)
    w1 = d.textlength(part1, font=f1)
    d.text((x + w1, top), part2, font=f1, fill=ACC)
    d.text((x, top + h1 + gap), sub, font=f2, fill=DIM)
    return img


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets")
    os.makedirs(out, exist_ok=True)
    ic = icon(512)
    ic.save(os.path.join(out, "icon.png"))
    ic.resize((180, 180), Image.LANCZOS).save(os.path.join(out, "apple-touch-icon.png"))
    ic.resize((64, 64), Image.LANCZOS).save(os.path.join(out, "favicon.png"))
    ic.save(os.path.join(out, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
    logo().save(os.path.join(out, "logo.png"))
    for f in sorted(os.listdir(out)):
        p = os.path.join(out, f)
        print(f"{f:24} {os.path.getsize(p):8d} bytes")


if __name__ == "__main__":
    main()
