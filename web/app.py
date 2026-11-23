import os
import sys
import subprocess
import threading
from pathlib import Path
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash, jsonify

BASE_DIR = Path(__file__).resolve().parent.parent
RENDERS_DIR = BASE_DIR / "data" / "renders"
QUEUE_DIR = BASE_DIR / "data" / "queue"
DONE_DIR = BASE_DIR / "data" / "done"

# Ensure directories exist
for directory in [RENDERS_DIR, QUEUE_DIR, DONE_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "vicecut-studio-local-key")

# In-memory execution tracking
pipeline_lock = threading.Lock()
pipeline_state = {
    "status": "Idle",
    "last_run": None,
    "last_type": None,
    "current_job": None,
    "output_log": ""
}

def run_job_async(cmd, job_name):
    global pipeline_state
    with pipeline_lock:
        pipeline_state["status"] = f"Running: {job_name}"
        pipeline_state["current_job"] = job_name
        pipeline_state["output_log"] = f"Started {job_name} at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    
    try:
        process = subprocess.Popen(
            cmd,
            cwd=str(BASE_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            shell=False
        )
        for line in process.stdout:
            with pipeline_lock:
                pipeline_state["output_log"] += line
                if len(pipeline_state["output_log"]) > 10000:
                    pipeline_state["output_log"] = pipeline_state["output_log"][-10000:]
        process.wait()
        
        with pipeline_lock:
            if process.returncode == 0:
                pipeline_state["status"] = "Success"
            else:
                pipeline_state["status"] = f"Failed (exit code {process.returncode})"
    except Exception as e:
        with pipeline_lock:
            pipeline_state["status"] = f"Error: {str(e)}"
            pipeline_state["output_log"] += f"\nException: {str(e)}"
    finally:
        with pipeline_lock:
            pipeline_state["last_run"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            pipeline_state["last_type"] = job_name
            pipeline_state["current_job"] = None


def get_renders():
    videos = []
    if RENDERS_DIR.exists():
        for f in RENDERS_DIR.iterdir():
            if f.is_file() and f.suffix.lower() in [".mp4", ".mov", ".mkv"]:
                stat = f.stat()
                videos.append({
                    "filename": f.name,
                    "size_mb": round(stat.st_size / (1024 * 1024), 2),
                    "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    "mtime": stat.st_mtime
                })
    videos.sort(key=lambda x: x["mtime"], reverse=True)
    return videos


def get_queue_items():
    items = []
    if QUEUE_DIR.exists():
        for f in QUEUE_DIR.glob("*.json"):
            items.append({
                "filename": f.name,
                "modified": datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            })
    return items


@app.route("/")
def index():
    renders = get_renders()
    last_render = renders[0] if renders else None
    queue_items = get_queue_items()
    with pipeline_lock:
        state_copy = dict(pipeline_state)
    return render_template(
        "index.html",
        renders=renders,
        last_render=last_render,
        queue_items=queue_items,
        pipeline=state_copy
    )


@app.route("/renders")
def list_renders():
    renders = get_renders()
    return render_template("renders.html", renders=renders)


@app.route("/render/<filename>")
def serve_render(filename):
    return send_from_directory(str(RENDERS_DIR), filename)


@app.route("/trigger/movies", methods=["POST"])
def trigger_movies():
    movie_name = request.form.get("movie_name", "").strip() or "latest blockbuster"
    youtube_url = request.form.get("youtube_url", "").strip() or None
    batch_count = request.form.get("batch_count", "1").strip()
    test_mode = request.form.get("test_mode") == "on"

    if pipeline_state.get("current_job"):
        flash("A pipeline job is already currently running!", "warning")
        return redirect(url_for("index"))

    cmd = [sys.executable, str(BASE_DIR / "ops" / "run_movies.py"), "--movie", movie_name]
    if youtube_url:
        cmd.extend(["--url", youtube_url])
    if batch_count and batch_count.isdigit() and int(batch_count) > 1:
        cmd.extend(["--batch", str(int(batch_count))])
    if test_mode:
        cmd.append("--test")

    thread = threading.Thread(target=run_job_async, args=(cmd, f"Movies: {movie_name}"))
    thread.daemon = True
    thread.start()

    flash(f"Triggered Movies pipeline for '{movie_name}' (test_mode={test_mode}, batch={batch_count})", "success")
    return redirect(url_for("index"))


@app.route("/trigger/travel", methods=["POST"])
def trigger_travel():
    destination = request.form.get("destination", "").strip() or "Kashmir India"
    youtube_url = request.form.get("youtube_url", "").strip() or None
    batch_count = request.form.get("batch_count", "1").strip()
    test_mode = request.form.get("test_mode") == "on"

    if pipeline_state.get("current_job"):
        flash("A pipeline job is already currently running!", "warning")
        return redirect(url_for("index"))

    cmd = [sys.executable, str(BASE_DIR / "ops" / "run_travel.py"), "--destination", destination]
    if youtube_url:
        cmd.extend(["--url", youtube_url])
    if batch_count and batch_count.isdigit() and int(batch_count) > 1:
        cmd.extend(["--batch", str(int(batch_count))])
    if test_mode:
        cmd.append("--test")

    thread = threading.Thread(target=run_job_async, args=(cmd, f"Travel: {destination}"))
    thread.daemon = True
    thread.start()

    flash(f"Triggered Travel pipeline for '{destination}' (test_mode={test_mode}, batch={batch_count})", "success")
    return redirect(url_for("index"))


@app.route("/api/status")
def api_status():
    with pipeline_lock:
        state_copy = dict(pipeline_state)
    return jsonify({
        "pipeline": state_copy,
        "renders_count": len(get_renders()),
        "queue_count": len(get_queue_items())
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
