"""
Colorspot — Match a target color from memory (or perceptual color challenge).
Uses CIELAB perceptual color distance (Delta-E) for accurate 0..1000 scoring!
"""
from __future__ import annotations

import colorsys
import math
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class ColorChallenge:
    name: str
    hex_code: str
    r: int
    g: int
    b: int
    preview_sec: float = 4.0


NAMED_COLORS: list[tuple[str, str]] = [
    ("Bleu Klein", "#002FA7"),
    ("Rouge Vermillon", "#E34234"),
    ("Vert Émeraude", "#009B77"),
    ("Jaune Safran", "#F4C430"),
    ("Corail Tropical", "#FF6F61"),
    ("Turquoise Lagon", "#1ABC9C"),
    ("Violet Améthyste", "#9966CC"),
    ("Rose Framboise", "#D81B60"),
    ("Orange Mandarine", "#F28500"),
    ("Bleu Glacier", "#74B9FF"),
    ("Vert Menthe", "#3EB489"),
    ("Bordeaux Velours", "#7B1E3A"),
    ("Ocre Doré", "#CC7722"),
    ("Lavande Douce", "#B57EDC"),
    ("Bleu Pétrole", "#0E4D64"),
    ("Vert Olive", "#708238"),
    ("Saumon Pastel", "#FA8072"),
    ("Indigo Nuit", "#3F51B5"),
    ("Cyan Électrique", "#00BCD4"),
    ("Magenta Néon", "#E040FB"),
    ("Vert Citron", "#9ACD32"),
    ("Terre de Sienne", "#A0522D"),
    ("Bleu Cobalt", "#0047AB"),
    ("Rose Poudré", "#E8A0BF"),
    ("Jaune Moutarde", "#D4A017"),
    ("Vert Sapin", "#0B5345"),
    ("Prune Sombre", "#5B2C6F"),
    ("Pêche d'Été", "#FFAD87"),
    ("Bleu Azur", "#007FFF"),
    ("Rouge Cerise", "#C21807"),
    ("Vert Pistache", "#93C572"),
    ("Or Impérial", "#D4AF37"),
    ("Gris Ardoise", "#4A607A"),
    ("Aubergine", "#4A235A"),
    ("Cuivre Brûlé", "#B87333"),
    ("Aigue-Marine", "#45B8AC"),
]


def hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.strip().lstrip("#")
    if len(h) != 6:
        return (128, 128, 128)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return (128, 128, 128)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def _rgb_to_lab(r: int, g: int, b: int) -> tuple[float, float, float]:
    def linearize(c: float) -> float:
        c = c / 255.0
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92

    rl, gl, bl = linearize(r), linearize(g), linearize(b)
    x = (rl * 0.4124564 + gl * 0.3575761 + bl * 0.1804375) / 0.95047
    y = (rl * 0.2126729 + gl * 0.7151522 + bl * 0.0721750) / 1.00000
    z = (rl * 0.0193339 + gl * 0.1191920 + bl * 0.9503041) / 1.08883

    def f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t) + (16.0 / 116.0)

    fx, fy, fz = f(x), f(y), f(z)
    L = (116.0 * fy) - 16.0
    a = 500.0 * (fx - fy)
    b_val = 200.0 * (fy - fz)
    return (L, a, b_val)


def evaluate_color_match(target_rgb: tuple[int, int, int], guess_rgb: tuple[int, int, int]) -> tuple[float, int]:
    """Returns (accuracy_pct 0..100, score 0..1000) based on perceptual CIELAB distance."""
    l1, a1, b1 = _rgb_to_lab(*target_rgb)
    l2, a2, b2 = _rgb_to_lab(*guess_rgb)
    delta_e = math.sqrt((l1 - l2) ** 2 + (a1 - a2) ** 2 + (b1 - b2) ** 2)
    # Delta-E <= 2 is practically indistinguishable; Delta-E >= 75 is completely different
    accuracy = max(0.0, min(100.0, 100.0 * math.exp(-((delta_e / 34.0) ** 1.35))))
    score = int(round(accuracy * 10.0))
    return round(accuracy, 1), score


def pick_random_color(round_index: int = 0) -> ColorChallenge:
    # Alternate curated named colors and rich procedural colors so you never run out
    if round_index % 2 == 0 and random.random() < 0.7:
        name, hex_code = random.choice(NAMED_COLORS)
        r, g, b = hex_to_rgb(hex_code)
    else:
        h = random.random()
        s = random.uniform(0.32, 0.92)
        l = random.uniform(0.24, 0.72)
        rf, gf, bf = colorsys.hls_to_rgb(h, l, s)
        r, g, b = int(round(rf * 255)), int(round(gf * 255)), int(round(bf * 255))
        hex_code = rgb_to_hex(r, g, b)
        name = f"Teinte mystère #{(round_index % 99) + 1}"
    return ColorChallenge(name=name, hex_code=hex_code, r=r, g=g, b=b, preview_sec=4.0)
