import sys
from pathlib import Path
import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

def test_imports():
    from studio.intelligence import scout, scene_analyzer, face_eraser
    from studio.editor import core, movie_editor, travel_editor
    from studio.publisher import instagram, alerts
    assert scout is not None
    assert scene_analyzer is not None
    assert face_eraser is not None
    assert core is not None
    assert movie_editor is not None
    assert travel_editor is not None
    assert instagram is not None
    assert alerts is not None

def test_web_app():
    from web.app import app
    client = app.test_client()
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"ViceCut Studio" in resp.data

    resp_renders = client.get("/renders")
    assert resp_renders.status_code == 200
    assert b"Render Library" in resp_renders.data

    resp_api = client.get("/api/status")
    assert resp_api.status_code == 200
    data = resp_api.get_json()
    assert "pipeline" in data


def test_scene_scoring_logic():
    from studio.intelligence.scene_analyzer import score_scene
    # Test scoring dictionary shape and default contracts
    res_movie = score_scene("dummy.mp4", 0.0, 3.0, mode="movies")
    assert "score" in res_movie
    assert "type" in res_movie
    assert 0 <= res_movie["score"] <= 100

    res_travel = score_scene("dummy.mp4", 0.0, 3.0, mode="travel")
    assert "score" in res_travel
    assert res_travel["type"] == "cinematic_b_roll"


def test_batch_cli_interfaces():
    from ops.run_movies import generate_movie_caption
    from ops.run_travel import generate_travel_caption
    
    cap_m = generate_movie_caption("Dune", "doomsday")
    assert "DUNE" in cap_m
    assert "#dune" in cap_m

    cap_t = generate_travel_caption("Kashmir")
    assert "KASHMIR" in cap_t
    assert "#kashmir" in cap_t
