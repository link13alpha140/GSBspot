"""
Animedle — Anime screenshot guessing mode (6 progressive episode stills + progressive clues).
Loads curated catalog from data/animes.json and proxies stills server-side so URLs never leak.
"""
from __future__ import annotations

import json
import random
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from data.borders import normalize_text

ANIME_DIFFICULTY_ORDER = ["easy", "medium", "hard"]
ANIME_DIFFICULTY_LABELS = {
    "easy": "Facile",
    "medium": "Moyen",
    "hard": "Difficile",
}
ANIMEDLE_MAX_STAGES = 6
ANIMEDLE_STAGE_SCORES = {
    1: 1200,
    2: 1000,
    3: 800,
    4: 600,
    5: 450,
    6: 300,
}

_DATA_FILE = Path(__file__).resolve().parent / "animes.json"
_IMG_CACHE: OrderedDict[str, bytes] = OrderedDict()
_IMG_CACHE_MAX = 140


@dataclass(frozen=True)
class AnimeEntry:
    id: int
    title: str
    title_romaji: str
    aliases: list[str]
    year: int
    season: str
    episodes: int
    genres: list[str]
    studio: str
    score: int
    popularity: int
    main_character: str
    cover_url: str
    stills: list[str]
    difficulty: str

    def all_names_norm(self) -> set[str]:
        names = {normalize_text(self.title), normalize_text(self.title_romaji)}
        for a in self.aliases:
            n = normalize_text(a)
            if n:
                names.add(n)
        # Strip trailing year like "(2011)" or ": subtitle" variants safely
        base = self.title.split("(")[0].strip()
        if len(base) >= 4:
            names.add(normalize_text(base))
        return {n for n in names if n}

    def as_reveal_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "title_romaji": self.title_romaji,
            "year": self.year,
            "season": self.season,
            "episodes": self.episodes,
            "genres": self.genres,
            "studio": self.studio,
            "score": self.score,
            "main_character": self.main_character,
            "difficulty": self.difficulty,
        }


class AnimeCatalog:
    def __init__(self) -> None:
        self.animes: list[AnimeEntry] = []
        self.by_id: dict[int, AnimeEntry] = {}
        self.by_diff: dict[str, list[AnimeEntry]] = {"easy": [], "medium": [], "hard": []}
        self._load()

    def _load(self) -> None:
        if not _DATA_FILE.exists():
            return
        raw = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
        for row in raw:
            stills = [s for s in (row.get("stills") or []) if isinstance(s, str) and s.startswith("http")]
            if len(stills) < 5:
                continue
            entry = AnimeEntry(
                id=int(row["id"]),
                title=str(row.get("title") or row.get("title_romaji") or ""),
                title_romaji=str(row.get("title_romaji") or ""),
                aliases=[str(a) for a in (row.get("aliases") or []) if a],
                year=int(row.get("year") or 0),
                season=str(row.get("season") or ""),
                episodes=int(row.get("episodes") or 0),
                genres=[str(g) for g in (row.get("genres") or [])],
                studio=str(row.get("studio") or "Inconnu"),
                score=int(row.get("score") or 0),
                popularity=int(row.get("popularity") or 0),
                main_character=str(row.get("main_character") or ""),
                cover_url=str(row.get("cover_url") or ""),
                stills=stills,
                difficulty=str(row.get("difficulty") or "medium"),
            )
            self.animes.append(entry)
            self.by_id[entry.id] = entry
            self.by_diff.setdefault(entry.difficulty, []).append(entry)

    def pick_random(self, difficulty: str = "easy", exclude_ids: set[int] | None = None) -> AnimeEntry:
        ex = exclude_ids or set()
        bucket = self.by_diff.get(difficulty) or self.animes
        pool = [a for a in bucket if a.id not in ex]
        if not pool:
            pool = [a for a in self.animes if a.id not in ex] or self.animes
        return random.choice(pool)

    def pick_round_stills(self, entry: AnimeEntry, count: int = ANIMEDLE_MAX_STAGES) -> list[str]:
        """Select 6 distinct screenshots from the anime's pool in randomized order."""
        pool = list(entry.stills)
        if len(pool) >= count:
            return random.sample(pool, count)
        # If an anime has 5 stills, shuffle all 5 and append one more so all 6 stages work
        random.shuffle(pool)
        while len(pool) < count:
            pool.append(pool[len(pool) % len(entry.stills)])
        return pool

    def matches(self, entry: AnimeEntry, raw_guess: str) -> bool:
        g = normalize_text(raw_guess)
        if not g:
            return False
        targets = entry.all_names_norm()
        if g in targets:
            return True
        # Accept minor article omissions (e.g. "attaque des titans" vs "l attaque des titans")
        stripped = g[2:] if g.startswith("l ") else (g[4:] if g.startswith("the ") else g)
        for t in targets:
            ts = t[2:] if t.startswith("l ") else (t[4:] if t.startswith("the ") else t)
            if stripped == ts and len(stripped) >= 3:
                return True
        return False

    def clues_for_stage(self, entry: AnimeEntry, stage: int) -> list[dict[str, str]]:
        clues: list[dict[str, str]] = []
        if stage >= 2:
            ep_part = f" · {entry.episodes} épisodes" if entry.episodes else ""
            clues.append({"label": "Année", "value": f"{entry.year or '?'}{ep_part}"})
        if stage >= 3 and entry.genres:
            clues.append({"label": "Genres", "value": ", ".join(entry.genres)})
        if stage >= 4 and entry.studio:
            clues.append({"label": "Studio", "value": entry.studio})
        if stage >= 5:
            bits = []
            if entry.season and entry.year:
                bits.append(f"{entry.season} {entry.year}")
            if entry.score:
                bits.append(f"Note AniList {entry.score}/100")
            if bits:
                clues.append({"label": "Saison & Note", "value": " · ".join(bits)})
        if stage >= 6 and entry.main_character:
            clues.append({"label": "Personnage principal", "value": entry.main_character})
        return clues

    def serialize_autocomplete(self) -> list[dict[str, Any]]:
        return [
            {
                "id": a.id,
                "title": a.title,
                "title_romaji": a.title_romaji,
                "aliases": a.aliases,
            }
            for a in sorted(self.animes, key=lambda x: x.title.lower())
        ]


def fetch_anime_image_bytes(url: str) -> bytes:
    """Download and cache an anime still/cover JPEG server-side so source URLs never leak."""
    if not url:
        return _fallback_jpeg()
    cached = _IMG_CACHE.get(url)
    if cached is not None:
        _IMG_CACHE.move_to_end(url)
        return cached
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "image/jpeg,image/webp,image/*,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read()
        # Normalize to clean 16:9-friendly JPEG without metadata/EXIF
        im = Image.open(BytesIO(raw)).convert("RGB")
        buf = BytesIO()
        im.save(buf, format="JPEG", quality=88, optimize=True)
        out = buf.getvalue()
        _IMG_CACHE[url] = out
        if len(_IMG_CACHE) > _IMG_CACHE_MAX:
            _IMG_CACHE.popitem(last=False)
        return out
    except Exception:
        return _fallback_jpeg()


def _fallback_jpeg() -> bytes:
    im = Image.new("RGB", (640, 360), (16, 18, 28))
    buf = BytesIO()
    im.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


ANIME_CATALOG = AnimeCatalog()
