"""
Music catalog for Songspot (0.1s -> 0.5s -> 2s -> 4s -> 8s -> 15s audio clips)
and Coverspot (6-stage anti-cheat blurred/pixelated album cover reveal).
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
MUSIC_FILE = DATA_DIR / "music.json"

SONG_CLUE_SECONDS = [0.1, 0.5, 2.0, 4.0, 8.0, 15.0]
MUSIC_DIFFICULTY_ORDER = ["easy", "medium", "hard"]
MUSIC_DIFFICULTY_LABELS = {
    "easy": "Facile",
    "medium": "Moyen",
    "hard": "Difficile",
}


@dataclass(frozen=True)
class Track:
    id: int
    title: str
    artist: str
    album: str
    year: int
    genre: str
    preview_url: str
    cover_url: str
    difficulty: str = "medium"
    is_unique_album: bool = True


class MusicCatalog:
    def __init__(self) -> None:
        self.tracks: list[Track] = []
        self.by_id: dict[int, Track] = {}
        self.by_difficulty: dict[str, list[Track]] = {d: [] for d in MUSIC_DIFFICULTY_ORDER}
        self.album_tracks: list[Track] = []
        self._audio_cache: dict[int, bytes] = {}
        self._cover_raw_cache: dict[int, bytes] = {}
        self._cover_stage_cache: dict[tuple[int, int], bytes] = {}
        self.reload()

    def reload(self) -> None:
        if not MUSIC_FILE.exists():
            self.tracks = []
            self.by_id = {}
            self.by_difficulty = {d: [] for d in MUSIC_DIFFICULTY_ORDER}
            self.album_tracks = []
            return
        raw = json.loads(MUSIC_FILE.read_text(encoding="utf-8"))
        self.tracks = []
        self.by_id = {}
        self.by_difficulty = {d: [] for d in MUSIC_DIFFICULTY_ORDER}
        seen_albums: set[tuple[str, str]] = set()
        self.album_tracks = []

        for item in raw:
            t = Track(
                id=int(item["id"]),
                title=str(item["title"]),
                artist=str(item["artist"]),
                album=str(item["album"]),
                year=int(item.get("year") or 0),
                genre=str(item.get("genre") or "Pop"),
                preview_url=str(item["preview_url"]),
                cover_url=str(item["cover_url"]),
                difficulty=str(item.get("difficulty") or "medium"),
                is_unique_album=bool(item.get("is_unique_album", True)),
            )
            self.tracks.append(t)
            self.by_id[t.id] = t
            diff = t.difficulty if t.difficulty in self.by_difficulty else "medium"
            self.by_difficulty[diff].append(t)

            ak = (normalize_text(t.artist), normalize_text(t.album))
            if ak not in seen_albums and "single" not in t.album.lower():
                seen_albums.add(ak)
                self.album_tracks.append(t)
        if len(self.album_tracks) < 40:
            self.album_tracks = list(self.tracks)

    def pick_random_song(
        self,
        difficulty: str | None = None,
        exclude_ids: set[int] | None = None,
    ) -> Track:
        if not self.tracks:
            self.reload()
        exclude = exclude_ids or set()
        if difficulty and difficulty in self.by_difficulty and self.by_difficulty[difficulty]:
            pool = [t for t in self.by_difficulty[difficulty] if t.id not in exclude]
            if pool:
                return random.choice(pool)
            return random.choice(self.by_difficulty[difficulty])
        pool = [t for t in self.tracks if t.id not in exclude] or self.tracks
        return random.choice(pool)

    def pick_random_cover(
        self,
        difficulty: str | None = None,
        exclude_ids: set[int] | None = None,
    ) -> Track:
        if not self.album_tracks:
            self.reload()
        exclude = exclude_ids or set()
        if difficulty:
            diff_pool = [t for t in self.album_tracks if t.difficulty == difficulty and t.id not in exclude]
            if diff_pool:
                return random.choice(diff_pool)
        pool = [t for t in self.album_tracks if t.id not in exclude] or self.album_tracks
        return random.choice(pool)

    def matches_song(self, track: Track, guess_text: str) -> bool:
        g = normalize_text(guess_text)
        if not g:
            return False
        t_norm = normalize_text(track.title)
        a_norm = normalize_text(track.artist)
        # Strip "(feat. ...)" from title
        base_title = normalize_text(track.title.split("(")[0].split("feat")[0])
        candidates = {
            t_norm,
            f"{a_norm} {t_norm}",
            f"{t_norm} {a_norm}",
        }
        if len(base_title) >= 3:
            candidates.add(base_title)
            candidates.add(f"{a_norm} {base_title}")
            candidates.add(f"{base_title} {a_norm}")
        return g in candidates

    def matches_cover(self, track: Track, guess_text: str) -> bool:
        g = normalize_text(guess_text)
        if not g:
            return False
        alb = normalize_text(track.album)
        base_alb = normalize_text(track.album.split("(")[0])
        art = normalize_text(track.artist)
        t_norm = normalize_text(track.title)
        candidates = {
            alb,
            f"{art} {alb}",
            f"{alb} {art}",
            t_norm,
            f"{art} {t_norm}",
        }
        if len(base_alb) >= 3:
            candidates.add(base_alb)
            candidates.add(f"{art} {base_alb}")
            candidates.add(f"{base_alb} {art}")
        return g in candidates

    def matches_artist_only(self, track: Track, guess_text: str) -> bool:
        g = normalize_text(guess_text)
        art = normalize_text(track.artist)
        if not g or not art:
            return False
        return g == art or (len(art) >= 4 and art in g)

    def serialize_songs_autocomplete(self) -> list[dict]:
        return [
            {
                "id": t.id,
                "title": t.title,
                "artist": t.artist,
                "album": t.album,
                "year": t.year,
            }
            for t in sorted(self.tracks, key=lambda x: (x.title.lower(), x.artist.lower()))
        ]

    def serialize_albums_autocomplete(self) -> list[dict]:
        seen: set[tuple[str, str]] = set()
        out = []
        for t in sorted(self.tracks, key=lambda x: (x.album.lower(), x.artist.lower())):
            key = (normalize_text(t.album), normalize_text(t.artist))
            if key in seen:
                continue
            seen.add(key)
            out.append({
                "id": t.id,
                "album": t.album,
                "artist": t.artist,
                "year": t.year,
            })
        return out

    async def get_audio_bytes(self, track: Track) -> bytes | None:
        cached = self._audio_cache.get(track.id)
        if cached is not None:
            return cached
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
                r = await client.get(track.preview_url)
                if r.status_code == 200 and len(r.content) > 2000:
                    # Keep RAM cache bounded to 40 tracks (~16 MB max)
                    if len(self._audio_cache) >= 40:
                        self._audio_cache.pop(next(iter(self._audio_cache)))
                    self._audio_cache[track.id] = r.content
                    return r.content
        except Exception:
            pass
        return None

    async def get_cover_bytes(self, track: Track, stage: int) -> bytes:
        """
        Server-side anti-cheat album cover renderer:
        stage 1 = tiny heavily pixelated zoom
        stage 2 = pixelated
        stage 3 = heavy blur
        stage 4 = medium blur
        stage 5 = light blur
        stage 6 = crisp cropped center (hides corner text)
        stage 0 = full crisp reveal
        """
        key = (track.id, stage)
        if key in self._cover_stage_cache:
            return self._cover_stage_cache[key]

        raw = self._cover_raw_cache.get(track.id)
        if raw is None:
            try:
                async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
                    r = await client.get(track.cover_url)
                    if r.status_code == 200 and len(r.content) > 1000:
                        if len(self._cover_raw_cache) >= 60:
                            self._cover_raw_cache.pop(next(iter(self._cover_raw_cache)))
                        raw = r.content
                        self._cover_raw_cache[track.id] = raw
            except Exception:
                raw = None

        if raw is None:
            return self._fallback_cover()

        try:
            img = Image.open(io.BytesIO(raw)).convert("RGB").resize((520, 520), Image.Resampling.LANCZOS)
            if stage == 0:
                out_img = img
            elif stage == 1:
                crop = img.crop((110, 110, 410, 410)).resize((18, 18), Image.Resampling.BILINEAR)
                out_img = crop.resize((520, 520), Image.Resampling.NEAREST).filter(ImageFilter.GaussianBlur(radius=6))
            elif stage == 2:
                crop = img.crop((70, 70, 450, 450)).resize((28, 28), Image.Resampling.BILINEAR)
                out_img = crop.resize((520, 520), Image.Resampling.NEAREST).filter(ImageFilter.GaussianBlur(radius=4))
            elif stage == 3:
                out_img = img.crop((40, 40, 480, 480)).resize((520, 520), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(radius=14))
            elif stage == 4:
                out_img = img.crop((25, 25, 495, 495)).resize((520, 520), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(radius=8))
            elif stage == 5:
                out_img = img.filter(ImageFilter.GaussianBlur(radius=4))
            else:
                out_img = img.crop((32, 32, 488, 488)).resize((520, 520), Image.Resampling.LANCZOS)

            buf = io.BytesIO()
            out_img.save(buf, format="JPEG", quality=84)
            data = buf.getvalue()
            if len(self._cover_stage_cache) >= 180:
                self._cover_stage_cache.pop(next(iter(self._cover_stage_cache)))
            self._cover_stage_cache[key] = data
            return data
        except Exception:
            return self._fallback_cover()

    def _fallback_cover(self) -> bytes:
        img = Image.new("RGB", (520, 520), (22, 26, 38))
        d = ImageDraw.Draw(img)
        d.ellipse([110, 110, 410, 410], outline=(59, 130, 246), width=5)
        d.ellipse([230, 230, 290, 290], fill=(59, 130, 246))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        return buf.getvalue()


MUSIC_CATALOG = MusicCatalog()
