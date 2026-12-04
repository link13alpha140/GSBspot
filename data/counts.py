"""
Countspot — Visual estimation challenge ("One cup. One guess.").
Deterministic seeded packing so every player in the room sees the exact same jar/cup
with the exact same count of items, and gets 1 single guess!
"""
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class CountRound:
    seed: int
    theme_key: str
    theme_label: str
    item_label: str
    target_count: int
    palette: list[str]
    shape: str  # "orb" | "gem" | "candy" | "star" | "coin"


COUNT_THEMES = [
    ("marbles", "Bocal de billes", "billes", "orb", ["#3b82f6", "#06b6d4", "#60a5fa", "#1d4ed8", "#93c5fd"]),
    ("candies", "Pot de bonbons", "bonbons", "candy", ["#ef4444", "#f59e0b", "#10b981", "#ec4899", "#8b5cf6"]),
    ("coins", "Coffre de pièces d'or", "pièces", "coin", ["#f59e0b", "#fbbf24", "#d97706", "#fde047"]),
    ("gems", "Coupe de cristaux", "cristaux", "gem", ["#8b5cf6", "#ec4899", "#06b6d4", "#10b981"]),
    ("stars", "Bocal d'étoiles", "étoiles", "star", ["#facc15", "#fde047", "#f59e0b", "#fef08a"]),
]


def generate_count_round() -> CountRound:
    seed = random.randint(10000, 9999999)
    theme_key, theme_label, item_label, shape, palette = random.choice(COUNT_THEMES)
    # Varied sweet spot: tricky enough not to count easily in 5s, fair enough to estimate!
    target_count = random.randint(42, 240)
    return CountRound(
        seed=seed,
        theme_key=theme_key,
        theme_label=theme_label,
        item_label=item_label,
        target_count=target_count,
        palette=palette,
        shape=shape,
    )


def score_count_guess(target: int, guess: int) -> tuple[int, float, int]:
    """Returns (diff, error_pct, score 0..1000)."""
    diff = abs(target - guess)
    if target <= 0:
        return diff, 100.0, 0
    err_pct = (diff / target) * 100.0
    if diff == 0:
        return 0, 0.0, 1000
    score = max(0, int(round(1000.0 * max(0.0, 1.0 - (err_pct / 55.0)) ** 1.25)))
    return diff, round(err_pct, 1), score
