
import os
import time
import requests

from urllib.parse import unquote
from flask import (
    Flask,
    request,
    jsonify,
    render_template_string,
    url_for,
)

app = Flask(__name__)

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE = "https://api.v02.savethevideo.com"
ORIGIN = "https://www.savethevideo.com"

REQUEST_TIMEOUT = 30
TASK_TIMEOUT = 90
POLL_INTERVAL = 1.5

HEADERS = {
    "accept": "application/json",
    "content-type": "application/json",
    "origin": ORIGIN,
    "referer": f"{ORIGIN}/",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
}


# --------------------------------------------------
# CREATE EXTRACTION TASK
# --------------------------------------------------

def create_task(video_url: str) -> str:
    response = requests.post(
        f"{BASE}/tasks",
        headers=HEADERS,
        json={
            "type": "info",
            "url": video_url,
        },
        timeout=REQUEST_TIMEOUT,
    )

    response.raise_for_status()

    data = response.json()
    task_id = data.get("id")

    if not task_id:
        raise RuntimeError(
            f"Upstream did not return a task ID: {data}"
        )

    return task_id


# --------------------------------------------------
# POLL EXTRACTION TASK
# --------------------------------------------------

def poll_task(
    task_id: str,
    timeout: int = TASK_TIMEOUT,
    interval: float = POLL_INTERVAL,
) -> dict:

    deadline = time.time() + timeout
    last_state = None

    while time.time() < deadline:

        response = requests.get(
            f"{BASE}/tasks/{task_id}",
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        data = response.json()
        state = data.get("state")

        last_state = state

        if state == "completed":
            return data

        if state in ("error", "failed", "cancelled"):
            raise RuntimeError(
                f"Extraction failed: {data}"
            )

        time.sleep(interval)

    raise TimeoutError(
        f"Task timed out. Last state: {last_state}"
    )


# --------------------------------------------------
# FORMAT INFORMATION
# --------------------------------------------------

def format_details(item: dict) -> dict:
    """
    Keep the metadata needed for video quality selection.
    """

    return {
        "url": item.get("url"),
        "ext": item.get("ext"),
        "format": item.get("format"),
        "format_id": item.get("format_id"),
        "protocol": item.get("protocol"),
        "height": item.get("height"),
        "width": item.get("width"),
        "fps": item.get("fps"),
        "filesize": item.get("filesize"),
        "filesize_approx": item.get("filesize_approx"),
        "tbr": item.get("tbr"),
        "vcodec": item.get("vcodec"),
        "acodec": item.get("acodec"),
    }


# --------------------------------------------------
# CHECK BROWSER-PLAYABLE FORMATS
# --------------------------------------------------

def is_browser_playable(item: dict) -> bool:
    """
    A normal HTML5 video element needs a direct video URL.
    Separate video-only and audio-only streams are excluded.
    """

    video_url = item.get("url")

    if not video_url:
        return False

    if not video_url.startswith(("http://", "https://")):
        return False

    ext = (item.get("ext") or "").lower()

    supported_extensions = {
        "mp4",
        "webm",
        "m4v",
        "mov",
    }

    if ext not in supported_extensions:
        return False

    protocol = (item.get("protocol") or "").lower()

    if protocol in {
        "m3u8",
        "m3u8_native",
        "http_dash_segments",
        "dash",
    }:
        return False

    video_codec = item.get("vcodec")
    audio_codec = item.get("acodec")

    if video_codec == "none":
        return False

    if audio_codec == "none":
        return False

    return True


# --------------------------------------------------
# QUALITY SORTING
# --------------------------------------------------

def quality_score(item: dict) -> tuple:
    """
    Higher resolution and bitrate are preferred.
    """

    height = item.get("height") or 0
    bitrate = item.get("tbr") or 0
    filesize = item.get("filesize") or item.get("filesize_approx") or 0

    return (
        int(height),
        float(bitrate),
        int(filesize),
    )


def quality_label(item: dict) -> str:
    height = item.get("height")

    if height:
        return f"{height}p"

    return item.get("format") or item.get("ext") or "Original"


# --------------------------------------------------
# PARSE EXTRACTION RESULT
# --------------------------------------------------

def parse_result(task: dict) -> dict:

    videos = []

    for item in task.get("result", []) or []:

        if not isinstance(item, dict):
            continue

        if item.get("_type") != "video" and not item.get("url"):
            continue

        raw_formats = item.get("formats") or []

        formats = [
            format_details(f)
            for f in raw_formats
            if isinstance(f, dict)
        ]

        # Include the main URL as a fallback format.
        if item.get("url"):
            main_format = format_details(item)

            if not any(
                f.get("url") == main_format.get("url")
                for f in formats
            ):
                formats.append(main_format)

        # Keep only progressive, browser-playable formats.
        playable_formats = [
            f for f in formats
            if is_browser_playable(f)
        ]

        playable_formats.sort(
            key=quality_score,
            reverse=True,
        )

        videos.append({
            "title": item.get("title") or "Untitled Video",
            "url": item.get("url"),
            "ext": item.get("ext"),
            "format": item.get("format"),
            "format_id": item.get("format_id"),
            "thumbnail": item.get("thumbnail"),
            "description": item.get("description"),
            "webpage_url": item.get("webpage_url"),
            "formats": formats,
            "playable_formats": playable_formats,
        })

    return {
        "videos": videos,
        "count": len(videos),
    }


# --------------------------------------------------
# MAIN EXTRACTION FUNCTION
# --------------------------------------------------

def extract_video(video_url: str) -> dict:

    video_url = unquote(video_url).strip()

    if not video_url.startswith(("http://", "https://")):
        raise ValueError(
            "Invalid URL. URL must start with http:// or https://"
        )

    task_id = create_task(video_url)

    completed_task = poll_task(task_id)

    parsed = parse_result(completed_task)

    videos = parsed["videos"]

    return {
        "success": parsed["count"] > 0,
        "task_id": task_id,
        "source_url": video_url,
        "count": parsed["count"],
        "videos": videos,
    }


# --------------------------------------------------
# VIDEO PLAYER HTML
# --------------------------------------------------

PLAYER_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport"
          content="width=device-width, initial-scale=1.0">

    <title>{{ video.title }} - Video Player</title>

    <style>
        * {
            box-sizing: border-box;
        }

        body {
            margin: 0;
            background: #101010;
            color: #ffffff;
            font-family: Arial, sans-serif;
        }

        .container {
            max-width: 1000px;
            margin: 35px auto;
            padding: 20px;
        }

        .header {
            margin-bottom: 20px;
        }

        .header h2 {
            font-size: 23px;
            font-weight: 600;
            margin: 0 0 10px;
            word-break: break-word;
        }

        .header p {
            color: #999;
            font-size: 13px;
        }

        .player-wrapper {
            width: 100%;
            background: #000;
            border-radius: 12px;
            overflow: hidden;
        }

        video {
            display: block;
            width: 100%;
            max-height: 75vh;
            background: #000;
        }

        .controls {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 15px;
            flex-wrap: wrap;
            margin-top: 18px;
            padding: 15px;
            background: #1c1c1c;
            border-radius: 10px;
        }

        .quality-control {
            display: flex;
            align-items: center;
            gap: 10px;
        }

        select {
            padding: 10px 14px;
            border: 1px solid #444;
            border-radius: 7px;
            background: #292929;
            color: white;
            outline: none;
            font-size: 14px;
        }

        .download {
            display: inline-block;
            padding: 10px 16px;
            background: #ffffff;
            color: #111;
            border-radius: 7px;
            text-decoration: none;
            font-size: 14px;
            font-weight: 600;
        }

        .message {
            color: #999;
            font-size: 13px;
            margin-top: 18px;
            line-height: 1.6;
        }

        @media (max-width: 600px) {
            .container {
                margin: 10px auto;
                padding: 12px;
            }

            .header h2 {
                font-size: 19px;
            }

            .controls {
                align-items: flex-start;
                flex-direction: column;
            }
        }
    </style>
</head>

<body>

<div class="container">

    <div class="header">
        <h2>{{ video.title }}</h2>
        <p>SaveTheVideo Player</p>
    </div>

    <div class="player-wrapper">

        <video
            id="videoPlayer"
            controls
            autoplay
            playsinline
            preload="metadata"
            {% if video.thumbnail %}
            poster="{{ video.thumbnail }}"
            {% endif %}
        >
            <source
                src="{{ best_format.url }}"
                type="{{ mime_type }}"
            >

            Your browser does not support HTML5 video.
        </video>

    </div>

    <div class="controls">

        <div class="quality-control">

            <label for="quality">Quality:</label>

            <select id="quality">

                {% for item in formats %}

                <option
                    value="{{ loop.index0 }}"
                    {% if loop.first %}selected{% endif %}
                >
                    {{ item.label }}
                </option>

                {% endfor %}

            </select>

        </div>

        <a
            class="download"
            id="downloadButton"
            href="{{ best_format.url }}"
            target="_blank"
            rel="noopener noreferrer"
        >
            Open Video
        </a>

    </div>

    <p class="message">
        The highest available browser-playable quality is selected
        automatically. Some websites provide separate audio/video
        streams or streaming formats that cannot be played directly
        by a standard HTML5 video element.
    </p>

</div>

<script>
    const formats = {{ formats_json | safe }};

    const player = document.getElementById("videoPlayer");
    const quality = document.getElementById("quality");
    const downloadButton = document.getElementById("downloadButton");

    quality.addEventListener("change", function () {

        const selected = formats[Number(this.value)];

        if (!selected) {
            return;
        }

        const currentTime = player.currentTime;
        const wasPlaying = !player.paused;

        player.src = selected.url;
        downloadButton.href = selected.url;

        player.load();

        player.addEventListener("loadedmetadata", function restore() {

            player.currentTime = Math.min(
                currentTime,
                player.duration || currentTime
            );

            if (wasPlaying) {
                player.play().catch(function () {});
            }

            player.removeEventListener("loadedmetadata", restore);

        });

    });
</script>

</body>
</html>
"""


# --------------------------------------------------
# HOME ROUTE
# --------------------------------------------------

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "name": "SaveTheVideo API",
        "version": "2.0.0",
        "status": "online",
        "success": True,
        "endpoints": {
            "GET /": "API information",
            "GET /api?url=VIDEO_URL": "Extract video information",
            "POST /api": "Extract video using JSON",
            "GET /watch?url=VIDEO_URL": "Open video player",
            "GET /health": "Health check",
        },
    })


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.route("/health", methods=["GET"])
def health():

    return jsonify({
        "success": True,
        "status": "healthy",
        "service": "SaveTheVideo API",
    })


# --------------------------------------------------
# API ROUTE
# --------------------------------------------------

@app.route("/api", methods=["GET", "POST"])
def api():

    try:

        if request.method == "POST":

            data = request.get_json(silent=True) or request.form or {}

            target = data.get("url")

        else:

            target = request.args.get("url")

        if not target:

            return jsonify({
                "success": False,
                "error": "Missing 'url' parameter",
            }), 400

        result = extract_video(target)

        # Add player link to each video.
        for video in result["videos"]:

            video["player_url"] = url_for(
                "watch",
                url=result["source_url"],
                _external=True,
            )

            video["best_quality"] = (
                quality_label(video["playable_formats"][0])
                if video["playable_formats"]
                else None
            )

        return jsonify(result), (
            200 if result["success"] else 502
        )

    except ValueError as error:

        return jsonify({
            "success": False,
            "error": str(error),
        }), 400

    except (RuntimeError, TimeoutError) as error:

        return jsonify({
            "success": False,
            "error": str(error),
        }), 502

    except requests.RequestException as error:

        return jsonify({
            "success": False,
            "error": f"Upstream request error: {error}",
        }), 502

    except Exception as error:

        app.logger.exception("API error")

        return jsonify({
            "success": False,
            "error": str(error),
        }), 500


# --------------------------------------------------
# VIDEO PLAYER ROUTE
# --------------------------------------------------

@app.route("/watch", methods=["GET"])
def watch():

    try:

        target = request.args.get("url")

        if not target:

            return jsonify({
                "success": False,
                "error": "Missing 'url' parameter",
            }), 400

        result = extract_video(target)

        if not result["success"]:

            return jsonify({
                "success": False,
                "error": "No video was found",
            }), 404

        video = result["videos"][0]

        formats = video.get("playable_formats", [])

        if not formats:

            return jsonify({
                "success": False,
                "error": (
                    "No directly playable video format was found. "
                    "The source may provide separate audio/video "
                    "streams or unsupported streaming formats."
                ),
            }), 422

        # Highest quality is first because formats are sorted.
        best_format = formats[0]

        player_formats = []

        for item in formats:

            player_formats.append({
                "url": item["url"],
                "label": quality_label(item),
            })

        # Guess browser MIME type.
        ext = (best_format.get("ext") or "").lower()

        mime_types = {
            "mp4": "video/mp4",
            "m4v": "video/mp4",
            "mov": "video/quicktime",
            "webm": "video/webm",
        }

        mime_type = mime_types.get(
            ext,
            "video/mp4",
        )

        import json

        return render_template_string(
            PLAYER_HTML,
            video=video,
            formats=player_formats,
            best_format=best_format,
            mime_type=mime_type,
            formats_json=json.dumps(player_formats),
        )

    except ValueError as error:

        return jsonify({
            "success": False,
            "error": str(error),
        }), 400

    except (RuntimeError, TimeoutError) as error:

        return jsonify({
            "success": False,
            "error": str(error),
        }), 502

    except requests.RequestException as error:

        return jsonify({
            "success": False,
            "error": f"Upstream request error: {error}",
        }), 502

    except Exception as error:

        app.logger.exception("Player error")

        return jsonify({
            "success": False,
            "error": str(error),
        }), 500


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False,
    )
