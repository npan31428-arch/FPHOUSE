import os
import time
import requests

from flask import Flask, request, jsonify, render_template_string, url_for
from urllib.parse import unquote, urlparse

app = Flask(__name__)

BASE = "https://api.v02.savethevideo.com"
ORIGIN = "https://www.savethevideo.com"

REQUEST_TIMEOUT = 30
TASK_TIMEOUT = 90
POLL_INTERVAL = 1.5

# HTML5 browsers commonly support MP4 and WebM. Separate DASH audio/video
# streams are deliberately excluded because a plain <video> element cannot
# combine them without an additional adaptive-streaming player.
BROWSER_VIDEO_EXTENSIONS = {"mp4", "webm", "m4v", "mov"}

HEADERS = {
    "accept": "application/json",
    "content-type": "application/json",
    "origin": ORIGIN,
    "referer": f"{ORIGIN}/",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    ),
}


def validate_url(url: str) -> str:
    """Accept only normal HTTP(S) source URLs."""
    url = unquote(str(url or "")).strip()
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Invalid URL — enter a complete http:// or https:// URL.")

    if parsed.username or parsed.password:
        raise ValueError("URLs containing embedded credentials are not supported.")

    return url


def create_task(url: str) -> str:
    response = requests.post(
        f"{BASE}/tasks",
        headers=HEADERS,
        json={"type": "info", "url": url},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    data = response.json()
    task_id = data.get("id")
    if not task_id:
        raise RuntimeError(f"No task id in upstream response: {data}")

    return task_id


def poll_task(task_id: str, timeout: int = TASK_TIMEOUT,
              interval: float = POLL_INTERVAL) -> dict:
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
        last_state = data
        state = data.get("state")

        if state == "completed":
            return data

        if state in ("error", "failed", "cancelled"):
            raise RuntimeError(f"Upstream task {state}: {data}")

        time.sleep(interval)

    raise TimeoutError(
        f"Task {task_id} timed out. Last upstream state: {last_state}"
    )


def _format_details(item: dict) -> dict:
