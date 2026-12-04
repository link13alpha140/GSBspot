from fastapi.testclient import TestClient

from data.animes import ANIME_CATALOG
from data.borders import BORDER_GRAPH
from data.clues import CLUE_BY_ID
from data.flags import FLAG_CATALOG
from data.gamedle import GAMEDLE_CATALOG
from data.movies import MOVIE_CATALOG
from data.music import MUSIC_CATALOG
from data.words import SPELL_BY_ID
from server import ROOMS, app


def recv_state(ws):
    for _ in range(10):
        msg = ws.receive_json()
        if msg.get("type") == "room_state":
            return msg
    raise AssertionError("Did not receive room_state")


def test_health_and_large_catalogs():
    client = TestClient(app)
    h = client.get("/health").json()
    assert h["status"] == "ok"
    assert h["countries"] >= 150
    assert h["movies"] >= 500
    assert h["trailers"] >= 500
    assert h["flags"] >= 190
    assert h["tracks"] >= 200
    assert h["facts"] >= 75
    assert h["wordspot_words"] >= 300
    assert h["spell_words"] >= 100
    assert h["clue_worlds"] >= 20
    assert h["rank_categories"] >= 18
    assert h["gamedle_games"] >= 110
    assert h["animes"] >= 200
    assert len(client.get("/api/catalog/countries").json()) >= 150
    assert len(client.get("/api/catalog/movies").json()) >= 500
    assert len(client.get("/api/catalog/flags").json()) >= 190
    assert len(client.get("/api/catalog/songs").json()) >= 200
    assert len(client.get("/api/catalog/albums").json()) >= 150
    assert len(client.get("/api/catalog/gamedle").json()) >= 110
    assert len(client.get("/api/catalog/animes").json()) >= 200


def test_authentic_borderspot_rules_and_western_sahara():
    assert BORDER_GRAPH.evaluate_guess("FR", "PL", set(), "DE") == "tick"
    assert BORDER_GRAPH.evaluate_guess("FR", "PL", set(), "CH") == "wave"
    assert BORDER_GRAPH.evaluate_guess("FR", "PL", set(), "BR") == "cross"
    assert "MA" in BORDER_GRAPH.adj["ES"]
    assert "BR" not in BORDER_GRAPH.adj["FR"]
    assert "MR" not in BORDER_GRAPH.adj["MA"]
    assert "EH" in BORDER_GRAPH.adj["MA"] and "MR" in BORDER_GRAPH.adj["EH"]
    assert BORDER_GRAPH.evaluate_guess("MA", "MR", set(), "EH") == "tick"


def test_borderspot_progressive_difficulty_cycle_and_multiplayer():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "color": "#3b82f6", "game_type": "borderspot"})
        st1 = recv_state(ws1)
        code = st1["code"]

        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "color": "#10b981"})
        _ = recv_state(ws1)
        st2 = recv_state(ws2)
        assert len(st2["players"]) == 2

        expected_cycle = ["easy", "medium", "hard", "expert", "impossible", "easy"]
        for round_idx, expected_diff in enumerate(expected_cycle):
            ws1.send_json({"action": "start_round"})
            st1 = recv_state(ws1)
            st2 = recv_state(ws2)
            assert st1["phase"] == "playing"
            assert st1["difficulty"] == expected_diff

            room = ROOMS[code]
            opt_path = room.border_optimal_path

            if round_idx == 0:
                # Round 1 (easy): test off-course cross error + reverse-order win
                off_course = next(
                    c for c in BORDER_GRAPH.countries
                    if c not in opt_path and BORDER_GRAPH.evaluate_guess(room.border_start, room.border_end, set(), c) == "cross"
                )
                ws1.send_json({"action": "guess_border", "country": BORDER_GRAPH.countries[off_course].name_fr})
                st1 = recv_state(ws1)
                _ = recv_state(ws2)
                assert st1["borderspot"]["my_errors"] == 1
                assert st1["borderspot"]["my_visited"][0]["status"] == "cross"

                for hop in reversed(opt_path[1:-1]):
                    ws1.send_json({"action": "guess_border", "country": BORDER_GRAPH.countries[hop].name_fr})
                    st1 = recv_state(ws1)
                    _ = recv_state(ws2)

                assert st1["borderspot"]["my_solved"] is True
                ws2.send_json({"action": "give_up"})
                st1 = recv_state(ws1)
                st2 = recv_state(ws2)
                assert st1["phase"] == "round_over"
                assert len(st2["borderspot"]["optimal_path"]) == len(opt_path)
            else:
                # Quickly finish remaining rounds to verify full 6-round progression cycle
                ws1.send_json({"action": "give_up"})
                _ = recv_state(ws1)
                _ = recv_state(ws2)
                ws2.send_json({"action": "give_up"})
                st1 = recv_state(ws1)
                _ = recv_state(ws2)
                assert st1["phase"] == "round_over"


def test_affichespot_blur_poster_guess_and_relaunch():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "color": "#3b82f6", "game_type": "affichespot"})
        st1 = recv_state(ws1)
        code = st1["code"]

        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "color": "#f59e0b"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)

        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["phase"] == "playing"
        assert "answer" not in st1["affichespot"]

        poster_resp = client.get(st1["affichespot"]["poster_url"])
        assert poster_resp.status_code == 200
        assert poster_resp.headers["content-type"].startswith("image/jpeg")
        assert len(poster_resp.content) > 2000

        ws1.send_json({"action": "give_up"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)
        ws2.send_json({"action": "give_up"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["phase"] == "round_over"
        assert st1["affichespot"]["nobody_found"] is True
        assert "answer" in st1["affichespot"]

        ws2.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "playing"

        movie = MOVIE_CATALOG.by_id[ROOMS[code].movie_id]
        ws2.send_json({"action": "guess_affiche", "title": movie.title_fr})
        _ = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st2["affichespot"]["my_solved"] is True
        p2 = next(p for p in st2["players"] if p["name"] == "Pote")
        assert p2["round_score"] == 1250


def test_moviespot_trailer_clues_progression_and_broken_fallback():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "color": "#3b82f6", "game_type": "moviespot"})
        st1 = recv_state(ws1)
        code = st1["code"]
        assert st1["game_type"] == "moviespot"

        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "color": "#10b981"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)

        # Round 1: starts at easy, clue 1s
        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "playing"
        assert st1["difficulty"] == "easy"
        mv1 = st1["moviespot"]
        assert mv1["clue_steps"] == [1, 3, 6, 10]
        assert mv1["allowed_sec"] == 1
        assert mv1["next_sec"] == 3
        assert len(mv1["youtube_id"]) == 11
        assert mv1["start_seconds"] >= 16
        assert "answer" not in mv1

        # Broken trailer fallback replaces the movie without changing round number
        first_vid = mv1["youtube_id"]
        ws2.send_json({"action": "skip_broken_trailer"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["round_number"] == 1
        assert st1["moviespot"]["youtube_id"] != first_vid

        # Player 1 skips 1s -> 3s, then guesses wrong -> 6s, then solves at 6s
        ws1.send_json({"action": "skip_moviespot_clue"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["moviespot"]["allowed_sec"] == 3
        assert st1["moviespot"]["next_sec"] == 6

        ws1.send_json({"action": "guess_moviespot", "title": "Film Qui N Existe Pas XYZ"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["moviespot"]["allowed_sec"] == 6
        assert st1["moviespot"]["next_sec"] == 10

        movie = MOVIE_CATALOG.by_id[ROOMS[code].movie_id]
        ws1.send_json({"action": "guess_moviespot", "title": movie.title_en})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["moviespot"]["my_solved"] is True
        assert st1["moviespot"]["reveal"] is True
        assert st1["moviespot"]["answer"]["title_fr"] == movie.title_fr
        p1 = next(p for p in st1["players"] if p["name"] == "Aramis")
        assert p1["round_score"] == 900  # 650 (stage 3 / 6s) + 250 first-solver bonus

        # Player 2 gives up -> round over
        ws2.send_json({"action": "give_up"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "round_over"
        assert st2["moviespot"]["reveal"] is True

        # Round 2 progresses automatically to medium
        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["difficulty"] == "medium"

        # Switching to fixed difficulty 'hard' works
        ws1.send_json({"action": "set_moviespot_difficulty", "difficulty": "hard"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["moviespot_difficulty_mode"] == "hard"
        assert st1["next_difficulty"] == "hard"


def test_flagspot_progressive_peeks_scoring_and_five_attempts():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "color": "#3b82f6", "game_type": "flagspot"})
        st1 = recv_state(ws1)
        code = st1["code"]
        assert st1["game_type"] == "flagspot"

        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "color": "#10b981"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)

        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "playing"
        assert st1["difficulty"] == "easy"
        fs1 = st1["flagspot"]
        assert fs1["max_attempts"] == 5
        assert fs1["peeks_count"] == 0
        assert fs1["potential_score"] == 1000
        assert fs1["first_peek_free"] is True
        assert "answer" not in fs1

        # Covered card image loads cleanly
        r0 = client.get(fs1["flag_url"])
        assert r0.status_code == 200
        assert r0.headers["content-type"].startswith("image/jpeg")

        # 1st peek is free and increases next_radius_px
        r_before = fs1["next_radius_px"]
        ws1.send_json({"action": "flag_peek", "x": 0.25, "y": 0.5})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        fs1 = st1["flagspot"]
        assert fs1["peeks_count"] == 1
        assert fs1["potential_score"] == 1000
        assert fs1["revealed_pct"] > 0.0
        assert fs1["next_radius_px"] > r_before

        # More peeks grow larger and reduce potential score
        r_second = fs1["next_radius_px"]
        ws1.send_json({"action": "flag_peek", "x": 0.75, "y": 0.5})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        ws1.send_json({"action": "flag_peek", "x": 0.5, "y": 0.25})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        fs1 = st1["flagspot"]
        assert fs1["peeks_count"] == 3
        assert fs1["next_radius_px"] > r_second
        assert fs1["potential_score"] < 1000

        r3 = client.get(fs1["flag_url"])
        assert r3.status_code == 200 and len(r3.content) > 2000

        # Player 1 solves on 1st attempt after 3 peeks
        target = FLAG_CATALOG.by_code[ROOMS[code].flag_code]
        expected_base = fs1["potential_score"]
        ws1.send_json({"action": "guess_flag", "country": target.name_fr})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["flagspot"]["my_solved"] is True
        assert st1["flagspot"]["reveal"] is True
        assert st1["flagspot"]["answer"]["code"] == target.code
        p1 = next(p for p in st1["players"] if p["name"] == "Aramis")
        assert p1["round_score"] == expected_base + 150

        # Player 2 burns all 5 wrong attempts -> auto gave_up -> round_over
        wrong_flags = [f for f in FLAG_CATALOG.flags if f.code != target.code][:5]
        for wf in wrong_flags:
            ws2.send_json({"action": "guess_flag", "country": wf.name_fr})
            st1 = recv_state(ws1)
            st2 = recv_state(ws2)
        assert st2["flagspot"]["my_gave_up"] is True
        assert st1["phase"] == "round_over"

        # Round 2 progresses automatically to medium
        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["difficulty"] == "medium"


def test_all_ten_extra_allspot_games_end_to_end():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "color": "#3b82f6", "game_type": "songspot"})
        st1 = recv_state(ws1)
        code = st1["code"]
        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "color": "#10b981"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)

        def switch_and_start(gt: str):
            ws1.send_json({"action": "switch_game", "game_type": gt})
            _ = recv_state(ws1)
            _ = recv_state(ws2)
            ws1.send_json({"action": "start_round"})
            return recv_state(ws1), recv_state(ws2)

        # 1. Songspot
        s1, _ = switch_and_start("songspot")
        assert s1["songspot"]["allowed_sec"] == 0.1
        ws1.send_json({"action": "skip_song_clue"})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["songspot"]["allowed_sec"] == 0.5
        track = MUSIC_CATALOG.by_id[ROOMS[code].extra["track_id"]]
        ws1.send_json({"action": "guess_song", "guess": track.title})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["songspot"]["my_solved"] is True
        ws2.send_json({"action": "give_up"})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["phase"] == "round_over"

        # 2. Coverspot
        s1, _ = switch_and_start("coverspot")
        cov_r = client.get(s1["coverspot"]["cover_url"])
        assert cov_r.status_code == 200 and cov_r.headers["content-type"].startswith("image/jpeg")
        track = MUSIC_CATALOG.by_id[ROOMS[code].extra["track_id"]]
        ws1.send_json({"action": "guess_cover", "guess": track.album})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["coverspot"]["my_solved"] is True
        ws2.send_json({"action": "give_up"})
        assert recv_state(ws1)["phase"] == "round_over"
        _ = recv_state(ws2)

        # 3. Colorspot
        s1, _ = switch_and_start("colorspot")
        r_t, g_t, b_t = ROOMS[code].extra["r"], ROOMS[code].extra["g"], ROOMS[code].extra["b"]
        ws1.send_json({"action": "submit_color", "r": r_t, "g": g_t, "b": b_t})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["colorspot"]["my_accuracy"] == 100.0
        ws2.send_json({"action": "submit_color", "r": 0, "g": 0, "b": 0})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["phase"] == "round_over" and len(s1["colorspot"]["all_guesses"]) == 2

        # 4. Wordspot
        s1, _ = switch_and_start("wordspot")
        secret = ROOMS[code].extra["secret"]
        ws1.send_json({"action": "guess_word", "word": "ARBRE" if secret != "ARBRE" else "AVION"})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert len(s1["wordspot"]["rows"]) == 1
        ws1.send_json({"action": "guess_word", "word": secret})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["wordspot"]["my_solved"] is True
        ws2.send_json({"action": "give_up"})
        assert recv_state(ws1)["phase"] == "round_over"
        _ = recv_state(ws2)

        # 5. Factspot
        s1, _ = switch_and_start("factspot")
        items = ROOMS[code].extra["items"]
        assert len(items) == 5
        for it in items:
            ws1.send_json({"action": "answer_fact", "choice": it["is_fact"]})
            s1 = recv_state(ws1)
            _ = recv_state(ws2)
        assert s1["factspot"]["my_solved"] is True
        assert s1["factspot"]["correct_count"] == 5
        ws2.send_json({"action": "give_up"})
        assert recv_state(ws1)["phase"] == "round_over"
        _ = recv_state(ws2)

        # 6. Cluespot
        s1, _ = switch_and_start("cluespot")
        world = CLUE_BY_ID[ROOMS[code].extra["world_id"]]
        ws1.send_json({"action": "use_clue_hint"})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["cluespot"]["hints_used"] == 1
        ws1.send_json({"action": "guess_clue", "word": world.ring_90[0]})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["cluespot"]["guesses"][0]["warmth"] >= 85.0
        ws1.send_json({"action": "guess_clue", "word": world.secret})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["cluespot"]["my_solved"] is True
        ws2.send_json({"action": "give_up"})
        assert recv_state(ws1)["phase"] == "round_over"
        _ = recv_state(ws2)

        # 7. Countspot
        s1, _ = switch_and_start("countspot")
        exact_n = ROOMS[code].extra["target_count"]
        ws1.send_json({"action": "submit_count", "guess": exact_n})
        _ = recv_state(ws1)
        _ = recv_state(ws2)
        ws2.send_json({"action": "submit_count", "guess": exact_n + 20})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["phase"] == "round_over"
        assert s1["countspot"]["target_count"] == exact_n

        # 8. Spellspot
        s1, _ = switch_and_start("spellspot")
        sw = SPELL_BY_ID[ROOMS[code].extra["spell_id"]]
        ws1.send_json({"action": "guess_spell", "word": sw.word})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["spellspot"]["my_solved"] is True
        ws2.send_json({"action": "give_up"})
        assert recv_state(ws1)["phase"] == "round_over"
        _ = recv_state(ws2)

        # 9. Rankspot
        s1, _ = switch_and_start("rankspot")
        for slot in range(5):
            ws1.send_json({"action": "place_rank", "slot": slot})
            _ = recv_state(ws1)
            _ = recv_state(ws2)
        for slot in reversed(range(5)):
            ws2.send_json({"action": "place_rank", "slot": slot})
            s1 = recv_state(ws1)
            _ = recv_state(ws2)
        assert s1["phase"] == "round_over"
        assert len(s1["rankspot"]["all_rankings"]) == 2
        assert all(p["round_score"] >= 500 for p in s1["players"])

        # 10. Ricochet
        s1, _ = switch_and_start("ricochet")
        assert len(s1["ricochet"]["blocks"]) >= 9
        ws1.send_json({"action": "ricochet_progress", "shots": 1, "blocks_left": 5})
        _ = recv_state(ws1)
        _ = recv_state(ws2)
        ws1.send_json({"action": "finish_ricochet", "shots": 2})
        s1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert s1["ricochet"]["my_solved"] is True
        ws2.send_json({"action": "give_up"})
        assert recv_state(ws1)["phase"] == "round_over"
        _ = recv_state(ws2)

def test_shuffle_mode_picks_random_games_and_difficulties():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1:
        ws1.send_json({"action": "create_room", "name": "Aramis", "color": "#3b82f6", "game_type": "shuffle"})
        st = recv_state(ws1)
        assert st["shuffle_mode"] is True
        assert st["selected_mode"] == "shuffle"
        assert st["phase"] == "lobby"

        seen_games = []
        for _ in range(16):
            ws1.send_json({"action": "start_round"})
            st = recv_state(ws1)
            assert st["shuffle_mode"] is True
            assert st["selected_mode"] == "shuffle"
            assert st["game_type"] != "shuffle"
            assert st["phase"] == "playing"
            seen_games.append(st["game_type"])
            ws1.send_json({"action": "give_up"})
            st = recv_state(ws1)
            assert st["phase"] == "round_over"

        assert len(set(seen_games)) == 16


def test_gamedle_columns_arrows_hints_and_multiplayer():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "color": "#3b82f6", "game_type": "gamedle"})
        st1 = recv_state(ws1)
        code = st1["code"]
        assert st1["game_type"] == "gamedle"

        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "color": "#10b981"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)

        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["phase"] == "playing"
        gd1 = st1["gamedle"]
        assert len(gd1["columns"]) == 6
        assert gd1["attempts_count"] == 0
        assert gd1["hints"] == []
        assert gd1["next_hint_at"] == 4
        assert "answer" not in gd1

        target = GAMEDLE_CATALOG.by_id[ROOMS[code].extra["game_id"]]
        wrong_games = [g for g in GAMEDLE_CATALOG.games if g.id != target.id][:7]

        # Make 1st wrong guess and check comparative cells + arrow direction
        g0 = wrong_games[0]
        ws1.send_json({"action": "guess_gamedle", "title": g0.title})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        gd1 = st1["gamedle"]
        assert gd1["attempts_count"] == 1
        row0 = gd1["rows"][0]
        assert row0["correct"] is False
        year_cell = next(c for c in row0["cells"] if c["key"] == "year")
        if target.year > g0.year:
            assert year_cell["arrow"] == "up"
        elif target.year < g0.year:
            assert year_cell["arrow"] == "down"
        else:
            assert year_cell["state"] == "exact" and year_cell["arrow"] is None

        # Duplicate guess should be ignored (toast only, no room_state broadcast)
        ws1.send_json({"action": "guess_gamedle", "title": g0.title})
        dup_msg = ws1.receive_json()
        assert dup_msg["type"] == "toast"

        # 3 more wrong guesses -> 4 total -> Hint 1 (country) unlocks automatically
        for wg in wrong_games[1:4]:
            ws1.send_json({"action": "guess_gamedle", "title": wg.title})
            st1 = recv_state(ws1)
            _ = recv_state(ws2)
        gd1 = st1["gamedle"]
        assert gd1["attempts_count"] == 4
        assert len(gd1["hints"]) == 1
        assert gd1["hints"][0]["value"] == target.country
        assert gd1["next_hint_at"] == 7

        # 3 more wrong guesses -> 7 total -> Hint 2 (clue) unlocks automatically
        for wg in wrong_games[4:7]:
            ws1.send_json({"action": "guess_gamedle", "title": wg.title})
            st1 = recv_state(ws1)
            _ = recv_state(ws2)
        gd1 = st1["gamedle"]
        assert gd1["attempts_count"] == 7
        assert len(gd1["hints"]) == 2
        assert gd1["hints"][1]["value"] == target.clue
        assert gd1["next_hint_at"] is None

        # Now solve with exact target title
        ws1.send_json({"action": "guess_gamedle", "title": target.title})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["gamedle"]["my_solved"] is True
        assert st1["gamedle"]["reveal"] is True
        assert st1["gamedle"]["answer"]["id"] == target.id
        assert st1["gamedle"]["rows"][0]["correct"] is True
        assert all(c["state"] == "exact" for c in st1["gamedle"]["rows"][0]["cells"])
        p1 = next(p for p in st1["players"] if p["name"] == "Aramis")
        assert p1["round_score"] >= 350

        # Player 2 gives up -> round_over
        ws2.send_json({"action": "give_up"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "round_over"
        assert st2["gamedle"]["reveal"] is True


def test_animedle_screenshots_clues_anti_cheat_and_multiplayer():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "color": "#3b82f6", "game_type": "animedle"})
        st1 = recv_state(ws1)
        code = st1["code"]
        assert st1["game_type"] == "animedle"

        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "color": "#10b981"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)

        # Round 1: starts at easy, 1 unlocked screenshot, 0 text clues
        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["phase"] == "playing"
        assert st1["difficulty"] == "easy"
        ad1 = st1["animedle"]
        assert ad1["stage"] == 1
        assert ad1["unlocked_count"] == 1
        assert len(ad1["still_urls"]) == 1
        assert ad1["clues"] == []
        assert "answer" not in ad1

        # Screenshot proxy returns valid JPEG and cover is 403 before reveal
        still_r = client.get(ad1["still_urls"][0])
        assert still_r.status_code == 200
        assert still_r.headers["content-type"].startswith("image/jpeg")
        assert len(still_r.content) > 1000
        cover_blocked = client.get(f"/api/anime_cover/{code}/{st1['round_token']}")
        assert cover_blocked.status_code == 403

        # Skip to screen 2 -> unlocks Year clue, then wrong guess -> screen 3 -> Genres clue
        ws1.send_json({"action": "skip_animedle_clue"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["animedle"]["stage"] == 2
        assert len(st1["animedle"]["still_urls"]) == 2
        assert len(st1["animedle"]["clues"]) == 1

        ws1.send_json({"action": "guess_animedle", "title": "Anime Inexistant XYZ"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["animedle"]["stage"] == 3
        assert len(st1["animedle"]["still_urls"]) == 3
        assert len(st1["animedle"]["clues"]) >= 2

        # Solve using romaji title -> reveals all 6 screens + cover + score (800 + 200 first bonus)
        anime = ANIME_CATALOG.by_id[ROOMS[code].extra["anime_id"]]
        ws1.send_json({"action": "guess_animedle", "title": anime.title_romaji})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["animedle"]["my_solved"] is True
        assert st1["animedle"]["reveal"] is True
        assert len(st1["animedle"]["still_urls"]) == 6
        assert st1["animedle"]["answer"]["id"] == anime.id
        p1 = next(p for p in st1["players"] if p["name"] == "Aramis")
        assert p1["round_score"] == 1000

        # Cover is now allowed after solve
        cover_ok = client.get(st1["animedle"]["cover_url"])
        assert cover_ok.status_code == 200
        assert cover_ok.headers["content-type"].startswith("image/jpeg")

        # Player 2 gives up -> round_over
        ws2.send_json({"action": "give_up"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "round_over"
        assert st2["animedle"]["reveal"] is True

        # Round 2 progresses automatically to medium; host can also pick fixed hard
        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["difficulty"] == "medium"

        ws1.send_json({"action": "set_animedle_difficulty", "difficulty": "hard"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["animedle_difficulty_mode"] == "hard"
        assert st1["next_difficulty"] == "hard"
