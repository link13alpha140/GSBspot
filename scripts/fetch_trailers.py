"""
Fetch and strictly verify embeddable YouTube official trailers for movies in data/movies.json.
Checks both ytInitialPlayerResponse (status=OK, playableInEmbed=True) and YouTube oEmbed (HTTP 200).
Computes a smart mid-trailer start timestamp avoiding opening studio logos and closing title cards.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import re
import sys
import unicodedata
from typing import Any

import httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent
MOVIES_FILE = ROOT / "data" / "movies.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "CONSENT=YES+cb.20210328-17-p0.en+FX+999; SOCS=CAI",
}

BAD_TITLE_WORDS = (
    "reaction", "review", "explained", "breakdown", "parody", "honest trailer",
    "pitch meeting", "soundtrack", "ost", "full movie", "deleted scene",
    "behind the scenes", "making of", "interview", "recap", "summary",
    "easter eggs", "fan made", "fan-made", "concept trailer", "fake trailer",
    "tribute", "gameplay", "video game", "music video", "lyric", "theme song",
    "ending explained", "analysis", "podcast", "unboxing", "bloopers", "gag reel",
    "screen junkies", "cinemasins", "how it should have ended", "lego ",
    "teaser reaction", "trailer reaction", "mashup", "sweded",
)

TRUSTED_CHANNELS = (
    "rotten tomatoes", "movieclips", "warner bros", "universal pictures",
    "sony pictures", "paramount", "20th century", "marvel entertainment",
    "walt disney", "pixar", "a24", "lionsgate", "focus features", "mgm",
    "netflix", "dreamworks", "illumination", "searchlight", "neon", "columbia",
    "studio ghibli", "pathe", "gaumont", "prime video", "apple tv", "hbo",
    "ign", "joBlo", "filmselect", "kinoCheck", "miramax", "new line",
)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return s


def parse_duration(text: str) -> int:
    if not text:
        return 0
    parts = [p for p in text.strip().split(":") if p.isdigit()]
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    return 0


def parse_views(text: str) -> int:
    if not text:
        return 0
    digits = re.sub(r"[^0-9]", "", text)
    return int(digits) if digits else 0


def extract_json_after(html: str, marker: str) -> dict[str, Any] | None:
    idx = html.find(marker)
    if idx < 0:
        return None
    start = html.find("{", idx)
    if start < 0:
        return None
    decoder = json.JSONDecoder()
    try:
        obj, _ = decoder.raw_decode(html, start)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def iter_video_renderers(node: Any):
    if isinstance(node, dict):
        if "videoRenderer" in node and isinstance(node["videoRenderer"], dict):
            yield node["videoRenderer"]
        else:
            for v in node.values():
                yield from iter_video_renderers(v)
    elif isinstance(node, list):
        for item in node:
            yield from iter_video_renderers(item)


def score_candidate(movie: dict[str, Any], vr: dict[str, Any]) -> tuple[float, dict[str, Any]] | None:
    vid = vr.get("videoId")
    if not vid or len(vid) != 11:
        return None

    title_runs = vr.get("title", {}).get("runs") or []
    title = "".join(r.get("text", "") for r in title_runs) or vr.get("title", {}).get("simpleText", "")
    t_low = title.lower()
    if any(bad in t_low for bad in BAD_TITLE_WORDS):
        return None

    dur_text = vr.get("lengthText", {}).get("simpleText", "")
    dur = parse_duration(dur_text)
    if dur < 65 or dur > 245:
        return None

    owner_runs = vr.get("ownerText", {}).get("runs") or []
    channel = "".join(r.get("text", "") for r in owner_runs)
    ch_low = channel.lower()

    view_text = vr.get("viewCountText", {}).get("simpleText", "")
    views = parse_views(view_text)

    # Check title token match
    t_norm = norm(title)
    en_words = [w for w in norm(movie["title_en"]).split() if len(w) >= 3 and w not in ("the", "and", "for", "with", "from")]
    fr_words = [w for w in norm(movie["title_fr"]).split() if len(w) >= 3 and w not in ("les", "des", "une", "pour", "avec", "dans")]
    all_words = en_words or fr_words or norm(movie["title_en"]).split()
    if not all_words:
        return None
    matches = sum(1 for w in all_words if w in t_norm)
    match_ratio = matches / len(all_words)
    if match_ratio < 0.5:
        return None

    score = match_ratio * 40.0
    if "trailer" in t_low:
        score += 30.0
    elif "teaser" in t_low:
        score += 12.0
    else:
        score -= 25.0

    if "official" in t_low:
        score += 15.0
    if str(movie["year"]) in title:
        score += 10.0
    if any(tc.lower() in ch_low for tc in TRUSTED_CHANNELS):
        score += 20.0
    if "hd" in t_low or "4k" in t_low or "remastered" in t_low:
        score += 4.0
    if 105 <= dur <= 185:
        score += 10.0
    # View count bonus (log-like)
    if views >= 10_000_000:
        score += 18.0
    elif views >= 2_000_000:
        score += 13.0
    elif views >= 500_000:
        score += 8.0
    elif views >= 100_000:
        score += 4.0

    # Penalize wrong sequel number if movie doesn't have it
    for num in ("2", "3", "4", "5", "ii", "iii", "iv"):
        if re.search(rf"\b{num}\b", t_norm) and not re.search(rf"\b{num}\b", norm(movie["title_en"] + " " + movie["title_fr"])):
            score -= 35.0

    return score, {
        "video_id": vid,
        "title": title,
        "duration": dur,
        "views": views,
        "channel": channel,
    }


async def verify_embeddable(client: httpx.AsyncClient, vid: str) -> tuple[bool, int, int]:
    """Returns (is_ok, length_seconds, view_count)."""
    try:
        r_oe = await client.get(
            "https://www.youtube.com/oembed",
            params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"},
            timeout=10,
        )
        if r_oe.status_code != 200:
            return False, 0, 0

        r_w = await client.get(f"https://www.youtube.com/watch?v={vid}", timeout=12)
        if r_w.status_code != 200:
            return False, 0, 0

        pr = extract_json_after(r_w.text, "var ytInitialPlayerResponse =")
        if not pr:
            pr = extract_json_after(r_w.text, "ytInitialPlayerResponse =")
        if not pr:
            return False, 0, 0

        ps = pr.get("playabilityStatus") or {}
        if ps.get("status") != "OK":
            return False, 0, 0
        if ps.get("playableInEmbed") is not True:
            return False, 0, 0

        vd = pr.get("videoDetails") or {}
        if vd.get("isLiveContent") is True:
            return False, 0, 0
        length_sec = int(vd.get("lengthSeconds") or 0)
        if length_sec < 60 or length_sec > 260:
            return False, 0, 0
        views = int(vd.get("viewCount") or 0)
        return True, length_sec, views
    except Exception:
        return False, 0, 0


def compute_start_seconds(length_sec: int) -> int:
    # Avoid first ~24s (MPAA green screen & studio logos) and last ~28s (big title card & credits)
    if length_sec <= 75:
        return max(16, int(length_sec * 0.32))
    target = int(length_sec * 0.38)
    return max(26, min(length_sec - 32, target))


async def process_movie(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    movie: dict[str, Any],
) -> tuple[int, dict[str, Any] | None]:
    async with sem:
        queries = [
            f'{movie["title_en"]} {movie["year"]} official trailer',
            f'{movie["title_en"]} trailer',
        ]
        seen_vids: set[str] = set()
        candidates: list[tuple[float, dict[str, Any]]] = []

        for q in queries:
            try:
                r = await client.get(
                    "https://www.youtube.com/results",
                    params={"search_query": q},
                    timeout=14,
                )
                if r.status_code != 200:
                    continue
                data = extract_json_after(r.text, "var ytInitialData =")
                if not data:
                    continue
                for vr in iter_video_renderers(data):
                    res = score_candidate(movie, vr)
                    if res and res[1]["video_id"] not in seen_vids:
                        seen_vids.add(res[1]["video_id"])
                        candidates.append(res)
                if candidates and max(c[0] for c in candidates) >= 65.0:
                    break
            except Exception:
                continue

        candidates.sort(key=lambda x: x[0], reverse=True)
        for score, cand in candidates[:4]:
            if score < 30.0:
                continue
            ok, length_sec, views = await verify_embeddable(client, cand["video_id"])
            if ok:
                start_sec = compute_start_seconds(length_sec)
                return movie["id"], {
                    "youtube_id": cand["video_id"],
                    "trailer_start": start_sec,
                    "trailer_duration": length_sec,
                    "trailer_views": max(views, cand["views"]),
                }
        return movie["id"], None


def assign_difficulties(movies: list[dict[str, Any]]) -> None:
    """Distribute movies with verified trailers cleanly across easy/medium/hard/expert."""
    with_trailers = [m for m in movies if m.get("youtube_id")]
    if not with_trailers:
        return
    # Popularity score: earlier catalog position (hand-curated iconic films first) + trailer views
    scored = []
    for idx, m in enumerate(with_trailers):
        views = int(m.get("trailer_views") or 0)
        # Newer trailers have more YouTube views than 1970s classics, so blend catalog rank + views
        rank_score = max(0.0, 1.0 - (idx / max(1, len(with_trailers)))) * 60.0
        view_score = min(40.0, (views / 15_000_000.0) * 40.0)
        scored.append((rank_score + view_score, m))
    scored.sort(key=lambda x: x[0], reverse=True)
    n = len(scored)
    for pos, (_, m) in enumerate(scored):
        frac = pos / n
        if frac < 0.28:
            m["difficulty"] = "easy"
        elif frac < 0.56:
            m["difficulty"] = "medium"
        elif frac < 0.82:
            m["difficulty"] = "hard"
        else:
            m["difficulty"] = "expert"


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Process at most N missing movies (0 = all)")
    parser.add_argument("--concurrency", type=int, default=12)
    args = parser.parse_args()

    movies: list[dict[str, Any]] = json.loads(MOVIES_FILE.read_text(encoding="utf-8"))
    by_id = {m["id"]: m for m in movies}
    todo = [m for m in movies if not m.get("youtube_id")]
    if args.limit > 0:
        todo = todo[: args.limit]

    print(f"Total movies: {len(movies)} | Already have trailers: {len(movies) - len([m for m in movies if not m.get('youtube_id')])} | Processing: {len(todo)}")
    if not todo:
        assign_difficulties(movies)
        MOVIES_FILE.write_text(json.dumps(movies, ensure_ascii=False, indent=2), encoding="utf-8")
        return

    sem = asyncio.Semaphore(args.concurrency)
    found = 0
    done = 0

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as client:
        tasks = [asyncio.create_task(process_movie(client, sem, m)) for m in todo]
        for coro in asyncio.as_completed(tasks):
            mid, info = await coro
            done += 1
            if info:
                by_id[mid].update(info)
                found += 1
            if done % 25 == 0 or done == len(todo):
                assign_difficulties(movies)
                MOVIES_FILE.write_text(json.dumps(movies, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[{done}/{len(todo)}] verified trailers found in this run: {found}", flush=True)

    total_with = sum(1 for m in movies if m.get("youtube_id"))
    by_diff: dict[str, int] = {}
    for m in movies:
        if m.get("youtube_id"):
            d = m.get("difficulty", "medium")
            by_diff[d] = by_diff.get(d, 0) + 1
    print(f"DONE! Total movies with verified embeddable trailers: {total_with}/{len(movies)} | {by_diff}")


if __name__ == "__main__":
    asyncio.run(main())
