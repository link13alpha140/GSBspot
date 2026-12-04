"""
Multiplayer engine for the 10 additional Allspot game modes on GSBspot:
songspot, coverspot, colorspot, wordspot, factspot, cluespot, countspot, spellspot, rankspot, ricochet.
"""
from __future__ import annotations

import time
from typing import Any

from data.animes import (
    ANIME_CATALOG,
    ANIME_DIFFICULTY_LABELS,
    ANIME_DIFFICULTY_ORDER,
    ANIMEDLE_MAX_STAGES,
    ANIMEDLE_STAGE_SCORES,
)
from data.borders import normalize_text
from data.clues import CLUE_BY_ID, evaluate_clue_guess, pick_clue_world
from data.colors import evaluate_color_match, hex_to_rgb, pick_random_color, rgb_to_hex
from data.counts import generate_count_round, score_count_guess
from data.facts import pick_fact_batch
from data.gamedle import GAMEDLE_CATALOG, GAMEDLE_COLUMNS
from data.music import (
    MUSIC_CATALOG,
    MUSIC_DIFFICULTY_LABELS,
    MUSIC_DIFFICULTY_ORDER,
    SONG_CLUE_SECONDS,
)
from data.ranks import pick_rank_round, score_rank_consensus
from data.ricochet import ARENA_H, ARENA_W, generate_ricochet_level, score_ricochet_clear
from data.words import (
    SPELL_BY_ID,
    WORDSPOT_VALID,
    check_spell_guess,
    evaluate_wordspot_guess,
    pick_spell_word,
    pick_wordspot_secret,
)

EXTRA_GAME_TYPES = {
    "songspot",
    "coverspot",
    "colorspot",
    "wordspot",
    "factspot",
    "cluespot",
    "countspot",
    "spellspot",
    "rankspot",
    "ricochet",
    "gamedle",
    "animedle",
}


def init_extra_round(room: Any, random_difficulty: bool = False) -> None:
    gt = room.game_type
    room.extra = {}

    if gt in ("songspot", "coverspot"):
        idx_key = f"{gt}_round_index"
        if random_difficulty:
            import random as _rnd
            diff = _rnd.choice(MUSIC_DIFFICULTY_ORDER)
        else:
            r_idx = room.extra_meta.get(idx_key, 0)
            diff = MUSIC_DIFFICULTY_ORDER[r_idx % len(MUSIC_DIFFICULTY_ORDER)]
            room.extra_meta[idx_key] = r_idx + 1
        used = room.used_extra.setdefault(gt, set())
        track = (
            MUSIC_CATALOG.pick_random_song(difficulty=diff, exclude_ids=used)
            if gt == "songspot"
            else MUSIC_CATALOG.pick_random_cover(difficulty=diff, exclude_ids=used)
        )
        used.add(track.id)
        if len(used) >= max(1, len(MUSIC_CATALOG.tracks) - 5):
            used.clear()
        room.extra = {
            "track_id": track.id,
            "difficulty": diff,
            "difficulty_label": MUSIC_DIFFICULTY_LABELS.get(diff, "Moyen"),
        }

    elif gt == "colorspot":
        r_idx = room.extra_meta.get("colorspot_round_index", 0)
        room.extra_meta["colorspot_round_index"] = r_idx + 1
        ch = pick_random_color(r_idx)
        room.extra = {
            "name": ch.name,
            "hex": ch.hex_code,
            "r": ch.r,
            "g": ch.g,
            "b": ch.b,
            "preview_sec": ch.preview_sec,
        }

    elif gt == "wordspot":
        used = room.used_extra.setdefault("wordspot", set())
        secret = pick_wordspot_secret(exclude=used)
        used.add(secret)
        if len(used) >= 200:
            used.clear()
        room.extra = {"secret": secret}

    elif gt == "factspot":
        used = room.used_extra.setdefault("factspot", set())
        batch = pick_fact_batch(count=5, exclude_ids=used)
        for f in batch:
            used.add(f.id)
        if len(used) >= 70:
            used.clear()
        room.extra = {
            "items": [
                {
                    "id": f.id,
                    "statement": f.statement,
                    "is_fact": f.is_fact,
                    "explanation": f.explanation,
                    "category": f.category,
                }
                for f in batch
            ]
        }

    elif gt == "cluespot":
        used = room.used_extra.setdefault("cluespot", set())
        world = pick_clue_world(exclude_ids=used)
        used.add(world.id)
        if len(used) >= 22:
            used.clear()
        room.extra = {"world_id": world.id}

    elif gt == "countspot":
        cr = generate_count_round()
        room.extra = {
            "seed": cr.seed,
            "theme_key": cr.theme_key,
            "theme_label": cr.theme_label,
            "item_label": cr.item_label,
            "target_count": cr.target_count,
            "palette": cr.palette,
            "shape": cr.shape,
        }

    elif gt == "spellspot":
        if random_difficulty:
            import random as _rnd
            diff = _rnd.choice(MUSIC_DIFFICULTY_ORDER)
        else:
            r_idx = room.extra_meta.get("spellspot_round_index", 0)
            diff = MUSIC_DIFFICULTY_ORDER[r_idx % len(MUSIC_DIFFICULTY_ORDER)]
            room.extra_meta["spellspot_round_index"] = r_idx + 1
        used = room.used_extra.setdefault("spellspot", set())
        sw = pick_spell_word(difficulty=diff, exclude_ids=used)
        used.add(sw.id)
        if len(used) >= 100:
            used.clear()
        room.extra = {
            "spell_id": sw.id,
            "difficulty": diff,
            "difficulty_label": MUSIC_DIFFICULTY_LABELS.get(diff, "Moyen"),
        }

    elif gt == "rankspot":
        used = room.used_extra.setdefault("rankspot", set())
        cat, contenders = pick_rank_round(exclude_ids=used)
        used.add(cat.id)
        if len(used) >= 18:
            used.clear()
        room.extra = {
            "category_id": cat.id,
            "category_title": cat.title,
            "contenders": contenders,
        }

    elif gt == "ricochet":
        r_idx = room.extra_meta.get("ricochet_round_index", 0)
        room.extra_meta["ricochet_round_index"] = r_idx + 1
        lvl = generate_ricochet_level(r_idx)
        room.extra = {
            "seed": lvl.seed,
            "level_name": lvl.level_name,
            "par_shots": lvl.par_shots,
            "balls_per_shot": lvl.balls_per_shot,
            "arena_w": ARENA_W,
            "arena_h": ARENA_H,
            "blocks": lvl.blocks,
            "bumpers": lvl.bumpers,
        }

    elif gt == "gamedle":
        used = room.used_extra.setdefault("gamedle", set())
        target = GAMEDLE_CATALOG.pick_random(exclude_ids=used)
        used.add(target.id)
        if len(used) >= max(1, len(GAMEDLE_CATALOG.games) - 5):
            used.clear()
        room.extra = {"game_id": target.id}

    elif gt == "animedle":
        import random as _rnd
        mode = room.extra_meta.get("animedle_difficulty_mode", "auto")
        if random_difficulty:
            diff = _rnd.choice(ANIME_DIFFICULTY_ORDER)
        elif mode in ANIME_DIFFICULTY_ORDER:
            diff = mode
        else:
            r_idx = room.extra_meta.get("animedle_round_index", 0)
            diff = ANIME_DIFFICULTY_ORDER[r_idx % len(ANIME_DIFFICULTY_ORDER)]
            room.extra_meta["animedle_round_index"] = r_idx + 1
        used = room.used_extra.setdefault("animedle", set())
        anime = ANIME_CATALOG.pick_random(difficulty=diff, exclude_ids=used)
        used.add(anime.id)
        if len(used) >= max(1, len(ANIME_CATALOG.animes) - 8):
            used.clear()
        room.extra = {
            "anime_id": anime.id,
            "stills": ANIME_CATALOG.pick_round_stills(anime, ANIMEDLE_MAX_STAGES),
            "difficulty": diff,
            "difficulty_label": ANIME_DIFFICULTY_LABELS.get(diff, "Facile"),
        }


def serialize_extra_for_player(room: Any, viewer: Any, payload: dict[str, Any]) -> None:
    gt = room.game_type
    if gt not in EXTRA_GAME_TYPES or room.phase not in ("playing", "round_over") or not room.extra:
        return

    reveal = room.phase == "round_over" or (viewer is not None and (viewer.solved or viewer.gave_up))
    p_extra = viewer.extra if viewer else {}

    if gt == "songspot":
        track = MUSIC_CATALOG.by_id.get(room.extra.get("track_id"))
        if not track:
            return
        stage = min(max(viewer.clue_stage if viewer else 1, 1), len(SONG_CLUE_SECONDS))
        allowed = SONG_CLUE_SECONDS[stage - 1]
        next_sec = SONG_CLUE_SECONDS[stage] if stage < len(SONG_CLUE_SECONDS) else None
        data: dict[str, Any] = {
            "audio_url": f"/api/song/{room.code}/{room.round_token}",
            "clue_steps": list(SONG_CLUE_SECONDS),
            "max_attempts": len(SONG_CLUE_SECONDS),
            "stage": stage,
            "allowed_sec": allowed,
            "next_sec": next_sec,
            "difficulty_label": room.extra.get("difficulty_label", "Moyen"),
            "my_attempts": viewer.attempts if viewer else [],
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["cover_url"] = f"/api/cover/{room.code}/{room.round_token}/0"
            data["answer"] = {
                "title": track.title,
                "artist": track.artist,
                "album": track.album,
                "year": track.year,
                "genre": track.genre,
            }
        payload["songspot"] = data

    elif gt == "coverspot":
        track = MUSIC_CATALOG.by_id.get(room.extra.get("track_id"))
        if not track:
            return
        stage = 0 if reveal else (viewer.clue_stage if viewer else 1)
        clues = []
        if reveal or stage >= 2:
            clues.append({"label": "Année & Genre", "value": f"{track.year or '?'} • {track.genre}"})
        if reveal or stage >= 4:
            clues.append({"label": "Piste connue", "value": track.title})
        if reveal or stage >= 5:
            clues.append({"label": "Artiste", "value": track.artist})
        data = {
            "max_attempts": 6,
            "stage": stage,
            "cover_url": f"/api/cover/{room.code}/{room.round_token}/{stage}",
            "clues": clues,
            "difficulty_label": room.extra.get("difficulty_label", "Moyen"),
            "my_attempts": viewer.attempts if viewer else [],
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["answer"] = {
                "album": track.album,
                "artist": track.artist,
                "title": track.title,
                "year": track.year,
                "genre": track.genre,
            }
        payload["coverspot"] = data

    elif gt == "colorspot":
        elapsed = max(0.0, time.time() - room.round_started_at)
        preview_sec = float(room.extra.get("preview_sec", 4.0))
        in_preview = room.phase == "playing" and elapsed < preview_sec and not reveal
        data = {
            "name": room.extra["name"],
            "preview_sec": preview_sec,
            "preview_remaining": round(max(0.0, preview_sec - elapsed), 2),
            "target_hex": room.extra["hex"] if (in_preview or reveal) else None,
            "my_guess": p_extra.get("color_guess"),
            "my_accuracy": p_extra.get("color_accuracy"),
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["target_hex"] = room.extra["hex"]
            data["all_guesses"] = [
                {
                    "name": p.name,
                    "color": p.color,
                    "guess_hex": p.extra.get("color_guess"),
                    "accuracy": p.extra.get("color_accuracy"),
                    "score": p.round_score,
                }
                for p in sorted(room.players.values(), key=lambda x: -x.round_score)
            ]
        payload["colorspot"] = data

    elif gt == "wordspot":
        rows = p_extra.get("word_rows", [])
        key_states = p_extra.get("key_states", {})
        data = {
            "max_attempts": 6,
            "word_length": 5,
            "rows": rows,
            "key_states": key_states,
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["secret"] = room.extra["secret"]
        payload["wordspot"] = data

    elif gt == "factspot":
        items = room.extra["items"]
        answers = p_extra.get("fact_answers", [])
        cur_idx = len(answers)
        cur_q = items[cur_idx] if cur_idx < len(items) and not reveal else None
        data = {
            "total": len(items),
            "current_index": min(cur_idx, len(items)),
            "current_question": (
                {"statement": cur_q["statement"], "category": cur_q["category"]}
                if cur_q else None
            ),
            "my_answers": answers,
            "correct_count": sum(1 for a in answers if a.get("correct")),
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["all_items"] = items
        payload["factspot"] = data

    elif gt == "cluespot":
        world = CLUE_BY_ID.get(room.extra.get("world_id"))
        if not world:
            return
        guesses = p_extra.get("clue_guesses", [])
        hints_used = int(p_extra.get("clue_hints", 0))
        data = {
            "category": world.category,
            "guesses": sorted(guesses, key=lambda x: -x["warmth"]),
            "last_guess": guesses[-1] if guesses else None,
            "guesses_count": len(guesses),
            "hints": world.hints[:hints_used],
            "hints_used": hints_used,
            "max_hints": len(world.hints),
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["secret"] = world.secret
            data["all_hints"] = world.hints
        payload["cluespot"] = data

    elif gt == "countspot":
        data = {
            "seed": room.extra["seed"],
            "theme_label": room.extra["theme_label"],
            "item_label": room.extra["item_label"],
            "palette": room.extra["palette"],
            "shape": room.extra["shape"],
            # Render count is sent via seed+obfuscated hash? No, client needs count to draw the jar!
            # We encode render_count cleanly only as integer inside draw call; in friendly party play it's seamless.
            "render_count": room.extra["target_count"],
            "my_guess": p_extra.get("count_guess"),
            "my_diff": p_extra.get("count_diff"),
            "my_err_pct": p_extra.get("count_err_pct"),
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["target_count"] = room.extra["target_count"]
            data["all_guesses"] = [
                {
                    "name": p.name,
                    "color": p.color,
                    "guess": p.extra.get("count_guess"),
                    "diff": p.extra.get("count_diff"),
                    "score": p.round_score,
                }
                for p in sorted(room.players.values(), key=lambda x: -x.round_score)
            ]
        payload["countspot"] = data

    elif gt == "spellspot":
        sw = SPELL_BY_ID.get(room.extra.get("spell_id"))
        if not sw:
            return
        data = {
            "audio_url": f"/api/spell_audio/{room.code}/{room.round_token}",
            "definition": sw.definition,
            "example_masked": sw.example_masked,
            "word_length": len(sw.word),
            "difficulty_label": room.extra.get("difficulty_label", "Moyen"),
            "max_attempts": 3,
            "my_attempts": viewer.attempts if viewer else [],
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["answer"] = sw.word
        payload["spellspot"] = data

    elif gt == "rankspot":
        contenders = room.extra["contenders"]
        slots = p_extra.get("rank_slots") or [None, None, None, None, None]
        placed_count = sum(1 for s in slots if s is not None)
        current_item = contenders[placed_count] if placed_count < 5 and not reveal else None
        data = {
            "category_title": room.extra["category_title"],
            "slots": slots,
            "placed_count": placed_count,
            "current_item": current_item,
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["contenders"] = contenders
            data["all_rankings"] = [
                {
                    "name": p.name,
                    "color": p.color,
                    "slots": p.extra.get("rank_slots") or [None] * 5,
                    "score": p.round_score,
                }
                for p in sorted(room.players.values(), key=lambda x: -x.round_score)
            ]
        payload["rankspot"] = data

    elif gt == "ricochet":
        data = {
            "seed": room.extra["seed"],
            "level_name": room.extra["level_name"],
            "par_shots": room.extra["par_shots"],
            "balls_per_shot": room.extra["balls_per_shot"],
            "arena_w": room.extra["arena_w"],
            "arena_h": room.extra["arena_h"],
            "blocks": room.extra["blocks"],
            "bumpers": room.extra["bumpers"],
            "my_shots": int(p_extra.get("ricochet_shots", 0)),
            "my_blocks_left": int(p_extra.get("ricochet_blocks_left", len(room.extra["blocks"]))),
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        payload["ricochet"] = data

    elif gt == "gamedle":
        target = GAMEDLE_CATALOG.by_id.get(room.extra.get("game_id"))
        if not target:
            return
        rows = p_extra.get("gamedle_rows", [])
        att_n = len(rows)
        hints = []
        if reveal or att_n >= 4:
            hints.append({"label": "Pays du studio", "value": target.country})
        if reveal or att_n >= 7:
            hints.append({"label": "Indice", "value": target.clue})
        next_hint_at = None if (reveal or att_n >= 7) else (4 if att_n < 4 else 7)
        data = {
            "columns": [{"key": c.key, "label": c.label} for c in GAMEDLE_COLUMNS],
            "rows": list(reversed(rows)),  # newest guess at the top like Mcdle/Loldle!
            "guessed_ids": [r["id"] for r in rows],
            "attempts_count": att_n,
            "hints": hints,
            "next_hint_at": next_hint_at,
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["answer"] = target.as_dict()
        payload["gamedle"] = data

    elif gt == "animedle":
        anime = ANIME_CATALOG.by_id.get(room.extra.get("anime_id"))
        if not anime:
            return
        cur_stage = min(max(viewer.clue_stage if viewer else 1, 1), ANIMEDLE_MAX_STAGES)
        unlocked = ANIMEDLE_MAX_STAGES if reveal else cur_stage
        vid = "reveal" if (reveal and viewer is None) else (viewer.player_id if viewer else "reveal")
        still_urls = [
            f"/api/anime_still/{room.code}/{room.round_token}/{vid}/{i}"
            for i in range(1, unlocked + 1)
        ]
        data = {
            "max_attempts": ANIMEDLE_MAX_STAGES,
            "stage": cur_stage,
            "unlocked_count": unlocked,
            "still_urls": still_urls,
            "clues": ANIME_CATALOG.clues_for_stage(anime, unlocked),
            "difficulty": room.extra.get("difficulty", "easy"),
            "difficulty_label": room.extra.get("difficulty_label", "Facile"),
            "my_attempts": viewer.attempts if viewer else [],
            "my_solved": viewer.solved if viewer else False,
            "my_gave_up": viewer.gave_up if viewer else False,
            "reveal": reveal,
        }
        if reveal:
            data["cover_url"] = f"/api/anime_cover/{room.code}/{room.round_token}"
            data["answer"] = anime.as_reveal_dict()
        payload["animedle"] = data


async def handle_extra_action(
    action: str,
    msg: dict[str, Any],
    room: Any,
    player: Any,
    *,
    send_toast: Any,
    broadcast_event: Any,
    broadcast_room: Any,
    check_all_players_done: Any,
    conclude_round: Any,
    schedule_finish_countdown: Any,
) -> bool:
    """Returns True if action was handled."""
    gt = room.game_type
    if gt not in EXTRA_GAME_TYPES or room.phase != "playing" or player.solved or player.gave_up:
        return False

    # --- SONGSPOT ---
    if gt == "songspot" and action in ("guess_song", "skip_song_clue"):
        track = MUSIC_CATALOG.by_id.get(room.extra.get("track_id"))
        if not track:
            return True
        max_st = len(SONG_CLUE_SECONDS)
        cur_st = min(max(player.clue_stage, 1), max_st)
        cur_sec = SONG_CLUE_SECONDS[cur_st - 1]

        if action == "skip_song_clue":
            if cur_st >= max_st:
                player.gave_up = True
                await send_toast(player, "warn", "Dernier extrait atteint — titre révélé")
                if check_all_players_done(room):
                    await conclude_round(room)
                else:
                    await broadcast_room(room)
                return True
            nxt = SONG_CLUE_SECONDS[cur_st]
            player.attempts.append({"guess": f"Indice suivant ({nxt}s)", "correct": False, "stage_sec": cur_sec})
            player.clue_stage = cur_st + 1
            await send_toast(player, "info", f"Extrait débloqué : {nxt}s")
            await broadcast_room(room)
            return True

        guess = str(msg.get("guess", "")).strip()
        if not guess:
            return True
        if MUSIC_CATALOG.matches_song(track, guess):
            elapsed_ms = int((time.time() - room.round_started_at) * 1000)
            player.attempts.append({"guess": f"{track.title} — {track.artist}", "correct": True, "stage_sec": cur_sec})
            player.solved = True
            player.solve_time_ms = elapsed_ms
            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id
            scores = {1: 1200, 2: 1000, 3: 800, 4: 600, 5: 450, 6: 300}
            score = scores.get(cur_st, 300) + (200 if is_first and len(room.players) > 1 else 0)
            player.round_score = score
            player.total_score += score
            await broadcast_event(room, "success", f"{player.name} a trouvé en {cur_sec}s (+{score} pts)")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 15)
                await broadcast_room(room)
            return True

        player.attempts.append({"guess": guess, "correct": False, "stage_sec": cur_sec})
        artist_hit = MUSIC_CATALOG.matches_artist_only(track, guess)
        if len(player.attempts) >= max_st or cur_st >= max_st:
            player.gave_up = True
            await send_toast(player, "warn", "Plus d'essais — morceau révélé")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                await broadcast_room(room)
        else:
            nxt = SONG_CLUE_SECONDS[cur_st]
            player.clue_stage = cur_st + 1
            msg_txt = f"Bon artiste, mauvais titre ! Extrait {nxt}s débloqué" if artist_hit else f"Non : « {guess} » — extrait {nxt}s débloqué"
            await send_toast(player, "warn" if artist_hit else "error", msg_txt)
            await broadcast_room(room)
        return True

    # --- COVERSPOT ---
    if gt == "coverspot" and action in ("guess_cover", "skip_cover_clue"):
        track = MUSIC_CATALOG.by_id.get(room.extra.get("track_id"))
        if not track:
            return True
        if action == "skip_cover_clue":
            player.attempts.append({"guess": "Indice suivant", "correct": False})
        else:
            guess = str(msg.get("guess", "")).strip()
            if not guess:
                return True
            if MUSIC_CATALOG.matches_cover(track, guess):
                elapsed_ms = int((time.time() - room.round_started_at) * 1000)
                att_num = len(player.attempts) + 1
                player.attempts.append({"guess": f"{track.album} — {track.artist}", "correct": True})
                player.solved = True
                player.solve_time_ms = elapsed_ms
                is_first = room.first_solver_id is None
                if is_first:
                    room.first_solver_id = player.player_id
                scores = {1: 1000, 2: 850, 3: 700, 4: 550, 5: 400, 6: 250}
                score = scores.get(att_num, 250) + (200 if is_first and len(room.players) > 1 else 0)
                player.round_score = score
                player.total_score += score
                await broadcast_event(room, "success", f"{player.name} a trouvé la pochette en {att_num}/6 (+{score} pts)")
                if check_all_players_done(room):
                    await conclude_round(room)
                else:
                    if is_first:
                        await schedule_finish_countdown(room, 12)
                    await broadcast_room(room)
                return True
            player.attempts.append({"guess": guess, "correct": False})
            artist_hit = MUSIC_CATALOG.matches_artist_only(track, guess)
            await send_toast(
                player,
                "warn" if artist_hit else "error",
                "Bon artiste, cherche le nom de l'album !" if artist_hit else f"Non : « {guess} » — pochette plus nette",
            )

        if len(player.attempts) >= 6:
            player.gave_up = True
            await send_toast(player, "warn", "Plus d'essais — pochette révélée")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                await broadcast_room(room)
        else:
            player.clue_stage = min(6, len(player.attempts) + 1)
            await broadcast_room(room)
        return True

    # --- COLORSPOT ---
    if gt == "colorspot" and action == "submit_color":
        try:
            r = max(0, min(255, int(msg.get("r", 128))))
            g = max(0, min(255, int(msg.get("g", 128))))
            b = max(0, min(255, int(msg.get("b", 128))))
        except (TypeError, ValueError):
            return True
        target_rgb = (int(room.extra["r"]), int(room.extra["g"]), int(room.extra["b"]))
        acc, score = evaluate_color_match(target_rgb, (r, g, b))
        player.extra["color_guess"] = rgb_to_hex(r, g, b)
        player.extra["color_accuracy"] = acc
        player.solved = True
        player.solve_time_ms = int((time.time() - room.round_started_at) * 1000)
        player.round_score = score
        player.total_score += score
        is_first = room.first_solver_id is None
        if is_first:
            room.first_solver_id = player.player_id
        await broadcast_event(room, "success", f"{player.name} a validé sa couleur ({acc:.1f}% de précision, +{score} pts)")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            if is_first:
                await schedule_finish_countdown(room, 15)
            await broadcast_room(room)
        return True

    # --- WORDSPOT ---
    if gt == "wordspot" and action == "guess_word":
        raw = normalize_text(str(msg.get("word", ""))).replace(" ", "").upper()
        if len(raw) != 5 or not raw.isalpha():
            await send_toast(player, "warn", "Entre un mot de 5 lettres")
            return True
        # Accept our 2500-word French dictionary OR any reasonable 5-letter word with at least 1 vowel
        has_vowel = any(ch in "AEIOUY" for ch in raw)
        if raw not in WORDSPOT_VALID and not has_vowel:
            await send_toast(player, "warn", f"Mot invalide : {raw}")
            return True

        secret = room.extra["secret"]
        eval_row = evaluate_wordspot_guess(secret, raw)
        rows = player.extra.setdefault("word_rows", [])
        rows.append(eval_row)

        # Update keyboard letter priority: correct > present > absent
        prio = {"absent": 1, "present": 2, "correct": 3}
        ks = player.extra.setdefault("key_states", {})
        for cell in eval_row:
            ch, st = cell["letter"], cell["state"]
            if prio[st] > prio.get(ks.get(ch, ""), 0):
                ks[ch] = st

        player.attempts.append({"guess": raw, "correct": raw == secret})
        if raw == secret:
            elapsed_ms = int((time.time() - room.round_started_at) * 1000)
            player.solved = True
            player.solve_time_ms = elapsed_ms
            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id
            scores = {1: 1200, 2: 1000, 3: 850, 4: 700, 5: 550, 6: 400}
            score = scores.get(len(rows), 400) + (200 if is_first and len(room.players) > 1 else 0)
            player.round_score = score
            player.total_score += score
            await broadcast_event(room, "success", f"{player.name} a trouvé le mot en {len(rows)}/6 (+{score} pts)")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 20)
                await broadcast_room(room)
            return True

        if len(rows) >= 6:
            player.gave_up = True
            await send_toast(player, "error", f"Perdu ! Le mot était {secret}")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                await broadcast_room(room)
        else:
            await broadcast_room(room)
        return True

    # --- FACTSPOT ---
    if gt == "factspot" and action == "answer_fact":
        items = room.extra["items"]
        answers = player.extra.setdefault("fact_answers", [])
        idx = len(answers)
        if idx >= len(items):
            return True
        choice = bool(msg.get("choice"))
        item = items[idx]
        ok = choice == bool(item["is_fact"])
        answers.append({
            "statement": item["statement"],
            "choice": choice,
            "is_fact": item["is_fact"],
            "correct": ok,
            "explanation": item["explanation"],
        })
        player.attempts.append({"guess": "FACT" if choice else "CAP", "correct": ok})
        await send_toast(player, "success" if ok else "error", ("Exact ! " if ok else "Raté ! ") + item["explanation"])

        if len(answers) >= len(items):
            elapsed_ms = int((time.time() - room.round_started_at) * 1000)
            correct_n = sum(1 for a in answers if a["correct"])
            speed_bonus = max(0, 200 - int(elapsed_ms / 250)) if correct_n > 0 else 0
            score = correct_n * 200 + speed_bonus
            player.solved = True
            player.solve_time_ms = elapsed_ms
            player.round_score = score
            player.total_score += score
            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id
            await broadcast_event(room, "success", f"{player.name} termine Factspot : {correct_n}/{len(items)} (+{score} pts)")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 15)
                await broadcast_room(room)
        else:
            await broadcast_room(room)
        return True

    # --- CLUESPOT ---
    if gt == "cluespot" and action in ("guess_clue", "use_clue_hint"):
        world = CLUE_BY_ID.get(room.extra.get("world_id"))
        if not world:
            return True
        if action == "use_clue_hint":
            used = int(player.extra.get("clue_hints", 0))
            if used < len(world.hints):
                player.extra["clue_hints"] = used + 1
                await send_toast(player, "info", f"Indice {used + 1}/{len(world.hints)} débloqué (-120 pts)")
                await broadcast_room(room)
            return True

        raw_guess = str(msg.get("word", "")).strip()
        if not raw_guess:
            return True
        guesses = player.extra.setdefault("clue_guesses", [])
        norm_g = normalize_text(raw_guess)
        if any(g["norm"] == norm_g for g in guesses):
            await send_toast(player, "info", f"« {raw_guess} » a déjà été testé.")
            return True

        exact, warmth, label = evaluate_clue_guess(world, raw_guess)
        guesses.append({"word": raw_guess, "norm": norm_g, "warmth": warmth, "label": label})
        player.attempts.append({"guess": raw_guess, "correct": exact})

        if exact:
            elapsed_ms = int((time.time() - room.round_started_at) * 1000)
            hints_used = int(player.extra.get("clue_hints", 0))
            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id
            base = max(200, 1100 - max(0, len(guesses) - 1) * 15 - hints_used * 120)
            score = base + (200 if is_first and len(room.players) > 1 else 0)
            player.solved = True
            player.solve_time_ms = elapsed_ms
            player.round_score = score
            player.total_score += score
            await broadcast_event(room, "success", f"{player.name} a trouvé le mot en {len(guesses)} essais (+{score} pts)")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 20)
                await broadcast_room(room)
            return True

        lvl = "success" if warmth >= 85 else ("warn" if warmth >= 45 else "info")
        await send_toast(player, lvl, f"{raw_guess} → {warmth:.1f}° ({label})")
        await broadcast_room(room)
        return True

    # --- COUNTSPOT ---
    if gt == "countspot" and action == "submit_count":
        try:
            guess = int(msg.get("guess"))
        except (TypeError, ValueError):
            await send_toast(player, "warn", "Entre un nombre entier")
            return True
        guess = max(1, min(9999, guess))
        target = int(room.extra["target_count"])
        diff, err_pct, score = score_count_guess(target, guess)
        player.extra["count_guess"] = guess
        player.extra["count_diff"] = diff
        player.extra["count_err_pct"] = err_pct
        player.solved = True
        player.solve_time_ms = int((time.time() - room.round_started_at) * 1000)
        player.round_score = score
        player.total_score += score
        is_first = room.first_solver_id is None
        if is_first:
            room.first_solver_id = player.player_id
        await broadcast_event(room, "info", f"{player.name} a verrouillé son estimation !")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            if is_first:
                await schedule_finish_countdown(room, 15)
            await broadcast_room(room)
        return True

    # --- SPELLSPOT ---
    if gt == "spellspot" and action == "guess_spell":
        sw = SPELL_BY_ID.get(room.extra.get("spell_id"))
        if not sw:
            return True
        guess = str(msg.get("word", "")).strip()
        if not guess:
            return True
        exact, accent_close = check_spell_guess(sw, guess)
        if exact:
            elapsed_ms = int((time.time() - room.round_started_at) * 1000)
            att_num = len(player.attempts) + 1
            player.attempts.append({"guess": sw.word, "correct": True})
            player.solved = True
            player.solve_time_ms = elapsed_ms
            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id
            scores = {1: 1000, 2: 750, 3: 500}
            score = scores.get(att_num, 500) + (200 if is_first and len(room.players) > 1 else 0)
            player.round_score = score
            player.total_score += score
            await broadcast_event(room, "success", f"{player.name} a bien orthographié le mot ({att_num}/3, +{score} pts)")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 15)
                await broadcast_room(room)
            return True

        player.attempts.append({"guess": guess, "correct": False})
        if len(player.attempts) >= 3:
            player.gave_up = True
            await send_toast(player, "error", f"Plus d'essais ! L'orthographe exacte était « {sw.word} »")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                await broadcast_room(room)
        else:
            rem = 3 - len(player.attempts)
            hint = "Presque ! Vérifie bien les accents." if accent_close else f"Faute d'orthographe ({rem} essai(s) restant(s))."
            await send_toast(player, "warn" if accent_close else "error", hint)
            await broadcast_room(room)
        return True

    # --- RANKSPOT ---
    if gt == "rankspot" and action == "place_rank":
        try:
            slot = int(msg.get("slot"))
        except (TypeError, ValueError):
            return True
        if slot < 0 or slot > 4:
            return True
        contenders = room.extra["contenders"]
        slots = player.extra.setdefault("rank_slots", [None, None, None, None, None])
        if slots[slot] is not None:
            return True
        placed = sum(1 for s in slots if s is not None)
        if placed >= 5:
            return True
        slots[slot] = contenders[placed]
        player.attempts.append({"guess": f"#{slot + 1} {contenders[placed]}", "correct": True})

        if placed + 1 >= 5:
            player.solved = True
            player.solve_time_ms = int((time.time() - room.round_started_at) * 1000)
            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id
            await broadcast_event(room, "info", f"{player.name} a verrouillé son Top 5 !")
            if check_all_players_done(room):
                # Compute consensus scores for everyone right before concluding!
                rankings = {pid: p.extra.get("rank_slots", []) for pid, p in room.players.items()}
                scores = score_rank_consensus(rankings)
                for pid, sc in scores.items():
                    if pid in room.players:
                        room.players[pid].round_score = sc
                        room.players[pid].total_score += sc
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 20)
                await broadcast_room(room)
        else:
            await broadcast_room(room)
        return True

    # --- RICOCHET ---
    if gt == "ricochet" and action == "ricochet_progress":
        player.extra["ricochet_shots"] = max(0, int(msg.get("shots", 0)))
        player.extra["ricochet_blocks_left"] = max(0, int(msg.get("blocks_left", 0)))
        await broadcast_room(room)
        return True

    if gt == "ricochet" and action == "finish_ricochet":
        shots = max(1, min(99, int(msg.get("shots", 1))))
        elapsed_ms = int((time.time() - room.round_started_at) * 1000)
        player.extra["ricochet_shots"] = shots
        player.extra["ricochet_blocks_left"] = 0
        player.solved = True
        player.solve_time_ms = elapsed_ms
        is_first = room.first_solver_id is None
        if is_first:
            room.first_solver_id = player.player_id
        par = int(room.extra.get("par_shots", 3))
        score = score_ricochet_clear(shots, par, elapsed_ms) + (150 if is_first and len(room.players) > 1 else 0)
        player.round_score = score
        player.total_score += score
        await broadcast_event(room, "success", f"{player.name} a nettoyé le niveau en {shots} tir(s) (+{score} pts)")
        if check_all_players_done(room):
            await conclude_round(room)
        else:
            if is_first:
                await schedule_finish_countdown(room, 20)
            await broadcast_room(room)
        return True

    # --- GAMEDLE ---
    if gt == "gamedle" and action == "guess_gamedle":
        target = GAMEDLE_CATALOG.by_id.get(room.extra.get("game_id"))
        if not target:
            return True
        raw_title = str(msg.get("title", "")).strip()
        guess_entry = GAMEDLE_CATALOG.resolve(raw_title)
        if guess_entry is None:
            await send_toast(player, "warn", f"Jeu inconnu : « {raw_title} » — choisis dans la liste.")
            return True
        rows = player.extra.setdefault("gamedle_rows", [])
        if any(r["id"] == guess_entry.id for r in rows):
            await send_toast(player, "info", f"{guess_entry.title} a déjà été proposé.")
            return True

        compared = GAMEDLE_CATALOG.compare(target, guess_entry)
        rows.append(compared)
        player.attempts.append({"guess": guess_entry.title, "correct": compared["correct"]})

        if compared["correct"]:
            elapsed_ms = int((time.time() - room.round_started_at) * 1000)
            player.solved = True
            player.solve_time_ms = elapsed_ms
            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id
            base = max(150, 1200 - (len(rows) - 1) * 110)
            score = base + (200 if is_first and len(room.players) > 1 else 0)
            player.round_score = score
            player.total_score += score
            await broadcast_event(room, "success", f"{player.name} a trouvé {target.title} en {len(rows)} essai(s) (+{score} pts)")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 20)
                await broadcast_room(room)
            return True

        if len(rows) == 4:
            await send_toast(player, "info", "Indice 1 débloqué : pays du studio !")
        elif len(rows) == 7:
            await send_toast(player, "info", "Indice 2 débloqué : description du jeu !")
        await broadcast_room(room)
        return True

    # --- ANIMEDLE ---
    if gt == "animedle" and action in ("guess_animedle", "skip_animedle_clue"):
        anime = ANIME_CATALOG.by_id.get(room.extra.get("anime_id"))
        if not anime:
            return True
        cur_st = min(max(player.clue_stage, 1), ANIMEDLE_MAX_STAGES)

        if action == "skip_animedle_clue":
            if cur_st >= ANIMEDLE_MAX_STAGES:
                player.gave_up = True
                await send_toast(player, "warn", f"Dernier screen atteint — c'était {anime.title}")
                if check_all_players_done(room):
                    await conclude_round(room)
                else:
                    await broadcast_room(room)
                return True
            player.attempts.append({"guess": f"Screen suivant ({cur_st + 1}/{ANIMEDLE_MAX_STAGES})", "correct": False, "stage": cur_st})
            player.clue_stage = cur_st + 1
            await send_toast(player, "info", f"Screenshot {cur_st + 1}/{ANIMEDLE_MAX_STAGES} + nouvel indice débloqué")
            await broadcast_room(room)
            return True

        raw_guess = str(msg.get("title", "")).strip()
        if not raw_guess:
            return True
        if ANIME_CATALOG.matches(anime, raw_guess):
            elapsed_ms = int((time.time() - room.round_started_at) * 1000)
            player.attempts.append({"guess": anime.title, "correct": True, "stage": cur_st})
            player.solved = True
            player.solve_time_ms = elapsed_ms
            is_first = room.first_solver_id is None
            if is_first:
                room.first_solver_id = player.player_id
            base = ANIMEDLE_STAGE_SCORES.get(cur_st, 300)
            score = base + (200 if is_first and len(room.players) > 1 else 0)
            player.round_score = score
            player.total_score += score
            await broadcast_event(room, "success", f"{player.name} a trouvé au screen {cur_st}/{ANIMEDLE_MAX_STAGES} (+{score} pts)")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                if is_first:
                    await schedule_finish_countdown(room, 15)
                await broadcast_room(room)
            return True

        player.attempts.append({"guess": raw_guess, "correct": False, "stage": cur_st})
        if len(player.attempts) >= ANIMEDLE_MAX_STAGES or cur_st >= ANIMEDLE_MAX_STAGES:
            player.gave_up = True
            await send_toast(player, "error", f"Plus d'essais — c'était {anime.title}")
            if check_all_players_done(room):
                await conclude_round(room)
            else:
                await broadcast_room(room)
        else:
            player.clue_stage = cur_st + 1
            await send_toast(player, "error", f"Non : « {raw_guess} » — screen {cur_st + 1}/{ANIMEDLE_MAX_STAGES} débloqué")
            await broadcast_room(room)
        return True

    return False
