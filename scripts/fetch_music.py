"""
Build data/music.json with 250-350 verified tracks (real 30s iTunes preview URLs + 600x600 album covers)
spanning iconic international & French hits for Songspot & Coverspot.
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
from typing import Any

import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent
MUSIC_FILE = ROOT / "data" / "music.json"

# Curated diverse artists & iconic songs (mix of French & international hits across genres & eras)
ARTIST_QUERIES: list[tuple[str, str, int]] = [
    # (query, difficulty_hint, max_tracks)
    # --- EASY (ultra iconic worldwide & French hits) ---
    ("Daft Punk", "easy", 6),
    ("Stromae", "easy", 6),
    ("Michael Jackson", "easy", 6),
    ("Queen", "easy", 6),
    ("The Weeknd", "easy", 6),
    ("Eminem", "easy", 6),
    ("Billie Eilish", "easy", 5),
    ("Orelsan", "easy", 5),
    ("Angele", "easy", 5),
    ("Rihanna", "easy", 5),
    ("Bruno Mars", "easy", 5),
    ("Coldplay", "easy", 5),
    ("Imagine Dragons", "easy", 5),
    ("Dua Lipa", "easy", 5),
    ("Taylor Swift", "easy", 5),
    ("Aya Nakamura", "easy", 4),
    ("Gims", "easy", 4),
    ("Ed Sheeran", "easy", 4),
    ("Adele", "easy", 4),
    ("Lady Gaga", "easy", 4),
    ("Avicii", "easy", 4),
    ("David Guetta", "easy", 4),
    ("Nirvana", "easy", 4),
    ("Linkin Park", "easy", 5),
    ("AC DC", "easy", 4),
    ("Indochine", "easy", 4),
    ("Jean-Jacques Goldman", "easy", 4),
    ("PNL", "easy", 4),
    ("Ninho", "easy", 4),
    ("Jul", "easy", 4),
    # --- MEDIUM (very well known classics, rap, indie, electro, pop) ---
    ("Kendrick Lamar", "medium", 5),
    ("Travis Scott", "medium", 5),
    ("Drake", "medium", 5),
    ("Kanye West", "medium", 5),
    ("Nekfeu", "medium", 5),
    ("Damso", "medium", 5),
    ("Booba", "medium", 4),
    ("SCH", "medium", 4),
    ("Lomepal", "medium", 4),
    ("Vald", "medium", 4),
    ("Bigflo Oli", "medium", 4),
    ("Arctic Monkeys", "medium", 5),
    ("Gorillaz", "medium", 5),
    ("Red Hot Chili Peppers", "medium", 4),
    ("Metallica", "medium", 4),
    ("Post Malone", "medium", 4),
    ("Lana Del Rey", "medium", 4),
    ("SZA", "medium", 4),
    ("Calvin Harris", "medium", 4),
    ("Sia", "medium", 4),
    ("Beyonce", "medium", 4),
    ("Shakira", "medium", 4),
    ("Bad Bunny", "medium", 4),
    ("Katy Perry", "medium", 4),
    ("Maroon 5", "medium", 4),
    ("ABBA", "medium", 4),
    ("Bob Marley", "medium", 4),
    ("The Beatles", "medium", 5),
    ("Pink Floyd", "medium", 4),
    ("Oasis", "medium", 4),
    ("Green Day", "medium", 4),
    ("Muse", "medium", 4),
    ("System of a Down", "medium", 3),
    ("Telephone", "medium", 3),
    ("Mylene Farmer", "medium", 3),
    ("Celine Dion", "medium", 3),
    ("Charles Aznavour", "medium", 3),
    ("Edith Piaf", "medium", 3),
    ("Johnny Hallyday", "medium", 3),
    # --- HARD (cultured picks, anime/J-pop, classic rock, hip-hop, R&B, electro) ---
    ("Tyler The Creator", "hard", 4),
    ("Frank Ocean", "hard", 4),
    ("Tame Impala", "hard", 4),
    ("Radiohead", "hard", 4),
    ("The Strokes", "hard", 3),
    ("Kavinsky", "hard", 2),
    ("Justice", "hard", 3),
    ("M83", "hard", 2),
    ("Woodkid", "hard", 3),
    ("Freeze Corleone", "hard", 3),
    ("Laylow", "hard", 3),
    ("Gazo", "hard", 3),
    ("Tiakola", "hard", 3),
    ("SDM", "hard", 3),
    ("Hamza", "hard", 3),
    ("YOASOBI", "hard", 3),
    ("Kenshi Yonezu", "hard", 3),
    ("Ado", "hard", 3),
    ("LiSA", "hard", 3),
    ("BTS", "hard", 4),
    ("BLACKPINK", "hard", 3),
    ("Rosalia", "hard", 3),
    ("Olivia Rodrigo", "hard", 3),
    ("Sabrina Carpenter", "hard", 3),
    ("Doja Cat", "hard", 3),
    ("Harry Styles", "hard", 3),
    ("Twenty One Pilots", "hard", 3),
    ("Fleetwood Mac", "hard", 3),
    ("David Bowie", "hard", 4),
    ("Led Zeppelin", "hard", 3),
    ("The Rolling Stones", "hard", 3),
    ("2Pac", "hard", 3),
    ("Dr Dre", "hard", 3),
    ("50 Cent", "hard", 3),
    ("Outkast", "hard", 3),
    ("Daft Punk Discovery", "easy", 2),
    ("Hans Zimmer", "hard", 3),
]

BAD_TITLE_SUBSTR = (
    "karaoke", "tribute", "instrumental", "live at", "live from", "remix",
    "sped up", "slowed", "acoustic version", "commentary", "demo", "radio edit",
    "cover version", "lullaby", "8-bit", "ringtone", "medley",
)


def clean_title(s: str) -> str:
    # Strip trailing remaster / feat clutter for clean display & matching
    s = re.sub(r"\s*[-–]\s*\d{4}\s*remaster.*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*\((?:remaster|deluxe|bonus|single|album|explicit|clean)[^)]*\)", "", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip()


async def fetch_artist(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    query: str,
    diff: str,
    max_tracks: int,
) -> list[dict[str, Any]]:
    async with sem:
        try:
            r = await client.get(
                "https://itunes.apple.com/search",
                params={"term": query, "entity": "song", "limit": 25, "country": "FR"},
                timeout=15,
            )
            if r.status_code != 200:
                return []
            results = r.json().get("results") or []
        except Exception:
            return []

        picked: list[dict[str, Any]] = []
        seen_titles: set[str] = set()
        seen_albums: set[str] = set()
        q_main = query.lower().split()[0]

        for item in results:
            if item.get("wrapperType") != "track" or item.get("kind") != "song":
                continue
            preview = str(item.get("previewUrl") or "").strip()
            art100 = str(item.get("artworkUrl100") or "").strip()
            title_raw = str(item.get("trackName") or "").strip()
            artist = str(item.get("artistName") or "").strip()
            album_raw = str(item.get("collectionName") or "").strip()
            if not preview or not art100 or not title_raw or not artist or not album_raw:
                continue

            low_t = title_raw.lower()
            if any(b in low_t for b in BAD_TITLE_SUBSTR):
                continue
            # Ensure artist actually matches query (avoid tribute bands)
            if q_main not in artist.lower() and query.lower() not in (artist + " " + album_raw).lower():
                continue

            title = clean_title(title_raw)
            album = clean_title(album_raw)
            t_key = re.sub(r"[^a-z0-9]", "", title.lower())
            if not t_key or t_key in seen_titles:
                continue

            year = 0
            rel = str(item.get("releaseDate") or "")
            if len(rel) >= 4 and rel[:4].isdigit():
                year = int(rel[:4])

            cover_600 = art100.replace("100x100bb", "600x600bb")
            seen_titles.add(t_key)
            # Prefer album variety within an artist when possible
            a_key = re.sub(r"[^a-z0-9]", "", album.lower())
            is_new_album = a_key not in seen_albums
            if is_new_album:
                seen_albums.add(a_key)

            picked.append({
                "title": title,
                "artist": artist,
                "album": album,
                "year": year,
                "genre": str(item.get("primaryGenreName") or "Pop"),
                "preview_url": preview,
                "cover_url": cover_600,
                "difficulty": diff,
                "is_unique_album": is_new_album,
            })
            if len(picked) >= max_tracks:
                break

        await asyncio.sleep(0.18)
        return picked


async def main() -> None:
    sem = asyncio.Semaphore(4)
    all_tracks: list[dict[str, Any]] = []
    seen_global: set[str] = set()

    async with httpx.AsyncClient(follow_redirects=True) as client:
        tasks = [fetch_artist(client, sem, q, d, m) for q, d, m in ARTIST_QUERIES]
        batches = await asyncio.gather(*tasks)

    next_id = 1
    for batch in batches:
        for t in batch:
            gkey = re.sub(r"[^a-z0-9]", "", (t["artist"] + "_" + t["title"]).lower())
            if gkey in seen_global:
                continue
            seen_global.add(gkey)
            t["id"] = next_id
            next_id += 1
            all_tracks.append(t)

    MUSIC_FILE.write_text(json.dumps(all_tracks, ensure_ascii=False, indent=2), encoding="utf-8")
    by_diff: dict[str, int] = {}
    unique_albums = set()
    for t in all_tracks:
        by_diff[t["difficulty"]] = by_diff.get(t["difficulty"], 0) + 1
        unique_albums.add((t["artist"].lower(), t["album"].lower()))
    print(f"Saved {len(all_tracks)} tracks ({len(unique_albums)} unique albums) | {by_diff}")


if __name__ == "__main__":
    asyncio.run(main())
