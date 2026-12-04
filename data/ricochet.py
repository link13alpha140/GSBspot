"""
Ricochet — Aim-and-break angle puzzle ("Aim and break blocks at clever angles").
Deterministic seeded level generator so every player in the room plays the exact same brick layout,
with angled bumpers & multi-HP blocks; fewest shots + fastest clear wins!
"""
from __future__ import annotations

import random
from dataclasses import dataclass

ARENA_W = 540
ARENA_H = 440


@dataclass(frozen=True)
class RicochetLevel:
    seed: int
    level_name: str
    par_shots: int
    balls_per_shot: int
    blocks: list[dict]   # {"id", "x", "y", "w", "h", "hp", "color"}
    bumpers: list[dict]  # {"x", "y", "r"} reflective circular pins


COLORS_BY_HP = {
    1: "#3b82f6",
    2: "#f59e0b",
    3: "#ef4444",
    4: "#8b5cf6",
}


def generate_ricochet_level(round_index: int = 0) -> RicochetLevel:
    seed = random.randint(10000, 9999999)
    rng = random.Random(seed)

    cols = 7
    margin_x = 34
    gap = 8
    block_w = int((ARENA_W - 2 * margin_x - (cols - 1) * gap) / cols)
    block_h = 26

    # Pick a geometric pattern so levels feel crafted and fun to bounce into!
    pattern = rng.choice(["arch", "diamond", "fortress", "corridor", "chevron"])
    blocks: list[dict] = []
    bid = 1

    for row in range(4):
        for col in range(cols):
            keep = False
            if pattern == "arch":
                keep = row == 0 or col in (0, 1, 5, 6) or (row == 1 and col in (2, 4))
            elif pattern == "diamond":
                dist = abs(col - 3) + abs(row - 1.5)
                keep = dist <= 2.6
            elif pattern == "fortress":
                keep = (row in (0, 2) and col % 2 == 0) or (row in (1, 3) and col in (1, 3, 5))
            elif pattern == "corridor":
                keep = col != 3 or row == 0
            else:  # chevron
                keep = abs(col - 3) == row or (row == 0 and col in (1, 3, 5)) or (row == 1 and col in (0, 6))

            if keep and rng.random() > 0.12:
                hp = rng.choices([1, 2, 3], weights=[45, 38, 17])[0]
                x = margin_x + col * (block_w + gap)
                y = 40 + row * (block_h + gap)
                blocks.append({
                    "id": bid,
                    "x": x,
                    "y": y,
                    "w": block_w,
                    "h": block_h,
                    "hp": hp,
                    "color": COLORS_BY_HP[hp],
                })
                bid += 1

    # Ensure reasonable block count (10..18)
    if len(blocks) < 9:
        for col in range(cols):
            x = margin_x + col * (block_w + gap)
            blocks.append({"id": bid, "x": x, "y": 40, "w": block_w, "h": block_h, "hp": 2, "color": COLORS_BY_HP[2]})
            bid += 1

    # Add 2 or 3 circular reflective bumpers in mid-arena for trick shots
    bumper_count = rng.choice([2, 3])
    bumpers: list[dict] = []
    if bumper_count == 2:
        bumpers = [
            {"x": int(ARENA_W * 0.28), "y": int(ARENA_H * 0.57), "r": 14},
            {"x": int(ARENA_W * 0.72), "y": int(ARENA_H * 0.57), "r": 14},
        ]
    else:
        bumpers = [
            {"x": int(ARENA_W * 0.22), "y": int(ARENA_H * 0.56), "r": 12},
            {"x": int(ARENA_W * 0.50), "y": int(ARENA_H * 0.64), "r": 15},
            {"x": int(ARENA_W * 0.78), "y": int(ARENA_H * 0.56), "r": 12},
        ]

    total_hp = sum(b["hp"] for b in blocks)
    balls_per_shot = 6
    par_shots = max(2, min(6, int(round(total_hp / 8.5))))

    names = {
        "arch": "Arche",
        "diamond": "Diamant",
        "fortress": "Forteresse",
        "corridor": "Couloir",
        "chevron": "Chevron",
    }
    return RicochetLevel(
        seed=seed,
        level_name=f"{names[pattern]} #{(round_index % 99) + 1}",
        par_shots=par_shots,
        balls_per_shot=balls_per_shot,
        blocks=blocks,
        bumpers=bumpers,
    )


def score_ricochet_clear(shots_used: int, par_shots: int, elapsed_ms: int) -> int:
    """Fewer shots = much higher score, plus speed bonus."""
    diff = shots_used - par_shots
    if diff <= 0:
        base = 1000 + abs(diff) * 120
    else:
        base = max(250, 1000 - diff * 140)
    speed_bonus = max(0, 250 - int(elapsed_ms / 240))
    return base + speed_bonus
