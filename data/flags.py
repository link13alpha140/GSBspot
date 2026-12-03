"""
Flagspot (Flagments-inspired) — 194 sovereign flags catalog, tolerant FR/EN matcher,
and server-side Pillow scratch-off / circular-peek renderer with exact union revealed %.
"""
from __future__ import annotations

import io
import json
import pathlib
import random
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageOps

from data.borders import normalize_text

DATA_DIR = pathlib.Path(__file__).resolve().parent
FLAGS_JSON = DATA_DIR / "flags.json"
FLAGS_DIR = DATA_DIR / "flags"

CANVAS_W = 640
CANVAS_H = 400

FLAG_DIFFICULTY_ORDER = ["easy", "medium", "hard"]
FLAG_DIFFICULTY_LABELS = {
    "easy": "Facile",
    "medium": "Moyen",
    "hard": "Difficile",
}

# Progressively growing peek radii (px on 640x400 canvas) until the entire flag is uncovered
PEEK_RADII_PX = [24, 32, 42, 54, 68, 86, 110, 142, 186, 245, 330, 480]
MAX_ATTEMPTS = 5


@dataclass(frozen=True)
class FlagCountry:
    code: str
    name_fr: str
    name_en: str
    aliases: list[str]
    region: str
    capital: str
    difficulty: str


def peek_radius_for_index(peek_index: int) -> int:
    """peek_index is 0-based (0 = 1st peek, 1 = 2nd peek, ...)."""
    clamped = max(0, min(peek_index, len(PEEK_RADII_PX) - 1))
    return PEEK_RADII_PX[clamped]


def compute_flag_score(peeks_count: int, revealed_pct: float, wrong_attempts: int) -> int:
    """
    Max 1000 pts. First peek is free (~0.7% area).
    Uncovering more area smoothly reduces the score down to 250 pts at 100% revealed,
    and each wrong guess costs -100 pts (floor 50 pts if solved).
    """
    if peeks_count <= 1:
        reveal_penalty = 0
    else:
        extra_pct = max(0.0, revealed_pct - 0.85)
        reveal_penalty = min(750, int(round((extra_pct ** 0.82) * 14.5)))
    error_penalty = max(0, wrong_attempts) * 100
    return max(50, 1000 - reveal_penalty - error_penalty)


class FlagCatalog:
    def __init__(self) -> None:
        self.flags: list[FlagCountry] = []
        self.by_code: dict[str, FlagCountry] = {}
        self.by_difficulty: dict[str, list[FlagCountry]] = {d: [] for d in FLAG_DIFFICULTY_ORDER}
        self._name_index: dict[str, str] = {}
        self._flag_img_cache: dict[str, Image.Image] = {}
        self._cover_img: Image.Image = self._build_scratch_cover()
        self.reload()

    def _build_scratch_cover(self) -> Image.Image:
        img = Image.new("RGB", (CANVAS_W, CANVAS_H), (22, 26, 36))
        draw = ImageDraw.Draw(img)
        # Subtle matte geometric grid like a dark tactile scratch card
        step = 32
        for x in range(0, CANVAS_W, step):
            draw.line([(x, 0), (x, CANVAS_H)], fill=(30, 36, 49), width=1)
        for y in range(0, CANVAS_H, step):
            draw.line([(0, y), (CANVAS_W, y)], fill=(30, 36, 49), width=1)
        # Subtle border frame
        draw.rectangle([0, 0, CANVAS_W - 1, CANVAS_H - 1], outline=(46, 54, 72), width=2)
        return img

    def reload(self) -> None:
        if not FLAGS_JSON.exists():
            self.flags = []
            self.by_code = {}
            self.by_difficulty = {d: [] for d in FLAG_DIFFICULTY_ORDER}
            self._name_index = {}
            return
        raw = json.loads(FLAGS_JSON.read_text(encoding="utf-8"))
        self.flags = []
        self.by_code = {}
        self.by_difficulty = {d: [] for d in FLAG_DIFFICULTY_ORDER}
        self._name_index = {}

        for item in raw:
            code = str(item["code"]).upper()
            flag_path = FLAGS_DIR / f"{code.lower()}.png"
            if not flag_path.exists():
                continue
            fc = FlagCountry(
                code=code,
                name_fr=str(item["name_fr"]),
                name_en=str(item["name_en"]),
                aliases=list(item.get("aliases") or []),
                region=str(item.get("region") or ""),
                capital=str(item.get("capital") or ""),
                difficulty=str(item.get("difficulty") or "medium"),
            )
            self.flags.append(fc)
            self.by_code[code] = fc
            diff = fc.difficulty if fc.difficulty in self.by_difficulty else "medium"
            self.by_difficulty[diff].append(fc)

            for label in [fc.name_fr, fc.name_en, fc.code, *fc.aliases]:
                key = normalize_text(label)
                if key:
                    self._name_index[key] = code

    def pick_random(
        self,
        difficulty: str | None = None,
        exclude_codes: set[str] | None = None,
    ) -> FlagCountry:
        if not self.flags:
            self.reload()
        exclude = exclude_codes or set()
        if difficulty and difficulty in self.by_difficulty and self.by_difficulty[difficulty]:
            pool = [f for f in self.by_difficulty[difficulty] if f.code not in exclude]
            if pool:
                return random.choice(pool)
            return random.choice(self.by_difficulty[difficulty])
        pool = [f for f in self.flags if f.code not in exclude] or self.flags
        return random.choice(pool)

    def resolve_flag(self, raw_guess: str) -> FlagCountry | None:
        key = normalize_text(raw_guess)
        if not key:
            return None
        code = self._name_index.get(key)
        if code:
            return self.by_code.get(code)
        # Try stripping leading FR/EN articles
        for art in ("le ", "la ", "les ", "l ", "the ", "republique de ", "republique du "):
            if key.startswith(art):
                sub = key[len(art):].strip()
                if sub in self._name_index:
                    return self.by_code.get(self._name_index[sub])
        return None

    def matches_guess(self, target: FlagCountry, raw_guess: str) -> bool:
        resolved = self.resolve_flag(raw_guess)
        return resolved is not None and resolved.code == target.code

    def serialize_autocomplete(self) -> list[dict]:
        return [
            {
                "code": f.code,
                "name_fr": f.name_fr,
                "name_en": f.name_en,
                "region": f.region,
            }
            for f in sorted(self.flags, key=lambda x: x.name_fr.lower())
        ]

    def _get_flag_image(self, code: str) -> Image.Image:
        cached = self._flag_img_cache.get(code)
        if cached is not None:
            return cached
        path = FLAGS_DIR / f"{code.lower()}.png"
        if not path.exists():
            return Image.new("RGB", (CANVAS_W, CANVAS_H), (30, 41, 59))
        src = Image.open(path).convert("RGBA")
        w, h = src.size
        ratio = w / max(1, h)
        # Preserve iconic non-rectangular shapes (Switzerland, Vatican, Nepal) cleanly centered
        if code in ("CH", "VA", "NP") or ratio < 1.15:
            bg = Image.new("RGB", (CANVAS_W, CANVAS_H), (17, 21, 32))
            contained = ImageOps.contain(src, (CANVAS_W - 40, CANVAS_H - 24), Image.Resampling.LANCZOS)
            ox = (CANVAS_W - contained.width) // 2
            oy = (CANVAS_H - contained.height) // 2
            bg.paste(contained, (ox, oy), contained)
            out = bg
        else:
            bg = Image.new("RGB", (CANVAS_W, CANVAS_H), (255, 255, 255))
            resized = src.resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
            bg.paste(resized, (0, 0), resized)
            out = bg
        self._flag_img_cache[code] = out
        return out

    def compute_revealed_percent(self, peeks: list[dict]) -> float:
        if not peeks:
            return 0.0
        mask = Image.new("L", (CANVAS_W, CANVAS_H), 0)
        draw = ImageDraw.Draw(mask)
        for p in peeks:
            cx = int(round(float(p["x"]) * CANVAS_W))
            cy = int(round(float(p["y"]) * CANVAS_H))
            r = int(p["r"])
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
        lit = mask.histogram()[255]
        return round((lit / (CANVAS_W * CANVAS_H)) * 100.0, 2)

    def render_flag_bytes(self, code: str, peeks: list[dict], reveal: bool = False) -> bytes:
        flag_img = self._get_flag_image(code)
        if reveal:
            out = flag_img
        else:
            mask = Image.new("L", (CANVAS_W, CANVAS_H), 0)
            m_draw = ImageDraw.Draw(mask)
            for p in peeks:
                cx = int(round(float(p["x"]) * CANVAS_W))
                cy = int(round(float(p["y"]) * CANVAS_H))
                r = int(p["r"])
                m_draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)

            out = Image.composite(flag_img, self._cover_img, mask)
            # Crisp thin rim around each peek circle for tactile scratch-off look
            if peeks:
                overlay = out.convert("RGBA")
                o_draw = ImageDraw.Draw(overlay)
                for p in peeks:
                    cx = int(round(float(p["x"]) * CANVAS_W))
                    cy = int(round(float(p["y"]) * CANVAS_H))
                    r = int(p["r"])
                    if r < 400:
                        o_draw.ellipse(
                            [cx - r, cy - r, cx + r, cy + r],
                            outline=(255, 255, 255, 72),
                            width=2,
                        )
                out = overlay.convert("RGB")

        buf = io.BytesIO()
        out.save(buf, format="JPEG", quality=86)
        return buf.getvalue()


FLAG_CATALOG = FlagCatalog()
