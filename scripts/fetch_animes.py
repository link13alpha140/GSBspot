"""Fetch a clean, franchise-deduplicated catalog of 200+ popular animes with verified
episode screenshots from AniList GraphQL API and save to data/animes.json."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_URL = "https://graphql.anilist.co"

QUERY = """
query ($page: Int, $perPage: Int) {
  Page(page: $page, perPage: $perPage) {
    pageInfo { hasNextPage }
    media(type: ANIME, sort: POPULARITY_DESC, isAdult: false, format_in: [TV, ONA]) {
      id
      idMal
      title { romaji english native }
      synonyms
      season
      seasonYear
      episodes
      format
      genres
      averageScore
      popularity
      studios(isMain: true) { nodes { name } }
      coverImage { large }
      streamingEpisodes { title thumbnail }
      characters(sort: ROLE, perPage: 3) {
        edges {
          role
          node { name { full } }
        }
      }
      relations {
        edges {
          relationType
          node { id format }
        }
      }
    }
  }
}
"""

# French titles & ultra-common abbreviations so French players find every hit effortlessly
EXTRA_ALIASES: dict[str, list[str]] = {
    "Shingeki no Kyojin": ["L'Attaque des Titans", "Attaque des Titans", "SNK", "AoT"],
    "Kimetsu no Yaiba": ["Demon Slayer", "KNY"],
    "Jujutsu Kaisen": ["JJK"],
    "Boku no Hero Academia": ["My Hero Academia", "MHA", "BNHA"],
    "HUNTER×HUNTER (2011)": ["Hunter x Hunter", "HxH"],
    "One Punch Man": ["OPM"],
    "ONE PIECE": ["OP"],
    "Hagane no Renkinjutsushi: FULLMETAL ALCHEMIST": ["Fullmetal Alchemist Brotherhood", "FMAB", "FMA"],
    "Sword Art Online": ["SAO"],
    "Boku dake ga Inai Machi": ["Erased"],
    "Ansatsu Kyoushitsu": ["Assassination Classroom"],
    "Shigatsu wa Kimi no Uso": ["Your Lie in April"],
    "Nanatsu no Taizai": ["The Seven Deadly Sins", "Seven Deadly Sins", "7DS"],
    "Yakusoku no Neverland": ["The Promised Neverland", "TPN"],
    "Tate no Yuusha no Nariagari": ["The Rising of the Shield Hero", "Shield Hero"],
    "Tensei Shitara Slime Datta Ken": ["Moi quand je me reincarne en Slime", "That Time I Got Reincarnated as a Slime", "Tensura", "Slime"],
    "Re:Zero kara Hajimeru Isekai Seikatsu": ["Re:Zero", "Re Zero"],
    "Kono Subarashii Sekai ni Shukufuku wo!": ["Konosuba"],
    "Kaguya-sama wa Kokurasetai: Tensaitachi no Renai Zunousen": ["Kaguya-sama", "Love is War"],
    "JoJo no Kimyou na Bouken (TV)": ["JoJo", "JoJo's Bizarre Adventure", "JJBA"],
    "Kusuriya no Hitorigoto": ["Les Carnets de l'Apothicaire", "The Apothecary Diaries"],
    "Sousou no Frieren": ["Frieren", "Frieren: Beyond Journey's End"],
    "Ore dake Level Up na Ken": ["Solo Leveling"],
    "SPY×FAMILY": ["Spy x Family", "Spy Family"],
    "Chainsaw Man": ["CSM"],
    "Oshi no Ko": ["[Oshi no Ko]"],
    "Dandadan": ["Dan Da Dan"],
    "BLUE LOCK": ["Blue Lock"],
    "Kiseijuu: Sei no Kakuritsu": ["Parasyte", "Parasite"],
    "Enen no Shouboutai": ["Fire Force"],
    "Kuroko no Basket": ["Kuroko's Basketball"],
    "Haikyuu!!": ["Haikyu", "Haikyuu"],
    "Shokugeki no Souma": ["Food Wars"],
    "Mushoku Tensei: Isekai Ittara Honki Dasu": ["Mushoku Tensei", "Jobless Reincarnation"],
    "Seishun Buta Yarou wa Bunny Girl Senpai no Yume wo Minai": ["Bunny Girl Senpai", "Rascal Does Not Dream"],
    "Sono Bisque Doll wa Koi wo Suru": ["My Dress-Up Darling"],
    "Bocchi the Rock!": ["Bocchi the Rock"],
    "Jigokuraku": ["Hell's Paradise"],
    "Kaijuu 8-gou": ["Kaiju No. 8", "Kaiju 8"],
    "MASHLE": ["Mashle", "Mashle Magic and Muscles"],
    "Fumetsu no Anata e": ["To Your Eternity"],
    "86: Eighty Six": ["86", "Eighty Six"],
    "Shin Seiki Evangelion": ["Neon Genesis Evangelion", "Evangelion", "NGE"],
    "Tengen Toppa Gurren Lagann": ["Gurren Lagann"],
    "Kakegurui": ["Gambling School"],
    "Akame ga Kill!": ["Akame ga Kill"],
    "Owari no Seraph": ["Seraph of the End"],
    "Ao no Exorcist": ["Blue Exorcist"],
    "Noragami": ["Noragami"],
    "Bungou Stray Dogs": ["Bungo Stray Dogs", "BSD"],
    "Tokyo Revengers": ["TR"],
    "Dr. STONE": ["Dr Stone", "Docteur Stone"],
    "Black Clover": ["BC"],
    "Code Geass: Hangyaku no Lelouch": ["Code Geass"],
    "Steins;Gate": ["Steins Gate"],
    "Vinland Saga": ["Vinland"],
    "Mob Psycho 100": ["Mob Psycho"],
    "Cowboy Bebop": ["Bebop"],
    "Violet Evergarden": ["Violet"],
    "Cyberpunk: Edgerunners": ["Edgerunners", "Cyberpunk"],
    "Made in Abyss": ["MIA"],
    "Shangri-La Frontier": ["SLF"],
    "Kage no Jitsuryokusha ni Naritakute!": ["The Eminence in Shadow", "Eminence in Shadow"],
    "Zom 100: Zombie ni Naru Made ni Shitai 100 no Koto": ["Zom 100"],
    "Saiki Kusuo no Ψ-nan": ["Saiki K", "The Disastrous Life of Saiki K"],
    "Komi-san wa, Komyushou desu.": ["Komi Can't Communicate", "Komi-san"],
    "Yofukashi no Uta": ["Call of the Night"],
    "Hellsing Ultimate": ["Hellsing"],
    "Fullmetal Alchemist": ["FMA 2003"],
    "Dragon Ball Z": ["DBZ"],
    "Dragon Ball": ["DB"],
    "Dragon Ball Super": ["DBS"],
    "NARUTO": ["Naruto", "Naruto Shippuden"],
    "BLEACH": ["Bleach"],
    "FAIRY TAIL": ["Fairy Tail"],
    "Gintama": ["Gintama"],
}

GENRE_FR = {
    "Action": "Action",
    "Adventure": "Aventure",
    "Comedy": "Comédie",
    "Drama": "Drame",
    "Ecchi": "Ecchi",
    "Fantasy": "Fantasy",
    "Horror": "Horreur",
    "Mahou Shoujo": "Magical Girl",
    "Mecha": "Mecha",
    "Music": "Musique",
    "Mystery": "Mystère",
    "Psychological": "Psychologique",
    "Romance": "Romance",
    "Sci-Fi": "Sci-Fi",
    "Slice of Life": "Tranche de vie",
    "Sports": "Sport",
    "Supernatural": "Surnaturel",
    "Thriller": "Thriller",
}

SEASON_FR = {
    "WINTER": "Hiver",
    "SPRING": "Printemps",
    "SUMMER": "Été",
    "FALL": "Automne",
}

SEQUEL_RE = re.compile(
    r"(season\s*[2-9]|part\s*[2-9]|2nd\s+season|3rd\s+season|4th\s+season|final\s+season|"
    r"cour\s*2|the\s+final|\bii\b|\biii\b|\biv\b|shippuuden|shippuden|thousand-year|"
    r"shibuya|entertainment\s+district|swordsmith|hashira|mugen\s+train)",
    re.I,
)


def fetch_page(page: int, per_page: int = 50) -> tuple[list[dict], bool]:
    payload = json.dumps({"query": QUERY, "variables": {"page": page, "perPage": per_page}}).encode("utf-8")
    for attempt in range(4):
        try:
            req = urllib.request.Request(
                API_URL,
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "GSBspot/1.0"},
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            pg = data["data"]["Page"]
            return pg["media"], bool(pg["pageInfo"]["hasNextPage"])
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get("Retry-After", "10"))
                print(f"Rate limited on page {page}, sleeping {wait}s...")
                time.sleep(wait)
                continue
            raise
    return [], False


def pick_diverse_stills(eps: list[dict], max_count: int = 10) -> list[str]:
    seen = set()
    urls = []
    for e in eps:
        u = (e.get("thumbnail") or "").strip()
        if not u or not u.startswith("http"):
            continue
        if u in seen:
            continue
        seen.add(u)
        urls.append(u)
    if len(urls) <= max_count:
        return urls
    # Spread evenly across the episode list to maximize visual variety
    step = (len(urls) - 1) / (max_count - 1)
    return [urls[round(i * step)] for i in range(max_count)]


def fetch_kitsu_stills(search_title: str, max_count: int = 10) -> list[str]:
    """Fallback to Kitsu API for top-popularity animes missing Crunchyroll thumbnails on AniList."""
    try:
        url = "https://kitsu.io/api/edge/anime?filter[text]=" + urllib.parse.quote(search_title) + "&page[limit]=1"
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.api+json", "User-Agent": "GSBspot/1.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            arr = json.loads(resp.read().decode("utf-8")).get("data") or []
        if not arr:
            return []
        aid = arr[0]["id"]
        ep_url = f"https://kitsu.io/api/edge/anime/{aid}/episodes?page[limit]=20"
        req2 = urllib.request.Request(ep_url, headers={"Accept": "application/vnd.api+json", "User-Agent": "GSBspot/1.0"})
        with urllib.request.urlopen(req2, timeout=12) as resp2:
            eps = json.loads(resp2.read().decode("utf-8")).get("data") or []
        urls: list[str] = []
        seen: set[str] = set()
        for e in eps:
            u = (((e.get("attributes") or {}).get("thumbnail") or {}).get("original") or "").strip()
            if u and u.startswith("http") and u not in seen:
                seen.add(u)
                urls.append(u)
        if len(urls) <= max_count:
            return urls
        step = (len(urls) - 1) / (max_count - 1)
        return [urls[round(i * step)] for i in range(max_count)]
    except Exception:
        return []


def main() -> None:
    raw_items: list[dict] = []
    for page in range(1, 13):
        items, has_next = fetch_page(page, 50)
        raw_items.extend(items)
        print(f"Fetched page {page}: +{len(items)} (total raw={len(raw_items)})")
        if not has_next:
            break
        time.sleep(0.8)

    # Filter to standalone / Season-1 franchise entries with >= 5 real episode screenshots
    seen_roots: set[str] = set()
    seen_stills_fingerprints: set[str] = set()
    catalog: list[dict] = []

    for m in raw_items:
        romaji = (m.get("title", {}).get("romaji") or "").strip()
        english = (m.get("title", {}).get("english") or "").strip()
        if not romaji:
            continue

        # Skip sequels via AniList relation graph (any TV prequel means it's Season 2+)
        rel_edges = (m.get("relations") or {}).get("edges") or []
        has_tv_prequel = any(
            e.get("relationType") == "PREQUEL"
            and (e.get("node") or {}).get("format") == "TV"
            for e in rel_edges
        )
        # Keep Dragon Ball Z as a special exception if Dragon Ball wasn't included, otherwise skip sequels
        if has_tv_prequel and romaji != "Dragon Ball Z":
            continue
        if SEQUEL_RE.search(romaji) or (english and SEQUEL_RE.search(english)):
            continue

        stills = pick_diverse_stills(m.get("streamingEpisodes") or [], max_count=10)
        if len(stills) < 5 and (m.get("popularity") or 0) >= 180000:
            stills = fetch_kitsu_stills(english or romaji, max_count=10)
            time.sleep(0.2)
        if len(stills) < 5:
            continue

        # Guard against AniList attaching the same Crunchyroll gallery to two entries of the same franchise
        fp = stills[0]
        if fp in seen_stills_fingerprints:
            continue
        seen_stills_fingerprints.add(fp)

        # Deduplicate by normalized base title
        root_key = re.sub(r"[^a-z0-9]", "", (english or romaji).lower())
        if root_key in seen_roots:
            continue
        seen_roots.add(root_key)

        studios = [n["name"] for n in ((m.get("studios") or {}).get("nodes") or []) if n.get("name")]
        studio = studios[0] if studios else "Inconnu"
        genres = [GENRE_FR.get(g, g) for g in (m.get("genres") or [])[:4]]
        chars = [
            e["node"]["name"]["full"]
            for e in ((m.get("characters") or {}).get("edges") or [])
            if e.get("role") == "MAIN" and (e.get("node") or {}).get("name", {}).get("full")
        ]
        if not chars:
            chars = [
                e["node"]["name"]["full"]
                for e in ((m.get("characters") or {}).get("edges") or [])
                if (e.get("node") or {}).get("name", {}).get("full")
            ]

        aliases = list(dict.fromkeys(
            [a for a in (EXTRA_ALIASES.get(romaji, []) + (m.get("synonyms") or [])) if a and len(a) <= 64]
        ))[:8]

        display_title = english or romaji
        season_fr = SEASON_FR.get(m.get("season") or "", "")
        year = m.get("seasonYear") or 0

        catalog.append({
            "id": int(m["id"]),
            "title": display_title,
            "title_romaji": romaji,
            "aliases": aliases,
            "year": year,
            "season": season_fr,
            "episodes": m.get("episodes") or 0,
            "genres": genres,
            "studio": studio,
            "score": m.get("averageScore") or 0,
            "popularity": m.get("popularity") or 0,
            "main_character": chars[0] if chars else "",
            "cover_url": (m.get("coverImage") or {}).get("large") or "",
            "stills": stills,
        })
        if len(catalog) >= 240:
            break

    # Assign difficulty tiers by popularity rank
    n = len(catalog)
    easy_cut = min(65, n // 3)
    med_cut = min(150, (2 * n) // 3)
    for idx, item in enumerate(catalog):
        if idx < easy_cut:
            item["difficulty"] = "easy"
        elif idx < med_cut:
            item["difficulty"] = "medium"
        else:
            item["difficulty"] = "hard"

    out_path = Path("data/animes.json")
    out_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = {d: sum(1 for x in catalog if x["difficulty"] == d) for d in ("easy", "medium", "hard")}
    print(f"Saved {len(catalog)} animes to {out_path} -> {counts}")
    for sample in catalog[:10]:
        print(f"  - {sample['title']} ({sample['title_romaji']}, {sample['year']}) [{len(sample['stills'])} stills, {sample['difficulty']}]")


if __name__ == "__main__":
    main()
