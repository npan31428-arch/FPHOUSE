
import os
import time
import ipaddress
import socket
import requests

from flask import Flask, request, jsonify
from urllib.parse import unquote, urlparse


# --------------------------------------------------
# FLASK APPLICATION
# --------------------------------------------------

app = Flask(__name__)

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
        "Mozilla/5.0 (Linux; Android 10; K) "
        "AppleWebKit/537.36 "
        "(KHTML, like Gecko) "
        "Chrome/155.0.0.0 Mobile Safari/537.36"
    ),
}


# --------------------------------------------------
# URL VALIDATION
# --------------------------------------------------

def validate_url(url):

    if not isinstance(url, str):
        raise ValueError("URL must be a string.")

    url = unquote(url).strip()

    if len(url) > 4096:
        raise ValueError("URL is too long.")

    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only HTTP and HTTPS URLs are supported.")

    if not parsed.hostname:
        raise ValueError("Invalid URL.")

    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed.")

    hostname = parsed.hostname.lower()

    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise ValueError("Local URLs are not allowed.")

    try:
        addresses = socket.getaddrinfo(
            hostname, None, type=socket.SOCK_STREAM
        )

        if not addresses:
            raise ValueError("Unable to resolve hostname.")

        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])

            if not ip.is_global:
                raise ValueError("Private or local addresses are not allowed.")

    except socket.gaierror:
        raise ValueError("Unable to resolve hostname.")

    return url


# --------------------------------------------------
# CREATE TASK
# --------------------------------------------------

def create_task(url):

    response = requests.post(
        f"{BASE}/tasks",
        headers=HEADERS,
        json={
            "type": "info",
            "url": url
        },
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    data = response.json()

    task_id = data.get("id")

    if not task_id:
        raise RuntimeError("Upstream API did not return a task ID.")

    return task_id


# --------------------------------------------------
# POLL TASK
# --------------------------------------------------

def poll_task(task_id):

    deadline = time.monotonic() + TASK_TIMEOUT

    last_state = None

    while time.monotonic() < deadline:

        response = requests.get(
            f"{BASE}/tasks/{task_id}",
            headers=HEADERS,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        last_state = data.get("state")

        if last_state == "completed":
            return data

        if last_state in ("error", "failed", "cancelled"):
            raise RuntimeError(
                f"Video extraction failed: {data}"
            )

        time.sleep(POLL_INTERVAL)

    raise TimeoutError(
        f"Task timed out. Last state: {last_state}"
    )


# --------------------------------------------------
# PARSE VIDEO RESULT
# --------------------------------------------------

def parse_result(task):

    videos = []

    for item in task.get("result", []) or []:

        if not isinstance(item, dict):
            continue

        if item.get("_type") == "video" or item.get("url"):

            formats = []

            for fmt in item.get("formats", []) or []:

                if not isinstance(fmt, dict):
                    continue

                formats.append({
                    "url": fmt.get("url"),
                    "ext": fmt.get("ext"),
                    "format": fmt.get("format"),
                    "format_id": fmt.get("format_id"),
                    "protocol": fmt.get("protocol"),
                })

            videos.append({
                "title": item.get("title"),
                "url": item.get("url"),
                "ext": item.get("ext"),
                "format": item.get("format"),
                "format_id": item.get("format_id"),
                "thumbnail": item.get("thumbnail"),
                "description": item.get("description"),
                "webpage_url": item.get("webpage_url"),
                "formats": formats
            })

    return {
        "videos": videos,
        "count": len(videos)
    }


# --------------------------------------------------
# VIDEO EXTRACTION
# --------------------------------------------------

def extract_video(url):

    url = validate_url(url)

    task_id = create_task(url)

    completed = poll_task(task_id)

    parsed = parse_result(completed)

    return {
        "success": parsed["count"] > 0,
        "task_id": task_id,
        "source_url": url,
        "count": parsed["count"],
        "videos": parsed["videos"]
    }


# --------------------------------------------------
# HOME ROUTE
# --------------------------------------------------

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "success": True,
        "name": "SaveTheVideo API",
        "status": "online",
        "version": "1.0.0",
        "endpoints": {
            "GET /": "API information",
            "GET /health": "Health check",
            "GET /api?url=VIDEO_URL": "Extract video information",
            "POST /api": "Extract video using JSON"
        }
    })


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.route("/health", methods=["GET"])
def health():

    return jsonify({
        "success": True,
        "status": "healthy"
    }), 200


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
                "error": "Missing 'url' parameter."
            }), 400

        result = extract_video(target)

        status_code = 200 if result["success"] else 502

        return jsonify(result), status_code

    except ValueError as error:

        return jsonify({
            "success": False,
            "error": str(error)
        }), 400

    except requests.Timeout:

        return jsonify({
            "success": False,
            "error": "Upstream API request timed out."
        }), 504

    except requests.RequestException as error:

        app.logger.exception("Upstream request failed")

        return jsonify({
            "success": False,
            "error": "Unable to communicate with upstream API."
        }), 502

    except TimeoutError as error:

        return jsonify({
            "success": False,
            "error": str(error)
        }), 504

    except RuntimeError as error:

        return jsonify({
            "success": False,
            "error": str(error)
        }), 502

    except Exception:

        app.logger.exception("Unexpected API error")

        return jsonify({
            "success": False,
            "error": "Internal server error."
        }), 500


# --------------------------------------------------
# LOCAL DEVELOPMENT
# --------------------------------------------------

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
