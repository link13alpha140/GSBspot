"""
GSBspot — Real-time multiplayer party server (Borderspot + Moviespot + Affichespot).
FastAPI + WebSockets app ready for Render (HTTPS/WSS port 443).
"""
from __future__ import annotations

import asyncio
import pathlib
import random
import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from data.borders import (
    BORDER_GRAPH,
    DIFFICULTY_LABELS,
    DIFFICULTY_ORDER,
    MICROSTATE_PINS,
)
from data.flags import (
    CANVAS_H as FLAG_CANVAS_H,
    CANVAS_W as FLAG_CANVAS_W,
    FLAG_CATALOG,
    FLAG_DIFFICULTY_LABELS,
    FLAG_DIFFICULTY_ORDER,
    MAX_ATTEMPTS as FLAG_MAX_ATTEMPTS,
    compute_flag_score,
    peek_radius_for_index,
)
from data.movies import (
    MOVIE_CATALOG,
    TRAILER_CLUE_SECONDS,
    TRAILER_DIFFICULTY_LABELS,
    TRAILER_DIFFICULTY_ORDER,
)
from data.music import MUSIC_CATALOG
from data.ranks import RANK_CATEGORIES, score_rank_consensus
from data.words import SPELL_BY_ID, SPELL_WORDS, WORDSPOT_SECRETS, get_spell_audio_bytes
from data.facts import FACTS
from data.clues import CLUE_WORLDS
from data.animes import (
    ANIME_CATALOG,
    ANIME_DIFFICULTY_LABELS,
    ANIME_DIFFICULTY_ORDER,
    fetch_anime_image_bytes,
)
from data.gamedle import GAMEDLE_CATALOG
from games_extra import (
    EXTRA_GAME_TYPES,
    handle_extra_action,
    init_extra_round,
    serialize_extra_for_player,
)

ROOT = pathlib.Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"

ALLOWED_COLORS = {
    "#3b82f6", "#10b981", "#f59e0b", "#ef4444",
    "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16",
}

app = FastAPI(title="GSBspot", version="3.0.0")


@app.middleware("http")
async def add_no_cache_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/room/") or path.endswith((".js", ".css", ".html")):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    return response


@dataclass
class PlayerState:
    player_id: str
    name: str
    color: str
    ws: WebSocket
    total_score: int = 0
    rounds_won: int = 0
    # Per-round Borderspot state: list of {"code": "DE", "status": "tick"|"wave"|"cross"}
    visited: list[dict[str, str]] = field(default_factory=list)
    errors: int = 0       # off-course crosses
    detours: int = 0      # short-detour waves
    # Per-round Affichespot / Moviespot / Flagspot state
    attempts: list[dict[str, Any]] = field(default_factory=list)
    clue_stage: int = 1
    flag_peeks: list[dict[str, Any]] = field(default_factory=list)
    flag_revealed_pct: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)
    # Common per-round state
    solved: bool = False
    gave_up: bool = False
    solve_time_ms: int | None = None
    round_score: int = 0

    def reset_for_round(self) -> None:
        self.visited = []
        self.errors = 0
        self.detours = 0
        self.attempts = []
        self.clue_stage = 1
        self.flag_peeks = []
        self.flag_revealed_pct = 0.0
        self.extra = {}
        self.solved = False
        self.gave_up = False
        self.solve_time_ms = None
        self.round_score = 0


@dataclass
class Room:
    code: str
    game_type: str  # "borderspot" | "moviespot" | "affichespot"
    host_id: str
    players: dict[str, PlayerState] = field(default_factory=dict)
    phase: str = "lobby"  # "lobby" | "playing" | "round_over"
    round_number: int = 0
    round_token: str = ""
    round_started_at: float = 0.0
    finish_deadline: float | None = None
    first_solver_id: str | None = None
    # Borderspot round data (progressive cycle: easy -> medium -> hard -> expert -> impossible)
    border_round_index: int = 0
    difficulty: str = "easy"
    border_start: str = ""
    border_end: str = ""
    border_optimal_path: list[str] = field(default_factory=list)
    border_max_guesses: int = 6
    used_border_pairs: set[tuple[str, str]] = field(default_factory=set)
    # Affichespot & Moviespot shared movie_id
    movie_id: int | None = None
    used_movie_ids: set[int] = field(default_factory=set)
    # Moviespot (trailer clues 1s -> 3s -> 6s -> 10s)
    moviespot_round_index: int = 0
    moviespot_difficulty_mode: str = "auto"  # "auto" | "easy" | "medium" | "hard" | "expert"
    moviespot_difficulty: str = "easy"
    used_trailer_ids: set[int] = field(default_factory=set)
    broken_trailer_ids: set[int] = field(default_factory=set)
    # Flagspot (scratch-off circular peeks, 5 attempts)
    flag_code: str = ""
    flag_round_index: int = 0
    flag_difficulty_mode: str = "auto"  # "auto" | "easy" | "medium" | "hard"
    flag_difficulty: str = "easy"
    used_flag_codes: set[str] = field(default_factory=set)
    # Generic state for the 10 additional Allspot game modes
    extra: dict[str, Any] = field(default_factory=dict)
    extra_meta: dict[str, Any] = field(default_factory=dict)
    used_extra: dict[str, set] = field(default_factory=dict)
    # Shuffle mode (random game + random difficulty every round)
    shuffle_mode: bool = False
    shuffle_bag: list[str] = field(default_factory=list)
    # Background grace timer task
    timer_task: asyncio.Task | None = None
    last_activity: float = field(default_factory=time.time)


ROOMS: dict[str, Room] = {}

ALL_PLAYABLE_GAMES: list[str] = [
    "borderspot", "flagspot", "moviespot", "affichespot",
    "songspot", "coverspot", "wordspot", "cluespot",
    "spellspot", "factspot", "colorspot", "countspot",
    "rankspot", "ricochet", "gamedle", "animedle",
]

GAME_LABELS: dict[str, str] = {
    "shuffle": "Shuffle (Aléatoire)",
    "borderspot": "Borderspot",
    "flagspot": "Flagspot",
    "moviespot": "Moviespot",
    "affichespot": "Affichespot",
    "songspot": "Songspot",
    "coverspot": "Coverspot",
    "wordspot": "Wordspot",
    "cluespot": "Cluespot",
    "spellspot": "Spellspot",
    "factspot": "Factspot",
    "colorspot": "Colorspot",
    "countspot": "Countspot",
    "rankspot": "Rankspot",
    "ricochet": "Ricochet",
    "gamedle": "Gamedle",
    "animedle": "Animedle",
}


def pick_next_shuffle_game(room: Room) -> str:
    if not room.shuffle_bag:
        bag = list(ALL_PLAYABLE_GAMES)
        random.shuffle(bag)
        if len(bag) > 1 and bag[-1] == room.game_type:
            bag[0], bag[-1] = bag[-1], bag[0]
        room.shuffle_bag = bag
    return room.shuffle_bag.pop()


def normalize_game_type(raw: str | None) -> str:
    val = str(raw or "").strip().lower()
    if val in ("shuffle", "random", "aleatoire"):
        return "shuffle"
    if val in ("affichespot", "moviespot", "borderspot"):
        return val
    if val in ("flagspot", "flagments"):
        return "flagspot"
    if val in EXTRA_GAME_TYPES:
        return val
    return "borderspot"


def sanitize_color(raw: str | None) -> str:
    val = str(raw or "").strip().lower()
    return val if val in ALLOWED_COLORS else "#3b82f6"


def generate_room_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(50):
        code = "".join(random.choice(alphabet) for _ in range(4))
        if code not in ROOMS:
            return code
    return "".join(random.choice(alphabet) for _ in range(6))


def country_payload(code: str, status: str | None = None) -> dict[str, Any]:
    c = BORDER_GRAPH.countries[code]
    out: dict[str, Any] = {
        "code": c.code,
        "iso3": c.iso3,
        "name_fr": c.name_fr,
        "name_en": c.name_en,
        "region": c.region,
        "pin": list(MICROSTATE_PINS[c.code]) if c.code in MICROSTATE_PINS else None,
    }
    if status is not None:
        out["status"] = status
    return out


def next_moviespot_diff(room: Room) -> str:
    if room.moviespot_difficulty_mode in TRAILER_DIFFICULTY_ORDER:
        return room.moviespot_difficulty_mode
    return TRAILER_DIFFICULTY_ORDER[room.moviespot_round_index % len(TRAILER_DIFFICULTY_ORDER)]


def next_flag_diff(room: Room) -> str:
    if room.flag_difficulty_mode in FLAG_DIFFICULTY_ORDER:
        return room.flag_difficulty_mode
    return FLAG_DIFFICULTY_ORDER[room.flag_round_index % len(FLAG_DIFFICULTY_ORDER)]


def serialize_room_for_player(room: Room, viewer_id: str) -> dict[str, Any]:
    viewer = room.players.get(viewer_id)
    now = time.time()
    players_list = []
    for p in sorted(room.players.values(), key=lambda x: (-x.total_score, x.name.lower())):
        players_list.append({
            "id": p.player_id,
            "name": p.name,
            "color": p.color,
            "is_host": p.player_id == room.host_id,
            "total_score": p.total_score,
            "rounds_won": p.rounds_won,
            "round_score": p.round_score,
            "solved": p.solved,
            "gave_up": p.gave_up,
            "solve_time_ms": p.solve_time_ms,
            "errors": p.errors,
            "detours": p.detours,
            "steps_count": len(p.visited),
            "attempts_count": len(p.attempts),
            "clue_stage": p.clue_stage,
            "peeks_count": len(p.flag_peeks),
            "revealed_pct": p.flag_revealed_pct,
            "extra_summary": {
                "color_accuracy": p.extra.get("color_accuracy"),
                "count_diff": p.extra.get("count_diff") if room.phase == "round_over" else None,
                "word_rows": len(p.extra.get("word_rows", [])),
                "fact_done": len(p.extra.get("fact_answers", [])),
                "fact_ok": sum(1 for a in p.extra.get("fact_answers", []) if a.get("correct")),
                "clue_best": max((g["warmth"] for g in p.extra.get("clue_guesses", [])), default=0.0),
                "rank_placed": sum(1 for s in (p.extra.get("rank_slots") or []) if s is not None),
                "ricochet_shots": p.extra.get("ricochet_shots", 0),
                "ricochet_blocks_left": p.extra.get("ricochet_blocks_left"),
            },
        })

    if room.game_type == "moviespot":
        cur_diff = room.moviespot_difficulty
        cur_diff_label = TRAILER_DIFFICULTY_LABELS.get(cur_diff, "Facile")
        next_diff_key = next_moviespot_diff(room)
        next_diff_label = TRAILER_DIFFICULTY_LABELS.get(next_diff_key, "Facile")
    elif room.game_type == "flagspot":
        cur_diff = room.flag_difficulty
        cur_diff_label = FLAG_DIFFICULTY_LABELS.get(cur_diff, "Facile")
        next_diff_key = next_flag_diff(room)
        next_diff_label = FLAG_DIFFICULTY_LABELS.get(next_diff_key, "Facile")
    elif room.game_type == "animedle":
        ad_mode = room.extra_meta.get("animedle_difficulty_mode", "auto")
        cur_diff = room.extra.get("difficulty", "easy")
        cur_diff_label = ANIME_DIFFICULTY_LABELS.get(cur_diff, "Facile")
        if ad_mode in ANIME_DIFFICULTY_ORDER:
            next_diff_key = ad_mode
        else:
            next_diff_key = ANIME_DIFFICULTY_ORDER[room.extra_meta.get("animedle_round_index", 0) % len(ANIME_DIFFICULTY_ORDER)]
        next_diff_label = ANIME_DIFFICULTY_LABELS.get(next_diff_key, "Facile")
    else:
        cur_diff = room.difficulty
        cur_diff_label = DIFFICULTY_LABELS.get(cur_diff, "Facile")
        next_diff_key = DIFFICULTY_ORDER[room.border_round_index % len(DIFFICULTY_ORDER)]
        next_diff_label = DIFFICULTY_LABELS.get(next_diff_key, "Facile")

    payload: dict[str, Any] = {
        "type": "room_state",
        "code": room.code,
        "game_type": room.game_type,
        "game_label": GAME_LABELS.get(room.game_type, room.game_type),
        "shuffle_mode": room.shuffle_mode,
        "selected_mode": "shuffle" if room.shuffle_mode else room.game_type,
        "difficulty": cur_diff,
        "difficulty_label": cur_diff_label,
        "next_difficulty": next_diff_key,
        "next_difficulty_label": next_diff_label,
        "moviespot_difficulty_mode": room.moviespot_difficulty_mode,
        "flag_difficulty_mode": room.flag_difficulty_mode,
        "animedle_difficulty_mode": room.extra_meta.get("animedle_difficulty_mode", "auto"),
        "phase": room.phase,
        "round_number": room.round_number,
        "round_token": room.round_token,
        "host_id": room.host_id,
        "you_id": viewer_id,
        "players": players_list,
        "first_solver_id": room.first_solver_id,
        "countdown_remaining_sec": max(0, int(room.finish_deadline - now)) if room.finish_deadline else None,
        "elapsed_sec": max(0, int(now - room.round_started_at)) if room.phase == "playing" else 0,
    }

    if room.game_type == "borderspot" and room.phase in ("playing", "round_over") and room.border_start:
        optimal_hops = max(1, len(room.border_optimal_path) - 2)
        my_visited = viewer.visited if viewer else []
        border_data: dict[str, Any] = {
            "start": country_payload(room.border_start),
            "end": country_payload(room.border_end),
            "optimal_hops": optimal_hops,
            "max_guesses": room.border_max_guesses,
            "my_visited": [country_payload(item["code"], item["status"]) for item in my_visited],
            "my_errors": viewer.errors if viewer else 0,
            "my_detours": viewer.detours if viewer else 0,
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
        }
        if room.phase == "round_over" or (viewer and (viewer.solved or viewer.gave_up)):
            border_data["optimal_path"] = [country_payload(c) for c in room.border_optimal_path]
        payload["borderspot"] = border_data

    if room.game_type == "affichespot" and room.phase in ("playing", "round_over") and room.movie_id is not None:
        movie = MOVIE_CATALOG.by_id.get(room.movie_id)
        if movie:
            reveal = room.phase == "round_over" or (viewer is not None and (viewer.solved or viewer.gave_up))
            stage = 0 if reveal else (viewer.clue_stage if viewer else 1)
            affiche_data: dict[str, Any] = {
                "max_attempts": 6,
                "stage": stage,
                "poster_url": f"/api/poster/{room.code}/{room.round_token}/{stage}",
                "clues": MOVIE_CATALOG.clues_for_stage(movie, 6 if reveal else stage),
                "my_attempts": viewer.attempts if viewer else [],
                "my_solved": viewer.solved if viewer else False,
                "my_gave_up": viewer.gave_up if viewer else False,
                "nobody_found": room.phase == "round_over" and all(not p.solved for p in room.players.values()),
            }
            if reveal:
                affiche_data["answer"] = {
                    "title_fr": movie.title_fr,
                    "title_en": movie.title_en,
                    "year": movie.year,
                    "director": movie.director,
                    "genres": movie.genres,
                    "runtime": movie.runtime,
                    "cast": movie.cast,
                    "tagline": movie.tagline,
                }
            payload["affichespot"] = affiche_data

    if room.game_type == "moviespot" and room.phase in ("playing", "round_over") and room.movie_id is not None:
        movie = MOVIE_CATALOG.by_id.get(room.movie_id)
        if movie:
            reveal = room.phase == "round_over" or (viewer is not None and (viewer.solved or viewer.gave_up))
            stage = min(max(viewer.clue_stage if viewer else 1, 1), len(TRAILER_CLUE_SECONDS))
            allowed_sec = TRAILER_CLUE_SECONDS[stage - 1]
            next_sec = TRAILER_CLUE_SECONDS[stage] if stage < len(TRAILER_CLUE_SECONDS) else None
            mv_data: dict[str, Any] = {
                "youtube_id": movie.youtube_id,
                "start_seconds": movie.trailer_start,
                "clue_steps": list(TRAILER_CLUE_SECONDS),
                "max_attempts": len(TRAILER_CLUE_SECONDS),
                "stage": stage,
                "allowed_sec": allowed_sec,
                "next_sec": next_sec,
                "difficulty": room.moviespot_difficulty,
                "difficulty_label": TRAILER_DIFFICULTY_LABELS.get(room.moviespot_difficulty, "Moyen"),
                "my_attempts": viewer.attempts if viewer else [],
                "my_solved": viewer.solved if viewer else False,
                "my_gave_up": viewer.gave_up if viewer else False,
                "reveal": reveal,
                "can_replace_broken": room.phase == "playing" and room.first_solver_id is None,
                "nobody_found": room.phase == "round_over" and all(not p.solved for p in room.players.values()),
            }
            if reveal:
                mv_data["poster_url"] = f"/api/poster/{room.code}/{room.round_token}/0"
                mv_data["answer"] = {
                    "title_fr": movie.title_fr,
                    "title_en": movie.title_en,
                    "year": movie.year,
                    "director": movie.director,
                    "genres": movie.genres,
                    "runtime": movie.runtime,
                    "cast": movie.cast,
                    "tagline": movie.tagline,
                }
            payload["moviespot"] = mv_data

    if room.game_type == "flagspot" and room.phase in ("playing", "round_over") and room.flag_code:
        flag = FLAG_CATALOG.by_code.get(room.flag_code)
        if flag:
            reveal = room.phase == "round_over" or (viewer is not None and (viewer.solved or viewer.gave_up))
            peeks = viewer.flag_peeks if viewer else []
            revealed_pct = 100.0 if reveal else (viewer.flag_revealed_pct if viewer else 0.0)
            wrong_count = sum(1 for a in (viewer.attempts if viewer else []) if not a.get("correct"))
            next_r_px = peek_radius_for_index(len(peeks))
            flag_url = (
                f"/api/flag/{room.code}/{room.round_token}/reveal/0"
                if reveal
                else f"/api/flag/{room.code}/{room.round_token}/{viewer_id}/{len(peeks)}"
            )
            fs_data: dict[str, Any] = {
                "max_attempts": FLAG_MAX_ATTEMPTS,
                "peeks_count": len(peeks),
                "revealed_pct": revealed_pct,
                "next_radius_px": next_r_px,
                "next_radius_norm": round(next_r_px / FLAG_CANVAS_W, 4),
                "canvas_w": FLAG_CANVAS_W,
                "canvas_h": FLAG_CANVAS_H,
                "potential_score": compute_flag_score(len(peeks), viewer.flag_revealed_pct if viewer else 0.0, wrong_count),
                "first_peek_free": len(peeks) == 0,
                "fully_revealed": (viewer.flag_revealed_pct if viewer else 0.0) >= 99.5,
                "flag_url": flag_url,
                "difficulty": room.flag_difficulty,
                "difficulty_label": FLAG_DIFFICULTY_LABELS.get(room.flag_difficulty, "Facile"),
                "my_attempts": viewer.attempts if viewer else [],
                "my_solved": viewer.solved if viewer else False,
                "my_gave_up": viewer.gave_up if viewer else False,
                "reveal": reveal,
                "nobody_found": room.phase == "round_over" and all(not p.solved for p in room.players.values()),
            }
            if reveal:
                fs_data["answer"] = {
                    "code": flag.code,
                    "name_fr": flag.name_fr,
                    "name_en": flag.name_en,
                    "region": flag.region,
                    "capital": flag.capital,
                }
            payload["flagspot"] = fs_data

    serialize_extra_for_player(room, viewer, payload)
    return payload


async def broadcast_room(room: Room) -> None:
    room.last_activity = time.time()
    dead: list[str] = []
    for pid, player in list(room.players.items()):
        try:
            await player.ws.send_json(serialize_room_for_player(room, pid))
        except Exception:
            dead.append(pid)
    for pid in dead:
        room.players.pop(pid, None)
    if room.players and room.host_id not in room.players:
        room.host_id = next(iter(room.players))


async def send_toast(player: PlayerState, level: str, text: str) -> None:
    try:
        await player.ws.send_json({"type": "toast", "level": level, "text": text})
    except Exception:
        pass


async def broadcast_event(room: Room, level: str, text: str) -> None:
    for p in list(room.players.values()):
        await send_toast(p, level, text)


def cancel_room_timer(room: Room) -> None:
    if room.timer_task and not room.timer_task.done():
        room.timer_task.cancel()
    room.timer_task = None
    room.finish_deadline = None


async def schedule_finish_countdown(room: Room, seconds: int) -> None:
    cancel_room_timer(room)
    room.finish_deadline = time.time() + seconds

    async def _wait_and_end() -> None:
        try:
            await asyncio.sleep(seconds)
            if room.phase == "playing":
                await conclude_round(room)
        except asyncio.CancelledError:
            pass

    room.timer_task = asyncio.create_task(_wait_and_end())


async def conclude_round(room: Room) -> None:
    cancel_room_timer(room)
    room.phase = "round_over"
    if room.game_type == "rankspot" and all(p.round_score == 0 for p in room.players.values()):
        rankings = {pid: p.extra.get("rank_slots", []) for pid, p in room.players.items()}
        scores = score_rank_consensus(rankings)
        for pid, sc in scores.items():
            if pid in room.players:
                room.players[pid].round_score = sc
                room.players[pid].total_score += sc
    solvers = [p for p in room.players.values() if p.solved]
    if solvers:
        winner = max(solvers, key=lambda x: (x.round_score, -(x.solve_time_ms or 999_999)))
        winner.rounds_won += 1
    await broadcast_room(room)


def check_all_players_done(room: Room) -> bool:
    return bool(room.players) and all(p.solved or p.gave_up for p in room.players.values())


async def start_new_round(room: Room, replace_broken: bool = False) -> None:
    cancel_room_timer(room)
    if not replace_broken:
        room.round_number += 1
        if room.shuffle_mode:
            room.game_type = pick_next_shuffle_game(room)
    room.round_token = secrets.token_urlsafe(8)
    room.round_started_at = time.time()
    room.first_solver_id = None
    room.phase = "playing"

    for p in room.players.values():
        p.reset_for_round()

    shuffle_diff_note = ""
    if room.game_type == "borderspot":
        if room.shuffle_mode:
            room.difficulty = random.choice(DIFFICULTY_ORDER)
            shuffle_diff_note = DIFFICULTY_LABELS.get(room.difficulty, "")
        else:
            room.difficulty = DIFFICULTY_ORDER[room.border_round_index % len(DIFFICULTY_ORDER)]
            room.border_round_index += 1

        s, e, path = BORDER_GRAPH.pick_fun_round(difficulty=room.difficulty, exclude_pairs=room.used_border_pairs)
        room.border_start = s
        room.border_end = e
        room.border_optimal_path = path
        room.border_max_guesses = BORDER_GRAPH.max_guesses_for_hops(max(1, len(path) - 2))
        room.used_border_pairs.add((s, e))
        if len(room.used_border_pairs) > 500:
            room.used_border_pairs.clear()

    elif room.game_type == "moviespot":
        if replace_broken and room.movie_id is not None:
            room.broken_trailer_ids.add(room.movie_id)
        else:
            if room.shuffle_mode:
                room.moviespot_difficulty = random.choice(TRAILER_DIFFICULTY_ORDER)
                shuffle_diff_note = TRAILER_DIFFICULTY_LABELS.get(room.moviespot_difficulty, "")
            elif room.moviespot_difficulty_mode in TRAILER_DIFFICULTY_ORDER:
                room.moviespot_difficulty = room.moviespot_difficulty_mode
            else:
                room.moviespot_difficulty = TRAILER_DIFFICULTY_ORDER[
                    room.moviespot_round_index % len(TRAILER_DIFFICULTY_ORDER)
                ]
                room.moviespot_round_index += 1

        exclude = room.used_trailer_ids | room.broken_trailer_ids
        movie = MOVIE_CATALOG.pick_random_trailer(
            difficulty=room.moviespot_difficulty,
            exclude_ids=exclude,
        )
        room.movie_id = movie.id
        room.used_trailer_ids.add(movie.id)
        usable = max(1, len(MOVIE_CATALOG.trailer_movies) - len(room.broken_trailer_ids))
        if len(room.used_trailer_ids) >= usable:
            room.used_trailer_ids.clear()

    elif room.game_type == "flagspot":
        if room.shuffle_mode:
            room.flag_difficulty = random.choice(FLAG_DIFFICULTY_ORDER)
            shuffle_diff_note = FLAG_DIFFICULTY_LABELS.get(room.flag_difficulty, "")
        elif room.flag_difficulty_mode in FLAG_DIFFICULTY_ORDER:
            room.flag_difficulty = room.flag_difficulty_mode
        else:
            room.flag_difficulty = FLAG_DIFFICULTY_ORDER[room.flag_round_index % len(FLAG_DIFFICULTY_ORDER)]
            room.flag_round_index += 1

        flag = FLAG_CATALOG.pick_random(difficulty=room.flag_difficulty, exclude_codes=room.used_flag_codes)
        room.flag_code = flag.code
        room.used_flag_codes.add(flag.code)
        if len(room.used_flag_codes) >= len(FLAG_CATALOG.flags):
            room.used_flag_codes.clear()

    elif room.game_type in EXTRA_GAME_TYPES:
        init_extra_round(room, random_difficulty=room.shuffle_mode)
        if room.shuffle_mode and room.extra.get("difficulty_label"):
            shuffle_diff_note = str(room.extra["difficulty_label"])

    else:
        movie = MOVIE_CATALOG.pick_random(exclude_ids=room.used_movie_ids)
        room.movie_id = movie.id
        room.used_movie_ids.add(movie.id)
        if len(room.used_movie_ids) >= len(MOVIE_CATALOG.movies):
            room.used_movie_ids.clear()

    if room.shuffle_mode and not replace_broken:
        g_name = GAME_LABELS.get(room.game_type, room.game_type)
        suffix = f" ({shuffle_diff_note})" if shuffle_diff_note else ""
        await broadcast_event(room, "info", f"Shuffle : {g_name}{suffix}")

    await broadcast_room(room)


async def handle_borderspot_guess(room: Room, player: PlayerState, raw_guess: str) -> None:
    if room.phase != "playing" or player.solved or player.gave_up:
        return

    country = BORDER_GRAPH.resolve_country(raw_guess)
    if country is None:
        await send_toast(player, "warn", f"Pays inconnu : « {raw_guess} »")
        return

    if country.code in (room.border_start, room.border_end):
        await send_toast(player, "info", f"{country.name_fr} est déjà le départ ou l'arrivée.")
        return

    already_codes = {item["code"] for item in player.visited}
    if country.code in already_codes:
        await send_toast(player, "info", f"{country.name_fr} a déjà été proposé.")
        return

    status = BORDER_GRAPH.evaluate_guess(room.border_start, room.border_end, already_codes, country.code)
    player.visited.append({"code": country.code, "status": status})
    if status == "wave":
        player.detours += 1
    elif status == "cross":
        player.errors += 1

    all_guessed = {item["code"] for item in player.visited}

    if BORDER_GRAPH.is_connected_to_target(all_guessed, room.border_start, room.border_end):
        elapsed_ms = int((time.time() - room.round_started_at) * 1000)
        player.solved = True
        player.solve_time_ms = elapsed_ms

        is_first = room.first_solver_id is None
        if is_first:
            room.first_solver_id = player.player_id

        optimal_hops = max(1, len(room.border_optimal_path) - 2)
        speed_bonus = max(0, 500 - int(elapsed_ms / 180))
        first_bonus = 200 if (is_first and len(room.players) > 1) else 0
        perfect_bonus = 200 if len(player.visited) <= optimal_hops else 0
        penalty = player.errors * 150 + player.detours * 50
        score = max(100, 1000 + speed_bonus + first_bonus + perfect_bonus - penalty)

        player.round_score = score
        player.total_score += score

        sec = elapsed_ms / 1000.0
        perfect_tag = " — Parfait" if perfect_bonus > 0 else ""
        await broadcast_event(
            room,
            "success",
            f"{player.name} a relié la route en {sec:.1f}s ({len(player.visited)} essais, +{score} pts){perfect_tag}",
        )

        if check_all_players_done(room):
            await conclude_round(room)
        else:
            if is_first:
                await schedule_finish_countdown(room, 20)
            await broadcast_room(room)
        return

    if status == "tick":
        await send_toast(player, "success", f"✓ {country.name_fr} — Sur la route la plus courte")
    elif status == "wave":
        await send_toast(player, "warn", f"~ {country.name_fr} — Petit détour (-50 pts)")
    else:
        await send_toast(player, "error", f"✕ {country.name_fr} — Hors-route (-150 pts)")

    if len(player.visited) >= room.border_max_guesses:
        player.gave_up = True
        await send_toast(player, "error", f"Limite atteinte ({room.border_max_guesses}/{room.border_max_guesses}) — solution affichée en bleu")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            await broadcast_room(room)
        return

    await broadcast_room(room)


async def handle_affichespot_guess(room: Room, player: PlayerState, raw_guess: str, skip: bool = False) -> None:
    if room.phase != "playing" or player.solved or player.gave_up or room.movie_id is None:
        return
    movie = MOVIE_CATALOG.by_id.get(room.movie_id)
    if not movie:
        return

    if skip:
        player.attempts.append({"guess": "Indice suivant", "correct": False})
    else:
        guess_clean = raw_guess.strip()
        if not guess_clean:
            return
        if MOVIE_CATALOG.matches_guess(movie, guess_clean):
            elapsed_ms = int((time.time() - room.round_started_at) * 1000)
            attempt_num = len(player.attempts) + 1
            player.attempts.append({"guess": movie.title_fr, "correct": True})
            player.solved = True
            player.solve_time_ms = elapsed_ms

            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id

            attempt_scores = {1: 1000, 2: 850, 3: 700, 4: 550, 5: 400, 6: 250}
            base = attempt_scores.get(attempt_num, 250)
            first_bonus = 250 if (is_first and len(room.players) > 1) else 0
            score = base + first_bonus

            player.round_score = score
            player.total_score += score

            await broadcast_event(
                room,
                "success",
                f"{player.name} a trouvé en {attempt_num}/6 essai(s) (+{score} pts)",
            )
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 12)
                await broadcast_room(room)
            return
        else:
            player.attempts.append({"guess": guess_clean, "correct": False})
            await send_toast(player, "error", f"Non : « {guess_clean} » — nouvel indice débloqué")

    if len(player.attempts) >= 6:
        player.gave_up = True
        await send_toast(player, "warn", "Plus d'essais pour cette manche")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            await broadcast_room(room)
    else:
        player.clue_stage = min(6, len(player.attempts) + 1)
        await broadcast_room(room)


async def handle_moviespot_guess(room: Room, player: PlayerState, raw_guess: str, skip: bool = False) -> None:
    if room.phase != "playing" or player.solved or player.gave_up or room.movie_id is None:
        return
    movie = MOVIE_CATALOG.by_id.get(room.movie_id)
    if not movie:
        return

    max_stages = len(TRAILER_CLUE_SECONDS)
    cur_stage = min(max(player.clue_stage, 1), max_stages)
    cur_sec = TRAILER_CLUE_SECONDS[cur_stage - 1]

    if skip:
        if cur_stage >= max_stages:
            player.gave_up = True
            await send_toast(player, "warn", "Dernier indice atteint — réponse révélée")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                await broadcast_room(room)
            return
        next_sec = TRAILER_CLUE_SECONDS[cur_stage]
        player.attempts.append({
            "guess": f"Indice suivant ({next_sec}s)",
            "correct": False,
            "skipped": True,
            "stage_sec": cur_sec,
        })
        player.clue_stage = cur_stage + 1
        await send_toast(player, "info", f"Extrait débloqué : {next_sec} secondes")
        await broadcast_room(room)
        return

    guess_clean = raw_guess.strip()
    if not guess_clean:
        return

    if MOVIE_CATALOG.matches_guess(movie, guess_clean):
        elapsed_ms = int((time.time() - room.round_started_at) * 1000)
        player.attempts.append({"guess": movie.title_fr, "correct": True, "stage_sec": cur_sec})
        player.solved = True
        player.solve_time_ms = elapsed_ms

        is_first = room.first_solver_id is None
        if is_first:
            room.first_solver_id = player.player_id

        stage_scores = {1: 1200, 2: 900, 3: 650, 4: 400}
        base = stage_scores.get(cur_stage, 400)
        first_bonus = 250 if (is_first and len(room.players) > 1) else 0
        score = base + first_bonus

        player.round_score = score
        player.total_score += score

        await broadcast_event(
            room,
            "success",
            f"{player.name} a trouvé avec l'extrait de {cur_sec}s (+{score} pts)",
        )
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            if is_first:
                await schedule_finish_countdown(room, 15)
            await broadcast_room(room)
        return

    # Wrong guess
    player.attempts.append({"guess": guess_clean, "correct": False, "stage_sec": cur_sec})
    if len(player.attempts) >= max_stages or cur_stage >= max_stages:
        player.gave_up = True
        await send_toast(player, "warn", f"Non : « {guess_clean} » — plus d'essais, réponse révélée")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            await broadcast_room(room)
    else:
        next_sec = TRAILER_CLUE_SECONDS[cur_stage]
        player.clue_stage = cur_stage + 1
        await send_toast(player, "error", f"Non : « {guess_clean} » — extrait {next_sec}s débloqué")
        await broadcast_room(room)


async def handle_flag_peek(room: Room, player: PlayerState, raw_x: Any, raw_y: Any) -> None:
    if room.phase != "playing" or player.solved or player.gave_up or not room.flag_code:
        return
    if player.flag_revealed_pct >= 99.5 or len(player.flag_peeks) >= 24:
        return
    try:
        x = max(0.0, min(1.0, float(raw_x)))
        y = max(0.0, min(1.0, float(raw_y)))
    except (TypeError, ValueError):
        return

    radius = peek_radius_for_index(len(player.flag_peeks))
    player.flag_peeks.append({"x": round(x, 4), "y": round(y, 4), "r": radius})
    player.flag_revealed_pct = FLAG_CATALOG.compute_revealed_percent(player.flag_peeks)
    await broadcast_room(room)


async def handle_flag_guess(room: Room, player: PlayerState, raw_guess: str) -> None:
    if room.phase != "playing" or player.solved or player.gave_up or not room.flag_code:
        return
    target = FLAG_CATALOG.by_code.get(room.flag_code)
    if not target:
        return

    resolved = FLAG_CATALOG.resolve_flag(raw_guess)
    if resolved is None:
        await send_toast(player, "warn", f"Pays inconnu : « {raw_guess} »")
        return

    if any(a.get("code") == resolved.code for a in player.attempts):
        await send_toast(player, "info", f"{resolved.name_fr} a déjà été proposé.")
        return

    if resolved.code == target.code:
        elapsed_ms = int((time.time() - room.round_started_at) * 1000)
        wrong_count = sum(1 for a in player.attempts if not a.get("correct"))
        player.attempts.append({"guess": target.name_fr, "code": target.code, "correct": True})
        player.solved = True
        player.solve_time_ms = elapsed_ms

        is_first = room.first_solver_id is None
        if is_first:
            room.first_solver_id = player.player_id

        base = compute_flag_score(len(player.flag_peeks), player.flag_revealed_pct, wrong_count)
        first_bonus = 150 if (is_first and len(room.players) > 1) else 0
        score = base + first_bonus

        player.round_score = score
        player.total_score += score

        await broadcast_event(
            room,
            "success",
            f"{player.name} a trouvé ({player.flag_revealed_pct:.1f}% révélé, +{score} pts)",
        )
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            if is_first:
                await schedule_finish_countdown(room, 15)
            await broadcast_room(room)
        return

    # Wrong country guess
    player.attempts.append({"guess": resolved.name_fr, "code": resolved.code, "correct": False})
    remaining = FLAG_MAX_ATTEMPTS - len(player.attempts)
    if remaining <= 0:
        player.gave_up = True
        await send_toast(player, "error", f"Non : {resolved.name_fr} — plus d'essais ({FLAG_MAX_ATTEMPTS}/{FLAG_MAX_ATTEMPTS})")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            await broadcast_room(room)
    else:
        await send_toast(player, "error", f"Non : {resolved.name_fr} (-100 pts, {remaining} essai(s) restant(s))")
        await broadcast_room(room)


# --- HTTP Endpoints ---

@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "rooms": len(ROOMS),
        "countries": len(BORDER_GRAPH.countries),
        "movies": len(MOVIE_CATALOG.movies),
        "trailers": len(MOVIE_CATALOG.trailer_movies),
        "flags": len(FLAG_CATALOG.flags),
        "tracks": len(MUSIC_CATALOG.tracks),
        "facts": len(FACTS),
        "wordspot_words": len(WORDSPOT_SECRETS),
        "spell_words": len(SPELL_WORDS),
        "clue_worlds": len(CLUE_WORLDS),
        "rank_categories": len(RANK_CATEGORIES),
        "gamedle_games": len(GAMEDLE_CATALOG.games),
        "animes": len(ANIME_CATALOG.animes),
    }


@app.get("/api/catalog/countries")
async def catalog_countries() -> list[dict]:
    return BORDER_GRAPH.serialize_catalog()


@app.get("/api/catalog/movies")
async def catalog_movies() -> list[dict]:
    return MOVIE_CATALOG.serialize_autocomplete()


@app.get("/api/catalog/flags")
async def catalog_flags() -> list[dict]:
    return FLAG_CATALOG.serialize_autocomplete()


@app.get("/api/catalog/songs")
async def catalog_songs() -> list[dict]:
    return MUSIC_CATALOG.serialize_songs_autocomplete()


@app.get("/api/catalog/albums")
async def catalog_albums() -> list[dict]:
    return MUSIC_CATALOG.serialize_albums_autocomplete()


@app.get("/api/catalog/gamedle")
async def catalog_gamedle() -> list[dict]:
    return GAMEDLE_CATALOG.serialize_autocomplete()


@app.get("/api/catalog/animes")
async def catalog_animes() -> list[dict]:
    return ANIME_CATALOG.serialize_autocomplete()


@app.get("/api/anime_still/{room_code}/{round_token}/{viewer_id}/{slot}")
async def get_anime_still(room_code: str, round_token: str, viewer_id: str, slot: int) -> Response:
    room = ROOMS.get(room_code.upper())
    if not room or room.round_token != round_token or room.game_type != "animedle":
        raise HTTPException(status_code=404, detail="Screenshot introuvable")
    stills = room.extra.get("stills") or []
    if not stills:
        raise HTTPException(status_code=404, detail="Aucun screenshot")
    if viewer_id == "reveal":
        can_reveal = room.phase == "round_over" or any(p.solved or p.gave_up for p in room.players.values())
        max_slot = len(stills) if can_reveal else 1
    else:
        player = room.players.get(viewer_id)
        if not player:
            raise HTTPException(status_code=404, detail="Joueur introuvable")
        reveal = room.phase == "round_over" or player.solved or player.gave_up
        max_slot = len(stills) if reveal else max(1, min(player.clue_stage, len(stills)))
    safe_slot = max(1, min(slot, max_slot))
    url = stills[safe_slot - 1]
    data = await asyncio.to_thread(fetch_anime_image_bytes, url)
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


@app.get("/api/anime_cover/{room_code}/{round_token}")
async def get_anime_cover(room_code: str, round_token: str) -> Response:
    room = ROOMS.get(room_code.upper())
    if not room or room.round_token != round_token or room.game_type != "animedle":
        raise HTTPException(status_code=404, detail="Visuel introuvable")
    can_reveal = room.phase == "round_over" or any(p.solved or p.gave_up for p in room.players.values())
    if not can_reveal:
        raise HTTPException(status_code=403, detail="Anime non révélé")
    anime = ANIME_CATALOG.by_id.get(room.extra.get("anime_id"))
    if not anime:
        raise HTTPException(status_code=404, detail="Anime introuvable")
    data = await asyncio.to_thread(fetch_anime_image_bytes, anime.cover_url)
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=300"})


@app.get("/api/song/{room_code}/{round_token}")
async def get_song_audio(room_code: str, round_token: str) -> Response:
    room = ROOMS.get(room_code.upper())
    if not room or room.round_token != round_token or room.game_type != "songspot":
        raise HTTPException(status_code=404, detail="Audio introuvable")
    track = MUSIC_CATALOG.by_id.get(room.extra.get("track_id"))
    if not track:
        raise HTTPException(status_code=404, detail="Morceau introuvable")
    data = await MUSIC_CATALOG.get_audio_bytes(track)
    if not data:
        raise HTTPException(status_code=502, detail="Extrait audio indisponible")
    return Response(content=data, media_type="audio/mp4", headers={"Cache-Control": "no-store"})


@app.get("/api/cover/{room_code}/{round_token}/{stage}")
async def get_cover_image(room_code: str, round_token: str, stage: int) -> Response:
    room = ROOMS.get(room_code.upper())
    if not room or room.round_token != round_token or room.game_type not in ("coverspot", "songspot"):
        raise HTTPException(status_code=404, detail="Pochette introuvable")
    track = MUSIC_CATALOG.by_id.get(room.extra.get("track_id"))
    if not track:
        raise HTTPException(status_code=404, detail="Album introuvable")
    safe_stage = max(0, min(stage, 6))
    if safe_stage == 0 and room.phase == "playing" and not any(p.solved or p.gave_up for p in room.players.values()):
        safe_stage = 1
    data = await MUSIC_CATALOG.get_cover_bytes(track, safe_stage)
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/spell_audio/{room_code}/{round_token}")
async def get_spell_audio(room_code: str, round_token: str) -> Response:
    room = ROOMS.get(room_code.upper())
    if not room or room.round_token != round_token or room.game_type != "spellspot":
        raise HTTPException(status_code=404, detail="Audio introuvable")
    sw = SPELL_BY_ID.get(room.extra.get("spell_id"))
    if not sw:
        raise HTTPException(status_code=404, detail="Mot introuvable")
    data = await get_spell_audio_bytes(sw)
    if not data:
        raise HTTPException(status_code=502, detail="Synthèse vocale indisponible")
    return Response(content=data, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/flag/{room_code}/{round_token}/{viewer_id}/{rev}")
async def get_flag_image(room_code: str, round_token: str, viewer_id: str, rev: int) -> Response:
    room = ROOMS.get(room_code.upper())
    if not room or room.round_token != round_token or not room.flag_code:
        raise HTTPException(status_code=404, detail="Drapeau introuvable")
    if viewer_id == "reveal":
        can_reveal = room.phase == "round_over" or any(p.solved or p.gave_up for p in room.players.values())
        data = FLAG_CATALOG.render_flag_bytes(room.flag_code, [], reveal=can_reveal)
    else:
        player = room.players.get(viewer_id)
        if not player:
            raise HTTPException(status_code=404, detail="Joueur introuvable")
        reveal = room.phase == "round_over" or player.solved or player.gave_up
        data = FLAG_CATALOG.render_flag_bytes(room.flag_code, player.flag_peeks, reveal=reveal)
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/poster/{room_code}/{round_token}/{stage}")
async def get_poster(room_code: str, round_token: str, stage: int) -> Response:
    room = ROOMS.get(room_code.upper())
    if not room or room.round_token != round_token or room.movie_id is None:
        raise HTTPException(status_code=404, detail="Poster introuvable")
    movie = MOVIE_CATALOG.by_id.get(room.movie_id)
    if not movie:
        raise HTTPException(status_code=404, detail="Film introuvable")
    safe_stage = max(0, min(stage, 6))
    if safe_stage == 0 and room.phase == "playing" and not any(p.solved or p.gave_up for p in room.players.values()):
        safe_stage = 1
    data = await MOVIE_CATALOG.get_poster_bytes(movie, safe_stage)
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    player_id = secrets.token_hex(6)
    current_room: Room | None = None

    try:
        while True:
            msg = await ws.receive_json()
            action = msg.get("action")

            if action == "create_room":
                name = str(msg.get("name", "Joueur")).strip()[:20] or "Joueur"
                color = sanitize_color(msg.get("color"))
                game_type = normalize_game_type(msg.get("game_type"))

                code = generate_room_code()
                is_shuffle = game_type == "shuffle"
                room = Room(code=code, game_type=game_type, host_id=player_id, shuffle_mode=is_shuffle)
                player = PlayerState(player_id=player_id, name=name, color=color, ws=ws)
                room.players[player_id] = player
                ROOMS[code] = room
                current_room = room
                await broadcast_room(room)

            elif action == "join_room":
                code = str(msg.get("code", "")).strip().upper()
                name = str(msg.get("name", "Joueur")).strip()[:20] or "Joueur"
                color = sanitize_color(msg.get("color"))
                room = ROOMS.get(code)
                if not room:
                    await ws.send_json({"type": "error", "text": f"Room « {code} » introuvable."})
                    continue
                if len(room.players) >= 12:
                    await ws.send_json({"type": "error", "text": "La room est pleine (12 joueurs max)."})
                    continue

                player = PlayerState(player_id=player_id, name=name, color=color, ws=ws)
                room.players[player_id] = player
                current_room = room
                await broadcast_event(room, "info", f"{name} a rejoint la room")
                await broadcast_room(room)

            elif action == "switch_game" and current_room:
                if player_id != current_room.host_id:
                    continue
                new_gt = normalize_game_type(msg.get("game_type"))
                current_room.shuffle_mode = new_gt == "shuffle"
                current_room.game_type = new_gt
                current_room.phase = "lobby"
                cancel_room_timer(current_room)
                await broadcast_room(current_room)

            elif action == "set_moviespot_difficulty" and current_room:
                if player_id != current_room.host_id:
                    continue
                mode = str(msg.get("difficulty", "auto")).strip().lower()
                if mode == "auto" or mode in TRAILER_DIFFICULTY_ORDER:
                    current_room.moviespot_difficulty_mode = mode
                    await broadcast_room(current_room)

            elif action == "set_flag_difficulty" and current_room:
                if player_id != current_room.host_id:
                    continue
                mode = str(msg.get("difficulty", "auto")).strip().lower()
                if mode == "auto" or mode in FLAG_DIFFICULTY_ORDER:
                    current_room.flag_difficulty_mode = mode
                    await broadcast_room(current_room)

            elif action == "set_animedle_difficulty" and current_room:
                if player_id != current_room.host_id:
                    continue
                mode = str(msg.get("difficulty", "auto")).strip().lower()
                if mode == "auto" or mode in ANIME_DIFFICULTY_ORDER:
                    current_room.extra_meta["animedle_difficulty_mode"] = mode
                    await broadcast_room(current_room)

            elif action == "start_round" and current_room:
                if player_id == current_room.host_id or current_room.phase == "round_over":
                    await start_new_round(current_room)

            elif action == "skip_broken_trailer" and current_room and current_room.game_type == "moviespot":
                if current_room.phase == "playing" and current_room.first_solver_id is None:
                    await broadcast_event(current_room, "warn", "Trailer indisponible — chargement d'un autre film")
                    await start_new_round(current_room, replace_broken=True)

            elif action == "guess_border" and current_room and current_room.game_type == "borderspot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_borderspot_guess(current_room, player, str(msg.get("country", "")))

            elif action in ("guess_movie", "guess_affiche") and current_room and current_room.game_type == "affichespot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_affichespot_guess(current_room, player, str(msg.get("title", "")), skip=False)

            elif action in ("skip_movie_clue", "skip_affiche_clue") and current_room and current_room.game_type == "affichespot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_affichespot_guess(current_room, player, "", skip=True)

            elif action == "guess_moviespot" and current_room and current_room.game_type == "moviespot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_moviespot_guess(current_room, player, str(msg.get("title", "")), skip=False)

            elif action == "skip_moviespot_clue" and current_room and current_room.game_type == "moviespot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_moviespot_guess(current_room, player, "", skip=True)

            elif action == "flag_peek" and current_room and current_room.game_type == "flagspot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_flag_peek(current_room, player, msg.get("x"), msg.get("y"))

            elif action == "guess_flag" and current_room and current_room.game_type == "flagspot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_flag_guess(current_room, player, str(msg.get("country", "")))

            elif action == "give_up" and current_room:
                player = current_room.players.get(player_id)
                if player and current_room.phase == "playing" and not player.solved and not player.gave_up:
                    player.gave_up = True
                    await broadcast_event(current_room, "warn", f"{player.name} abandonne cette manche")
                    if check_all_players_done(current_room):
                        await conclude_round(current_room)
                    else:
                        await broadcast_room(current_room)

            elif action == "reset_scores" and current_room and player_id == current_room.host_id:
                for p in current_room.players.values():
                    p.total_score = 0
                    p.rounds_won = 0
                current_room.border_round_index = 0
                current_room.moviespot_round_index = 0
                current_room.flag_round_index = 0
                current_room.extra_meta.clear()
                await broadcast_room(current_room)

            elif current_room and current_room.game_type in EXTRA_GAME_TYPES:
                player = current_room.players.get(player_id)
                if player:
                    await handle_extra_action(
                        action=str(action or ""),
                        msg=msg,
                        room=current_room,
                        player=player,
                        send_toast=send_toast,
                        broadcast_event=broadcast_event,
                        broadcast_room=broadcast_room,
                        check_all_players_done=check_all_players_done,
                        conclude_round=conclude_round,
                        schedule_finish_countdown=schedule_finish_countdown,
                    )

    except WebSocketDisconnect:
        pass
    finally:
        if current_room and player_id in current_room.players:
            leaving = current_room.players.pop(player_id)
            if not current_room.players:
                cancel_room_timer(current_room)
                ROOMS.pop(current_room.code, None)
            else:
                if current_room.host_id == player_id:
                    current_room.host_id = next(iter(current_room.players))
                if current_room.phase == "playing" and check_all_players_done(current_room):
                    await conclude_round(current_room)
                else:
                    await broadcast_event(current_room, "info", f"{leaving.name} a quitté la room")
                    await broadcast_room(current_room)


STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
@app.get("/room/{room_code}")
async def serve_index(room_code: str = "") -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
