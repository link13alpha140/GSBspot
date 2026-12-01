from fastapi.testclient import TestClient

from data.borders import BORDER_GRAPH
from data.movies import MOVIE_CATALOG
from server import ROOMS, app


def recv_state(ws):
    for _ in range(10):
        msg = ws.receive_json()
        if msg.get("type") == "room_state":
            return msg
    raise AssertionError("Did not receive room_state")


def test_health_and_catalogs():
    client = TestClient(app)
    h = client.get("/health").json()
    assert h["status"] == "ok"
    assert h["countries"] >= 140
    assert h["movies"] >= 80
    assert len(client.get("/api/catalog/countries").json()) >= 140
    assert len(client.get("/api/catalog/movies").json()) >= 80


def test_authentic_borderspot_rules_and_western_sahara():
    # Official example: France -> Poland via Germany (tick) vs Switzerland (wave detour) vs Brazil (cross)
    assert BORDER_GRAPH.evaluate_guess("FR", "PL", set(), "DE") == "tick"
    assert BORDER_GRAPH.evaluate_guess("FR", "PL", set(), "CH") == "wave"
    assert BORDER_GRAPH.evaluate_guess("FR", "PL", set(), "BR") == "cross"

    # Official overseas/Western Sahara rules: Spain-Morocco connected, France-Brazil NOT connected,
    # Western Sahara (EH) is a separate step between Morocco (MA) and Mauritania (MR)!
    assert "MA" in BORDER_GRAPH.adj["ES"]
    assert "BR" not in BORDER_GRAPH.adj["FR"]
    assert "MR" not in BORDER_GRAPH.adj["MA"]
    assert BORDER_GRAPH.shortest_path("MA", "MR") == ["MA", "EH", "MR"]


def test_borderspot_two_player_room_errors_and_win():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "avatar": "⚡", "game_type": "borderspot"})
        st1 = recv_state(ws1)
        code = st1["code"]

        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "avatar": "🔥"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert len(st2["players"]) == 2

        ws1.send_json({"action": "set_difficulty", "difficulty": "medium"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)

        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "playing"
        assert st1["difficulty"] == "medium"

        room = ROOMS[code]
        opt_path = room.border_optimal_path
        assert len(opt_path) == 5  # 3 intermediate countries on Medium!

        # Player 1 guesses an off-course country (e.g. different continent) -> classified as 'cross' (errors = 1)
        off_course = next(
            c for c in BORDER_GRAPH.countries
            if c not in opt_path and BORDER_GRAPH.evaluate_guess(room.border_start, room.border_end, set(), c) == "cross"
        )
        ws1.send_json({"action": "guess_border", "country": BORDER_GRAPH.countries[off_course].name_fr})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["borderspot"]["my_errors"] == 1
        assert st1["borderspot"]["my_visited"][0]["status"] == "cross"

        # Player 1 guesses optimal intermediate countries in REVERSE order (authentic Borderspot allows any order!)
        for hop in reversed(opt_path[1:-1]):
            ws1.send_json({"action": "guess_border", "country": BORDER_GRAPH.countries[hop].name_fr})
            st1 = recv_state(ws1)
            _ = recv_state(ws2)

        assert st1["borderspot"]["my_solved"] is True
        p1 = next(p for p in st1["players"] if p["name"] == "Aramis")
        assert p1["round_score"] >= 1000
        assert p1["errors"] == 1

        # Player 2 gives up -> round concludes and reveals optimal path in blue to everyone
        ws2.send_json({"action": "give_up"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "round_over"
        assert len(st2["borderspot"]["optimal_path"]) == len(opt_path)


def test_moviespot_blur_poster_guess_and_relaunch_when_nobody_finds():
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws1, client.websocket_connect("/ws") as ws2:
        ws1.send_json({"action": "create_room", "name": "Aramis", "avatar": "⚡", "game_type": "moviespot"})
        st1 = recv_state(ws1)
        code = st1["code"]

        ws2.send_json({"action": "join_room", "code": code, "name": "Pote", "avatar": "🔥"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)

        ws1.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        _ = recv_state(ws2)
        assert st1["phase"] == "playing"
        assert "answer" not in st1["moviespot"]

        # Verify server-side blurred poster returns valid JPEG
        poster_resp = client.get(st1["moviespot"]["poster_url"])
        assert poster_resp.status_code == 200
        assert poster_resp.headers["content-type"].startswith("image/jpeg")
        assert len(poster_resp.content) > 2000

        # Both players give up -> nobody_found = True, Player 2 can relaunch!
        ws1.send_json({"action": "give_up"})
        _ = recv_state(ws1)
        _ = recv_state(ws2)
        ws2.send_json({"action": "give_up"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "round_over"
        assert st1["moviespot"]["nobody_found"] is True
        assert "answer" in st1["moviespot"]

        # Non-host player relaunches cleanly!
        ws2.send_json({"action": "start_round"})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st1["phase"] == "playing"
        assert st1["round_number"] == 2

        # Player 2 guesses right on attempt 1 -> gets 1000 + 250 first bonus = 1250!
        movie = MOVIE_CATALOG.by_id[ROOMS[code].movie_id]
        ws2.send_json({"action": "guess_movie", "title": movie.title_fr})
        st1 = recv_state(ws1)
        st2 = recv_state(ws2)
        assert st2["moviespot"]["my_solved"] is True
        p2 = next(p for p in st2["players"] if p["name"] == "Pote")
        assert p2["round_score"] == 1250
