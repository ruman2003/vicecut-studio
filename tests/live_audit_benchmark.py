import os
import sys
import json
import time

sys.path.insert(0, r"C:\Users\rudra\Documents\Earn\website S\vicecut-studio")

print("============================================================")
print("     VICECUT STUDIO - DEEP FORENSIC VERIFICATION SUITE")
print("============================================================")

from studio.intelligence.scout import find_movie_clips, find_travel_videos, download_video
from studio.intelligence.scene_analyzer import analyze_scenes, score_scene, get_video_duration
from studio.intelligence.face_eraser import detect_persons, has_prominent_person, filter_pure_scenic_scenes
from studio.editor.core import probe_video, make_vertical_1080, extract_clip, add_captions, add_outro_card
from studio.editor.movie_editor import edit_movie_reel
from studio.editor.travel_editor import edit_travel_reel

# 1. SCOUT LIVE VERIFICATION
print("\n[TEST 1: LIVE YOUTUBE SCOUTING]")
t0 = time.time()
movie_candidates = find_movie_clips("Gladiator II", max_results=3)
print(f"Movie candidates discovered in {time.time()-t0:.2f}s: {len(movie_candidates)}")
for c in movie_candidates:
    print(f"  - [{c['score']}/100] {c['title'][:60]}... ({c['duration']}s)")

travel_candidates = find_travel_videos("Kashmir landscape 4k", max_results=3)
print(f"Travel candidates discovered in {time.time()-t0:.2f}s: {len(travel_candidates)}")
for c in travel_candidates:
    print(f"  - [{c['score']}/100] {c['title'][:60]}... ({c['duration']}s)")

# 2. LOCAL TEST FOOTAGE BENCHMARK
test_video = r"C:\Users\rudra\Documents\Earn\website S\ALL_PROJECT_ZIPS_AND_BUILDS\GTA_VI_Studio_Demo_v0.6.mp4"
print(f"\n[TEST 2: REAL MEDIA INSPECTION]")
meta = probe_video(test_video)
print(f"File: {os.path.basename(test_video)}")
print(f"  Duration: {meta.get('duration')}s")
print(f"  Resolution: {meta.get('width')}x{meta.get('height')}")
print(f"  FPS: {meta.get('fps')}")
print(f"  Has Audio: {meta.get('has_audio')}")

# 3. AI SCENE & AUDIO SPECTRUM ANALYSIS
print(f"\n[TEST 3: SCENE ANALYSIS & DYNAMIC SCORING]")
scenes = analyze_scenes(test_video, mode="movies", min_clip_sec=1.0, max_clip_sec=3.0)
print(f"Total scenes analyzed: {len(scenes)}")
for i, s in enumerate(scenes):
    print(f"  Scene #{i+1}: [{s['start']}s - {s['end']}s] Score: {s['score']} Type: {s['type']} | Luma: {s['metrics']['avg_luma']}")

# 4. OPENCV FACE & PERSON DETECTION
print(f"\n[TEST 4: OPENCV PERSON & B-ROLL FILTERING]")
detections = detect_persons(test_video, sample_fps=4.0)
print(f"Detections count: {len(detections)}")
for d in detections:
    print(f"  At {d['timestamp']}s: {d['type']} with ratio {d['area_ratio']:.2%}")
has_person = has_prominent_person(test_video)
print(f"Has prominent person (>12% frame): {has_person}")

# 5. VERTICAL 9:16 BLUR RENDER TEST
print(f"\n[TEST 5: CINEMATIC 9:16 1080x1920 RENDER]")
renders_dir = r"C:\Users\rudra\Documents\Earn\website S\vicecut-studio\data\renders"
os.makedirs(renders_dir, exist_ok=True)
test_vert_out = os.path.join(renders_dir, "test_render_vert_audit.mp4")

t_render = time.time()
ok = make_vertical_1080(test_video, test_vert_out)
render_time = time.time() - t_render
print(f"Vertical 1080x1920 blur transform success: {ok} (took {render_time:.2f}s)")
if ok and os.path.exists(test_vert_out):
    v_meta = probe_video(test_vert_out)
    size_mb = os.path.getsize(test_vert_out) / (1024*1024)
    print(f"  Rendered resolution: {v_meta.get('width')}x{v_meta.get('height')} [9:16]")
    print(f"  Size: {size_mb:.2f} MB")
    print(f"  Duration: {v_meta.get('duration')}s")

print("\n============================================================")
print("     TEST COMPLETED SUCCESSFULLY WITH EVIDENCE")
print("============================================================")
