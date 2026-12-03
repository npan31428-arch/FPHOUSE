from app.integrations.video_library.service import normalize_listing, normalize_video

def test_normalize_list_response():
    result = normalize_listing([{"id": 7, "title": "Sample", "thumbnail_url": "https://example.test/a.jpg"}])
    assert result["count"] == 1 and result["items"][0]["id"] == "7"

def test_normalize_wrapped_response():
    result = normalize_listing({"data": {"videos": [{"video_id": "abc", "name": "Clip"}], "total": 12}})
    assert result["items"][0]["id"] == "abc" and result["total"] == 12

def test_normalize_video_fallback():
    result = normalize_video({"ID": 3, "post_title": "Example"})
    assert result["id"] == "3" and result["title"] == "Example"
