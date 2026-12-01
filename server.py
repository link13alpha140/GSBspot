"""
GSBspot — Real-time multiplayer party server (Borderspot + Moviespot).
Single FastAPI + WebSockets app ready for 1-click deployment on Render (HTTPS/WSS port 443).
"""
from __future__ import annotations

import asyncio
import pathlib
import random
import secrets
import string
import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from data.borders import BORDER_GRAPH, DIFFICULTY_RANGES, MICROSTATE_PINS
from data.movies import MOVIE_CATALOG

ROOT = pathlib.Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"

app = FastAPI(title="GSBspot", version="1.0.0")


@dataclass
class PlayerState:
    player_id: str
    name: str
    avatar: str
    ws: WebSocket
    total_score: int = 0
    rounds_won: int = 0
    # Per-round Borderspot state: list of {"code": "DE", "status": "tick"|"wave"|"cross"}
    visited: list[dict[str, str]] = field(default_factory=list)
    errors: int = 0       # off-course crosses (✕)
    detours: int = 0      # short-detour waves (~)
    # Per-round Moviespot state
    attempts: list[dict[str, Any]] = field(default_factory=list)
    clue_stage: int = 1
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
        self.solved = False
        self.gave_up = False
        self.solve_time_ms = None
        self.round_score = 0


@dataclass
class Room:
    code: str
    game_type: str  # "borderspot" | "moviespot"
    host_id: str
    difficulty: str = "medium"  # easy | medium | hard | expert | impossible
    players: dict[str, PlayerState] = field(default_factory=dict)
    phase: str = "lobby"  # "lobby" | "playing" | "round_over"
    round_number: int = 0
    round_token: str = ""
    round_started_at: float = 0.0
    finish_deadline: float | None = None
    first_solver_id: str | None = None
    # Borderspot round data
    border_start: str = ""
    border_end: str = ""
    border_optimal_path: list[str] = field(default_factory=list)
    border_max_guesses: int = 7
    used_border_pairs: set[tuple[str, str]] = field(default_factory=set)
    # Moviespot round data
    movie_id: int | None = None
    used_movie_ids: set[int] = field(default_factory=set)
    # Background grace timer task
    timer_task: asyncio.Task | None = None
    last_activity: float = field(default_factory=time.time)


ROOMS: dict[str, Room] = {}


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
        "flag": c.flag,
        "region": c.region,
        "pin": list(MICROSTATE_PINS[c.code]) if c.code in MICROSTATE_PINS else None,
    }
    if status is not None:
        out["status"] = status
    return out


def serialize_room_for_player(room: Room, viewer_id: str) -> dict[str, Any]:
    viewer = room.players.get(viewer_id)
    now = time.time()
    players_list = []
    for p in sorted(room.players.values(), key=lambda x: (-x.total_score, x.name.lower())):
        players_list.append({
            "id": p.player_id,
            "name": p.name,
            "avatar": p.avatar,
            "is_host": p.player_id == room.host_id,
            "total_score": p.total_score,
            "rounds_won": p.rounds_won,
            "round_score": p.round_score,
            "solved": p.solved,
            "gave_up": p.gave_up,
            "solve_time_ms": p.solve_time_ms,
            "errors": p.errors,
            "steps_count": len(p.visited),
            "attempts_count": len(p.attempts),
        })

    payload: dict[str, Any] = {
        "type": "room_state",
        "code": room.code,
        "game_type": room.game_type,
        "difficulty": room.difficulty,
        "phase": room.phase,
        "round_number": room.round_number,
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

    if room.game_type == "moviespot" and room.phase in ("playing", "round_over") and room.movie_id is not None:
        movie = MOVIE_CATALOG.by_id.get(room.movie_id)
        if movie:
            reveal = room.phase == "round_over" or (viewer is not None and (viewer.solved or viewer.gave_up))
            stage = 0 if reveal else (viewer.clue_stage if viewer else 1)
            movie_data: dict[str, Any] = {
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
                movie_data["answer"] = {
                    "title_fr": movie.title_fr,
                    "title_en": movie.title_en,
                    "year": movie.year,
                    "director": movie.director,
                    "genres": movie.genres,
                    "runtime": movie.runtime,
                    "cast": movie.cast,
                    "tagline": movie.tagline,
                }
            payload["moviespot"] = movie_data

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
    # Award round win crown to highest round_score among solvers
    solvers = [p for p in room.players.values() if p.solved]
    if solvers:
        winner = max(solvers, key=lambda x: (x.round_score, -(x.solve_time_ms or 999_999)))
        winner.rounds_won += 1
    await broadcast_room(room)


def check_all_players_done(room: Room) -> bool:
    return bool(room.players) and all(p.solved or p.gave_up for p in room.players.values())


async def start_new_round(room: Room) -> None:
    cancel_room_timer(room)
    room.round_number += 1
    room.round_token = secrets.token_urlsafe(8)
    room.round_started_at = time.time()
    room.first_solver_id = None
    room.phase = "playing"

    for p in room.players.values():
        p.reset_for_round()

    if room.game_type == "borderspot":
        s, e, path = BORDER_GRAPH.pick_fun_round(difficulty=room.difficulty, exclude_pairs=room.used_border_pairs)
        room.border_start = s
        room.border_end = e
        room.border_optimal_path = path
        room.border_max_guesses = BORDER_GRAPH.max_guesses_for_hops(max(1, len(path) - 2))
        room.used_border_pairs.add((s, e))
        if len(room.used_border_pairs) > 40:
            room.used_border_pairs.clear()
    else:
        movie = MOVIE_CATALOG.pick_random(exclude_ids=room.used_movie_ids)
        room.movie_id = movie.id
        room.used_movie_ids.add(movie.id)
        if len(room.used_movie_ids) >= len(MOVIE_CATALOG.movies):
            room.used_movie_ids.clear()

    await broadcast_room(room)


async def handle_borderspot_guess(room: Room, player: PlayerState, raw_guess: str) -> None:
    if room.phase != "playing" or player.solved or player.gave_up:
        return

    country = BORDER_GRAPH.resolve_country(raw_guess)
    if country is None:
        await send_toast(player, "warn", f"Pays inconnu : « {raw_guess} »")
        return

    if country.code in (room.border_start, room.border_end):
        await send_toast(player, "info", f"{country.flag} {country.name_fr} est déjà le départ ou l'arrivée !")
        return

    already_codes = {item["code"] for item in player.visited}
    if country.code in already_codes:
        await send_toast(player, "info", f"{country.flag} {country.name_fr} a déjà été proposé.")
        return

    # Authentic Borderspot rule: ANY country can be guessed anywhere between Start & Finish!
    # Classify as ✓ (tick: on shortest route), ~ (wave: short detour), or ✕ (cross: off course).
    status = BORDER_GRAPH.evaluate_guess(room.border_start, room.border_end, already_codes, country.code)
    player.visited.append({"code": country.code, "status": status})
    if status == "wave":
        player.detours += 1
    elif status == "cross":
        player.errors += 1

    all_guessed = {item["code"] for item in player.visited}

    # Check if Start and Finish are now connected by land through guessed countries!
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
        perfect_tag = " ✨ Parfait !" if perfect_bonus > 0 else ""
        await broadcast_event(
            room,
            "success",
            f"🏁 {player.avatar} {player.name} a relié la route en {sec:.1f}s ({len(player.visited)} essais, +{score} pts){perfect_tag}",
        )

        if check_all_players_done(room):
            await conclude_round(room)
        else:
            if is_first:
                await schedule_finish_countdown(room, 20)
            await broadcast_room(room)
        return

    # Feedback toast per official Borderspot icons
    if status == "tick":
        await send_toast(player, "success", f"✓ {country.flag} {country.name_fr} — Sur le chemin le plus court !")
    elif status == "wave":
        await send_toast(player, "warn", f"~ {country.flag} {country.name_fr} — Petit détour (-50 pts)")
    else:
        await send_toast(player, "error", f"✕ {country.flag} {country.name_fr} — Hors-route ! (-150 pts)")

    # Check if player ran out of guesses
    if len(player.visited) >= room.border_max_guesses:
        player.gave_up = True
        await send_toast(player, "error", f"Plus d'essais ({room.border_max_guesses}/{room.border_max_guesses}) — la route la plus courte apparaît en bleu !")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            await broadcast_room(room)
        return

    await broadcast_room(room)


async def handle_moviespot_guess(room: Room, player: PlayerState, raw_guess: str, skip: bool = False) -> None:
    if room.phase != "playing" or player.solved or player.gave_up or room.movie_id is None:
        return
    movie = MOVIE_CATALOG.by_id.get(room.movie_id)
    if not movie:
        return

    if skip:
        player.attempts.append({"guess": "⏭️ Indice suivant", "correct": False})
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
                f"🎬 {player.avatar} {player.name} a trouvé en {attempt_num}/6 essai(s) (+{score} pts) !",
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
            await send_toast(player, "error", f"❌ Pas « {guess_clean} » — nouvel indice débloqué !")

    if len(player.attempts) >= 6:
        player.gave_up = True
        await send_toast(player, "warn", "Plus d'essais pour cette manche !")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            await broadcast_room(room)
    else:
        player.clue_stage = min(6, len(player.attempts) + 1)
        await broadcast_room(room)


# --- HTTP Endpoints ---

@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "rooms": len(ROOMS),
        "countries": len(BORDER_GRAPH.countries),
        "movies": len(MOVIE_CATALOG.movies),
    }


@app.get("/api/catalog/countries")
async def catalog_countries() -> list[dict]:
    return BORDER_GRAPH.serialize_catalog()


@app.get("/api/catalog/movies")
async def catalog_movies() -> list[dict]:
    return MOVIE_CATALOG.serialize_autocomplete()


@app.get("/api/poster/{room_code}/{round_token}/{stage}")
async def get_poster(room_code: str, round_token: str, stage: int) -> Response:
    room = ROOMS.get(room_code.upper())
    if not room or room.round_token != round_token or room.movie_id is None:
        raise HTTPException(status_code=404, detail="Poster introuvable")
    movie = MOVIE_CATALOG.by_id.get(room.movie_id)
    if not movie:
        raise HTTPException(status_code=404, detail="Film introuvable")
    # Anti-cheat: only allow stage 0 (unblurred) if round is over OR at least one player already finished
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
                avatar = str(msg.get("avatar", "⚡")).strip()[:4] or "⚡"
                game_type = msg.get("game_type", "borderspot")
                if game_type not in ("borderspot", "moviespot"):
                    game_type = "borderspot"

                code = generate_room_code()
                room = Room(code=code, game_type=game_type, host_id=player_id)
                player = PlayerState(player_id=player_id, name=name, avatar=avatar, ws=ws)
                room.players[player_id] = player
                ROOMS[code] = room
                current_room = room
                await broadcast_room(room)

            elif action == "join_room":
                code = str(msg.get("code", "")).strip().upper()
                name = str(msg.get("name", "Joueur")).strip()[:20] or "Joueur"
                avatar = str(msg.get("avatar", "🔥")).strip()[:4] or "🔥"
                room = ROOMS.get(code)
                if not room:
                    await ws.send_json({"type": "error", "text": f"Room « {code} » introuvable."})
                    continue
                if len(room.players) >= 12:
                    await ws.send_json({"type": "error", "text": "La room est pleine (12 joueurs max)."})
                    continue

                player = PlayerState(player_id=player_id, name=name, avatar=avatar, ws=ws)
                room.players[player_id] = player
                current_room = room
                await broadcast_event(room, "info", f"{avatar} {name} a rejoint la room !")
                await broadcast_room(room)

            elif action == "switch_game" and current_room:
                if player_id != current_room.host_id:
                    continue
                gt = msg.get("game_type")
                if gt in ("borderspot", "moviespot"):
                    current_room.game_type = gt
                    current_room.phase = "lobby"
                    cancel_room_timer(current_room)
                    await broadcast_room(current_room)

            elif action == "set_difficulty" and current_room:
                if player_id != current_room.host_id:
                    continue
                diff = str(msg.get("difficulty", "")).lower()
                if diff in DIFFICULTY_RANGES:
                    current_room.difficulty = diff
                    await broadcast_room(current_room)

            elif action == "start_round" and current_room:
                # Allow host to start anytime, OR any player to relaunch when round_over (e.g. if nobody found!)
                nobody_found = current_room.phase == "round_over" and all(not p.solved for p in current_room.players.values())
                if player_id == current_room.host_id or current_room.phase == "round_over" or nobody_found:
                    await start_new_round(current_room)

            elif action == "guess_border" and current_room and current_room.game_type == "borderspot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_borderspot_guess(current_room, player, str(msg.get("country", "")))

            elif action == "guess_movie" and current_room and current_room.game_type == "moviespot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_moviespot_guess(current_room, player, str(msg.get("title", "")), skip=False)

            elif action == "skip_movie_clue" and current_room and current_room.game_type == "moviespot":
                player = current_room.players.get(player_id)
                if player:
                    await handle_moviespot_guess(current_room, player, "", skip=True)

            elif action == "give_up" and current_room:
                player = current_room.players.get(player_id)
                if player and current_room.phase == "playing" and not player.solved and not player.gave_up:
                    player.gave_up = True
                    await broadcast_event(current_room, "warn", f"🏳️ {player.avatar} {player.name} abandonne cette manche.")
                    if check_all_players_done(current_room):
                        await conclude_round(current_room)
                    else:
                        await broadcast_room(current_room)

            elif action == "reset_scores" and current_room and player_id == current_room.host_id:
                for p in current_room.players.values():
                    p.total_score = 0
                    p.rounds_won = 0
                await broadcast_room(current_room)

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
                    await broadcast_event(current_room, "info", f"{leaving.avatar} {leaving.name} a quitté la room.")
                    await broadcast_room(current_room)


# Mount static files & SPA route
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
@app.get("/room/{room_code}")
async def serve_index(room_code: str = "") -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
