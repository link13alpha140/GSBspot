"""
Movie catalog (used by both Affichespot and Moviespot):
- Tolerant FR/EN title matcher
- Progressive text clues + server-side Pillow anti-cheat poster blur engine (Affichespot)
- Verified embeddable YouTube trailers + difficulty tiers (Moviespot: 1s -> 3s -> 6s -> 10s)
"""
from __future__ import annotations

import io
import json
import pathlib
import random
from dataclasses import dataclass

import httpx
from PIL import Image, ImageDraw, ImageFilter

from data.borders import normalize_text

DATA_DIR = pathlib.Path(__file__).resolve().parent
MOVIES_FILE = DATA_DIR / "movies.json"

TRAILER_DIFFICULTY_ORDER = ["easy", "medium", "hard", "expert"]
TRAILER_DIFFICULTY_LABELS = {
    "easy": "Facile",
    "medium": "Moyen",
    "hard": "Difficile",
    "expert": "Expert",
}
TRAILER_CLUE_SECONDS = [1, 3, 6, 10]


@dataclass(frozen=True)
class Movie:
    id: int
    title_fr: str
    title_en: str
    year: int
    director: str
    genres: list[str]
    runtime: str
    cast: str
    tagline: str
    synopsis: str
    poster_url: str
    youtube_id: str = ""
    trailer_start: int = 35
    trailer_duration: int = 120
    trailer_views: int = 0
    difficulty: str = "medium"


class MovieCatalog:
    def __init__(self) -> None:
        self.movies: list[Movie] = []
        self.by_id: dict[int, Movie] = {}
        self.trailer_movies: list[Movie] = []
        self.trailers_by_difficulty: dict[str, list[Movie]] = {d: [] for d in TRAILER_DIFFICULTY_ORDER}
        self._poster_raw_cache: dict[int, bytes] = {}
        self._poster_stage_cache: dict[tuple[int, int], bytes] = {}
        self.reload()

    def reload(self) -> None:
        if not MOVIES_FILE.exists():
            self.movies = []
            self.by_id = {}
            self.trailer_movies = []
            self.trailers_by_difficulty = {d: [] for d in TRAILER_DIFFICULTY_ORDER}
            return
        raw = json.loads(MOVIES_FILE.read_text(encoding="utf-8"))
        self.movies = []
        for item in raw:
            self.movies.append(
                Movie(
                    id=int(item["id"]),
                    title_fr=str(item["title_fr"]),
                    title_en=str(item["title_en"]),
                    year=int(item["year"]),
                    director=str(item["director"]),
                    genres=list(item.get("genres") or []),
                    runtime=str(item.get("runtime") or ""),
                    cast=str(item.get("cast") or ""),
                    tagline=str(item.get("tagline") or ""),
                    synopsis=str(item.get("synopsis") or ""),
                    poster_url=str(item.get("poster_url") or ""),
                    youtube_id=str(item.get("youtube_id") or ""),
                    trailer_start=int(item.get("trailer_start") or 35),
                    trailer_duration=int(item.get("trailer_duration") or 120),
                    trailer_views=int(item.get("trailer_views") or 0),
                    difficulty=str(item.get("difficulty") or "medium"),
                )
            )
        self.by_id = {m.id: m for m in self.movies}
        self.trailer_movies = [m for m in self.movies if m.youtube_id]
        self.trailers_by_difficulty = {d: [] for d in TRAILER_DIFFICULTY_ORDER}
        for m in self.trailer_movies:
            diff = m.difficulty if m.difficulty in self.trailers_by_difficulty else "medium"
            self.trailers_by_difficulty[diff].append(m)

    def pick_random(self, exclude_ids: set[int] | None = None) -> Movie:
        if not self.movies:
            self.reload()
        exclude = exclude_ids or set()
        pool = [m for m in self.movies if m.id not in exclude] or self.movies
        return random.choice(pool)

    def pick_random_trailer(
        self,
        difficulty: str | None = None,
        exclude_ids: set[int] | None = None,
    ) -> Movie:
        if not self.trailer_movies:
            self.reload()
        exclude = exclude_ids or set()
        base_pool = self.trailer_movies
        if difficulty and difficulty in self.trailers_by_difficulty and self.trailers_by_difficulty[difficulty]:
            diff_pool = [m for m in self.trailers_by_difficulty[difficulty] if m.id not in exclude]
            if diff_pool:
                return random.choice(diff_pool)
            return random.choice(self.trailers_by_difficulty[difficulty])
        pool = [m for m in base_pool if m.id not in exclude] or base_pool
        if not pool:
            return self.pick_random(exclude_ids=exclude)
        return random.choice(pool)

    def matches_guess(self, movie: Movie, guess_text: str) -> bool:
        g = normalize_text(guess_text)
        if not g:
            return False
        candidates = {
            normalize_text(movie.title_fr),
            normalize_text(movie.title_en),
        }
        for title in (movie.title_fr, movie.title_en):
            if ":" in title:
                left = normalize_text(title.split(":", 1)[0])
                if len(left) >= 5:
                    candidates.add(left)

        def strip_article(s: str) -> str:
            for art in ("le ", "la ", "les ", "l ", "the ", "un ", "une "):
                if s.startswith(art) and len(s) - len(art) >= 4:
                    return s[len(art):]
            return s

        g_stripped = strip_article(g)
        for cand in list(candidates):
            if g == cand or g_stripped == strip_article(cand):
                return True
        return False

    def build_masked_title(self, title: str) -> str:
        out = []
        for word in title.split():
            if len(word) <= 2:
                out.append(word)
            else:
                out.append(word[0] + " " + " ".join("_" if ch.isalnum() else ch for ch in word[1:]))
        return "   ".join(out)

    def clues_for_stage(self, movie: Movie, stage: int) -> list[dict]:
        """Returns progressive clues unlocked for Affichespot attempt stage (1..6)."""
        all_clues = [
            {"stage": 1, "label": "Année & Genres", "value": f"{movie.year} • {', '.join(movie.genres)}"},
            {"stage": 2, "label": "Réalisateur & Durée", "value": f"{movie.director} • {movie.runtime}"},
            {"stage": 3, "label": "Phrase culte / Tagline", "value": f"« {movie.tagline} »"},
            {"stage": 4, "label": "Casting principal", "value": movie.cast},
            {"stage": 5, "label": "Synopsis", "value": movie.synopsis},
            {"stage": 6, "label": "Structure du titre", "value": self.build_masked_title(movie.title_fr)},
        ]
        clamped = max(1, min(stage, 6))
        return all_clues[:clamped]

    def serialize_autocomplete(self) -> list[dict]:
        return [
            {
                "id": m.id,
                "title_fr": m.title_fr,
                "title_en": m.title_en,
                "year": m.year,
            }
            for m in sorted(self.movies, key=lambda x: x.title_fr.lower())
        ]

    async def get_poster_bytes(self, movie: Movie, stage: int) -> bytes:
        """
        Server-side anti-cheat poster renderer:
        stage 1..5 = progressive blur/pixelation
        stage 6 = sharp center crop (hiding title bars)
        stage 0 = full unblurred reveal!
        """
        key = (movie.id, stage)
        if key in self._poster_stage_cache:
            return self._poster_stage_cache[key]

        raw_bytes = self._poster_raw_cache.get(movie.id)
        if raw_bytes is None:
            try:
                async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
                    resp = await client.get(movie.poster_url)
                    if resp.status_code == 200 and len(resp.content) > 1000:
                        raw_bytes = resp.content
                        self._poster_raw_cache[movie.id] = raw_bytes
            except Exception:
                raw_bytes = None

        if raw_bytes is None:
            return self._fallback_placeholder()

        try:
            img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            w, h = img.size

            if stage == 0:
                out_img = img
            else:
                crop_top = int(h * 0.14)
                crop_bot = int(h * 0.84)
                cropped = img.crop((0, crop_top, w, crop_bot)).resize((480, 560), Image.Resampling.LANCZOS)

                if stage == 1:
                    tiny = cropped.resize((22, 26), Image.Resampling.BILINEAR).resize((480, 560), Image.Resampling.NEAREST)
                    out_img = tiny.filter(ImageFilter.GaussianBlur(radius=14))
                elif stage == 2:
                    tiny = cropped.resize((36, 42), Image.Resampling.BILINEAR).resize((480, 560), Image.Resampling.NEAREST)
                    out_img = tiny.filter(ImageFilter.GaussianBlur(radius=10))
                elif stage == 3:
                    out_img = cropped.filter(ImageFilter.GaussianBlur(radius=11))
                elif stage == 4:
                    out_img = cropped.filter(ImageFilter.GaussianBlur(radius=6.5))
                elif stage == 5:
                    out_img = cropped.filter(ImageFilter.GaussianBlur(radius=3.2))
                else:
                    out_img = cropped

            buf = io.BytesIO()
            out_img.save(buf, format="JPEG", quality=82)
            data = buf.getvalue()
            self._poster_stage_cache[key] = data
            return data
        except Exception:
            return self._fallback_placeholder()

    def _fallback_placeholder(self) -> bytes:
        img = Image.new("RGB", (480, 560), color=(20, 24, 44))
        draw = ImageDraw.Draw(img)
        draw.rectangle([20, 20, 460, 540], outline=(99, 102, 241), width=4)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        return buf.getvalue()


MOVIE_CATALOG = MovieCatalog()
