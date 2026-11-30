
def create_task(url: str) -> str:
    """POST /tasks -> returns task id."""
    r = requests.post(
        f"{BASE}/tasks",
        headers=HEADERS,
        json={"type": "info", "url": url},
        timeout=30,
    )
    r.raise_for_status()
    data = r.json()
    task_id = data.get("id")
    if not task_id:
        raise RuntimeError(f"No task id in response: {data}")
    return task_id


def poll_task(task_id: str, timeout: int = 90, interval: float = 1.5) -> dict:
    """Poll /tasks/{id} until state=completed or error/timeout."""
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        r = requests.get(f"{BASE}/tasks/{task_id}", headers=HEADERS, timeout=30)
        r.raise_for_status()
        data = r.json()
        last = data
        state = data.get("state")
        if state == "completed":
            return data
        if state in ("error", "failed", "cancelled"):
            raise RuntimeError(f"Task {state}: {data}")
        time.sleep(interval)
    raise TimeoutError(f"Task {task_id} timed out. Last state: {last}")


def parse_result(task: dict) -> dict:
    """Extract clean download info from completed task."""
    videos = []
    for item in task.get("result", []) or []:
        if item.get("_type") == "video" or item.get("url"):
            videos.append({
                "title": item.get("title"),
                "url": item.get("url"),
                "ext": item.get("ext"),
                "format": item.get("format"),
                "format_id": item.get("format_id"),
                "thumbnail": item.get("thumbnail"),
                "description": item.get("description"),
                "webpage_url": item.get("webpage_url"),
                "formats": [
                    {
                        "url": f.get("url"),
                        "ext": f.get("ext"),
                        "format": f.get("format"),
                        "format_id": f.get("format_id"),
                        "protocol": f.get("protocol"),
                    }
                    for f in item.get("formats", [])
                ],
            })
    return {"videos": videos, "count": len(videos)}


def extract_video(url: str) -> dict:
    url = unquote(url).strip()
    if not url.startswith(("http://", "https://")):
        raise ValueError("Invalid URL — must start with http:// or https://")

    task_id = create_task(url)
    completed = poll_task(task_id)
    parsed = parse_result(completed)
    return {
        "success": parsed["count"] > 0,
        "task_id": task_id,
        "source_url": url,
        "count": parsed["count"],
        "videos": parsed["videos"],
    }


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "name": "SaveTheVideo API",
        "usage": {
            "GET /api?url=<video_url>": "extract download links",
            "POST /api  JSON {url: ...}": "same",
        },
        "example": "/api?url=https://faphouse2.com/videos/stripping-cheerleader-zK6R81",
    })


@app.route("/api", methods=["GET", "POST"])
def api():
    try:
        if request.method == "POST":
            data = request.get_json(silent=True) or request.form or {}
            target = data.get("url")
        else:
            target = request.args.get("url")

        if not target:
            return jsonify({"success": False, "error": "Missing 'url' parameter"}), 400

        result = extract_video(target)
        return jsonify(result), (200 if result["success"] else 502)

    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except (RuntimeError, TimeoutError) as e:
        return jsonify({"success": False, "error": str(e)}), 502
    except requests.HTTPError as e:
        return jsonify({"success": False, "error": f"Upstream HTTP error: {e}"}), 502
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
