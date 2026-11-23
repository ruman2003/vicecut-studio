# 🎬 ViceCut Studio

> **Autonomous Movie + Travel Reel Studio**  
> Precision AI video curation, automated 9:16 vertical video editing, and hands-free scheduled publishing to Instagram via GitHub Actions.

---

## 🌟 Overview

ViceCut Studio is a fully autonomous video reel creation and publishing engine engineered for high editorial standards. It runs two daily production pipelines:

1. **Movies Pipeline** 🍿  
   - Scouts official movie trailers, teasers, and high-impact action/dialogue clips from YouTube.
   - Detects dynamic scenes, beat drops, and dramatic dialogue.
   - Converts to 1080x1920 (9:16) with blur canvas fill, custom captions, pacing, and outro cards.
   - Posts automatically to the Movies Instagram account twice daily (11:00 AM IST & 3:00 PM IST).

2. **Travel Pipeline** 🏔️  
   - Scouts cinematic 4K/travel vlogs and documentaries for major destinations.
   - Removes prominent people and talking faces using OpenCV Haar cascades and scene filtering to retain pure scenic B-roll.
   - Strips original audio, mixes royalty-free cinematic music tracks, applies gentle color grade/fade, and crops to vertical 9:16.
   - Posts automatically to the Travel Instagram account twice daily (10:30 AM IST & 2:30 PM IST).

---

## 🏗️ Architecture

```
                       ┌───────────────────────────────┐
                       │     YouTube Intelligence      │
                       │     (yt-dlp / Search API)     │
                       └──────────────┬────────────────┘
                                      │
                         Raw Candidate Video Streams
                                      ▼
                       ┌───────────────────────────────┐
                       │    Scene & Quality Analyzer   │
                       │  (FFmpeg Motion / Energy /    │
                       │   OpenCV Face & Body Eraser)  │
                       └──────────────┬────────────────┘
                                      │
                         Selected High-Impact Cuts
                                      ▼
                       ┌───────────────────────────────┐
                       │       Core FFmpeg Editor      │
                       │  • 1080x1920 9:16 Canvas Fill │
                       │  • Cinematic Audio Mixing     │
                       │  • Outro Card & Text Captions │
                       └──────────────┬────────────────┘
                                      │
                         data/renders/output.mp4
                                      ▼
          ┌───────────────────────────┴───────────────────────────┐
          │                                                       │
          ▼                                                       ▼
┌───────────────────────────┐                           ┌───────────────────┐
│   Instagram Graph API     │                           │ Control Dashboard │
│  (Meta Container & Reel)  │                           │   (Flask / Web)   │
└─────────────┬─────────────┘                           └───────────────────┘
              │
              ▼
┌───────────────────────────┐
│ Incident Alert Watchdog   │
│  (Gmail SMTP Alerts)      │
└───────────────────────────┘
```

---

## 📁 Repository Structure

```
vicecut-studio/
├── .github/
│   └── workflows/
│       ├── movies-daily.yml       # GitHub Actions schedule for Movies pipeline
│       ├── travel-daily.yml       # GitHub Actions schedule for Travel pipeline
│       └── watchdog.yml           # Failure monitor & SMTP notification alert
├── data/
│   ├── done/                      # Published job histories
│   ├── queue/                     # Scheduled job manifests
│   └── renders/                   # Rendered MP4 output reels
├── ops/
│   ├── run_movies.py              # CLI runner for movies pipeline
│   ├── run_travel.py              # CLI runner for travel pipeline
│   └── test_local.py              # Local verification script
├── studio/
│   ├── editor/
│   │   ├── core.py                # FFmpeg engine: 9:16 framing, audio, concat
│   │   ├── movies_editor.py       # Movie trailer pacing, cuts, titles
│   │   └── travel_editor.py       # Pure B-roll scenery, audio stripping, grading
│   ├── intelligence/
│   │   ├── face_eraser.py         # Face & person rejection for travel shots
│   │   ├── scene_analyzer.py      # Motion, brightness, stability scorer
│   │   └── scout.py               # YouTube scout for trailers and vlogs
│   └── publisher/
│       ├── alerts.py              # Email alert dispatcher
│       └── instagram.py           # Instagram Graph API reel publisher
├── tests/                         # Pytest test suite
├── web/
│   ├── static/                    # CSS stylesheets
│   ├── templates/                 # Bootstrap dashboard & render gallery
│   ├── app.py                     # Flask control application
│   └── run.py                     # Local server launcher
├── requirements.txt               # Dependencies
└── README.md
```

---

## ⚙️ Setup & Installation

### 1. Prerequisites
- **Python**: 3.12 or newer
- **FFmpeg**: Must be installed and available in your system `PATH`
  - *Windows*: `winget install Gyan.FFmpeg` or `choco install ffmpeg`
  - *Ubuntu/Debian*: `sudo apt-get install -y ffmpeg libgl1`
  - *macOS*: `brew install ffmpeg`

### 2. Clone & Install Dependencies
```bash
git clone https://github.com/ruman2003/vicecut-studio.git
cd vicecut-studio

python -m venv venv
# On Windows:
.\venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

---

## 🧪 Local Testing (No Instagram Credentials Required)

You can run both pipelines locally in `--test` mode. The video will be scouted, analyzed, and fully rendered into `data/renders/` without attempting to publish to Instagram:

### Test Movies Pipeline
```bash
python ops/run_movies.py --movie "Oppenheimer" --test
```

### Test Travel Pipeline
```bash
python ops/run_travel.py --destination "Kashmir India" --test
```

### Launch the Control Dashboard
```bash
python web/run.py
```
Open [http://localhost:5000](http://localhost:5000) in your browser to:
- Monitor pipeline status and execution logs
- Trigger movie or travel renders with 1 click
- Browse and download completed reels from the render gallery

---

## 🔐 Required Secrets (GitHub Actions)

When running autonomously in GitHub Actions, add the following secrets to your GitHub repository (**Settings → Secrets and variables → Actions**):

| Secret Name | Description | Required For |
|---|---|---|
| `MOVIES_IG_TOKEN` | Meta User / Page Access Token for Movies account | Movie Reel Publishing |
| `MOVIES_IG_ACCOUNT_ID` | Instagram Professional / Creator Account ID | Movie Reel Publishing |
| `TRAVEL_IG_TOKEN` | Meta User / Page Access Token for Travel account | Travel Reel Publishing |
| `TRAVEL_IG_ACCOUNT_ID` | Instagram Professional / Creator Account ID | Travel Reel Publishing |
| `SMTP_USER` | Gmail address for sending alerts | Watchdog / Alerts |
| `SMTP_PASSWORD` | Gmail App Password (16 characters) | Watchdog / Alerts |
| `OWNER_EMAIL` | Destination email to receive alert notices | Watchdog / Alerts |
| `YOUTUBE_DATA_API_KEY` | Google Cloud YouTube Data API v3 Key *(optional)* | High-volume scout queries |

---

## 📱 How to Connect Instagram Accounts Later

When you are ready to publish reels live to Instagram:

1. **Convert Accounts**: Convert both Instagram accounts to **Professional / Business or Creator** accounts.
2. **Connect to Facebook Pages**: Connect each Instagram account to an associated Facebook Page under your Meta Business Manager.
3. **Create Meta Developer App**:
   - Go to [developers.facebook.com](https://developers.facebook.com).
   - Create a new App of type **Business**.
   - Add the **Instagram Graph API** product.
4. **Generate Permissions & Tokens**:
   - Grant permissions: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`.
   - Obtain a **Long-Lived Page Access Token** using the Graph API Explorer:
     ```
     GET /oauth/access_token?grant_type=fb_exchange_token&client_id={app-id}&client_secret={app-secret}&fb_exchange_token={short-lived-token}
     ```
   - Find your Instagram Account ID:
     ```
     GET /{page-id}?fields=instagram_business_account
     ```
5. **Add to Repository Secrets**: Store the tokens as `MOVIES_IG_TOKEN` / `MOVIES_IG_ACCOUNT_ID` and `TRAVEL_IG_TOKEN` / `TRAVEL_IG_ACCOUNT_ID`.
6. Once configured, GitHub Actions will publish reels automatically twice daily, or whenever manually triggered via workflow dispatch.

---

## 📜 License

Private & Proprietary © 2026 ViceCut Studio.
