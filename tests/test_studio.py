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
