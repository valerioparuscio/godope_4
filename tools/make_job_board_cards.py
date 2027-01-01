"""Builds the Job cards shown on the player boards: the same art with the Contact colours removed.

The full cards in ``frontend/src/assets/job/NN.png`` are flat-coloured rectangles (one Contact
colour, or two split by a diagonal) with a white frame and white lettering. On the player boards
(designer's request) only the frame and the lettering should stay, so the board's own colour shows
through.

Every pixel of a card is a mix of white and one flat colour, so its "whiteness" can be recovered
exactly, including the anti-aliased edges of the letters: ``pixel = a * white + (1 - a) * colour``.
The output keeps ``a`` as the alpha channel over pure white RGB, scaled down (the boards show the
cards at a fraction of their 2532 px width). Originals are never modified.

Usage (needs Pillow and numpy; neither is a backend dependency):

    python tools/make_job_board_cards.py

Output: ``frontend/src/assets/job/board/NN.png`` for every ``NN.png`` (the ``*_light.png`` variants
of the simplified ruleset are skipped). Re-run it when a card's art changes.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

JOB_DIR = Path(__file__).resolve().parent.parent / "frontend" / "src" / "assets" / "job"
OUT_DIR = JOB_DIR / "board"
OUT_WIDTH = 768
# A colour is a card's background if it covers at least this share of the pixels and is not white.
MIN_COLOUR_SHARE = 0.02
# Below this whiteness a pixel is treated as background (kills the faint line along a seam).
ALPHA_FLOOR = 0.12
# Squared colour distance above which a pixel fits none of the flat colours (a seam between two).
SEAM_RESIDUAL = 900.0
# The diagonal seam of a two-colour card leaves a hairline a couple of pixels wide, while the frame
# and the lettering are tens of pixels thick: an opening (erode, then dilate) keeps only the thick
# shapes, and whatever lies farther than PROTECT_PX from them is dropped.
OPENING_PX = 9
PROTECT_PX = 13


def background_colours(rgb: np.ndarray) -> list[np.ndarray]:
    keys = (rgb[..., 0].astype(np.int64) << 16) | (rgb[..., 1].astype(np.int64) << 8) | rgb[..., 2]
    values, counts = np.unique(keys, return_counts=True)
    colours = []
    for value, count in zip(values, counts, strict=True):
        colour = np.array([(value >> 16) & 255, (value >> 8) & 255, value & 255], dtype=np.float64)
        if count / keys.size >= MIN_COLOUR_SHARE and colour.min() < 240:
            colours.append(colour)
    return colours


def whiteness(rgb: np.ndarray) -> np.ndarray:
    pixels = rgb.astype(np.float64)
    best_alpha = np.zeros(pixels.shape[:2])
    best_residual = np.full(pixels.shape[:2], np.inf)
    for colour in background_colours(rgb):
        toward_white = 255.0 - colour
        alpha = np.clip(
            ((pixels - colour) * toward_white).sum(axis=-1) / (toward_white**2).sum(), 0.0, 1.0
        )
        fitted = colour + alpha[..., None] * toward_white
        residual = ((pixels - fitted) ** 2).sum(axis=-1)
        better = residual < best_residual
        best_alpha = np.where(better, alpha, best_alpha)
        best_residual = np.where(better, residual, best_residual)
    best_alpha[best_residual > SEAM_RESIDUAL] = 0.0
    best_alpha[best_alpha < ALPHA_FLOOR] = 0.0
    return best_alpha


def drop_hairlines(alpha: np.ndarray) -> np.ndarray:
    solid = Image.fromarray(((alpha > 0.5) * 255).astype(np.uint8))
    thick = solid.filter(ImageFilter.MinFilter(OPENING_PX)).filter(
        ImageFilter.MaxFilter(OPENING_PX)
    )
    keep = np.array(thick.filter(ImageFilter.MaxFilter(PROTECT_PX))) > 0
    return np.where(keep, alpha, 0.0)


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    for source in sorted(JOB_DIR.glob("*.png")):
        if source.stem.endswith("_light"):
            continue
        image = Image.open(source).convert("RGBA")
        backdrop = Image.new("RGBA", image.size, (255, 255, 255, 255))
        rgb = np.array(Image.alpha_composite(backdrop, image).convert("RGB"))
        alpha = (drop_hairlines(whiteness(rgb)) * 255.0).round().astype(np.uint8)
        out = np.dstack([np.full(alpha.shape + (3,), 255, dtype=np.uint8), alpha])
        height = round(image.height * OUT_WIDTH / image.width)
        result = Image.fromarray(out, "RGBA").resize((OUT_WIDTH, height), Image.Resampling.LANCZOS)
        result.save(OUT_DIR / source.name, optimize=True)
        print(f"{source.name} -> board/{source.name} ({OUT_WIDTH}x{height})")


if __name__ == "__main__":
    main()
