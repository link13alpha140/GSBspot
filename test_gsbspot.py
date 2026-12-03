from fastapi.testclient import TestClient

from data.borders import BORDER_GRAPH
from data.flags import FLAG_CATALOG
from data.movies import MOVIE_CATALOG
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
    assert len(client.get("/api/catalog/countries").json()) >= 150
    assert len(client.get("/api/catalog/movies").json()) >= 500
    assert len(client.get("/api/catalog/flags").json()) >= 190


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
