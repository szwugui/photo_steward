from fastapi.testclient import TestClient

from app.analyzer import post_process_result, verify_badge, verify_receipt, verify_whiteboard
from app.main import app


def test_verify_receipt_match():
    receipt = {
        "items": [
            {"name": "Latte", "quantity": 2, "line_total": 76.00},
            {"name": "Croissant", "quantity": 1, "line_total": 28.00},
        ],
        "reported_total": 104.00,
    }
    res = verify_receipt(receipt)
    assert res["is_match"] is True
    assert res["expected_total"] == 104.0
    assert res["difference"] == 0.0


def test_verify_receipt_mismatch():
    receipt = {
        "items": [
            {"name": "Latte", "quantity": 2, "line_total": 76.00},
            {"name": "Croissant", "quantity": 1, "line_total": 28.00},
        ],
        "reported_total": 110.00,
    }
    res = verify_receipt(receipt)
    assert res["is_match"] is False
    assert res["expected_total"] == 104.0
    assert res["difference"] == 6.0


def test_verify_whiteboard():
    wb = {
        "title": "PRODUCT LAUNCH CHECKLIST",
        "todos": [
            {"index": 1, "text": "Freeze landing page copy", "status": "pending"},
            {"index": 2, "text": "Test mobile upload", "status": "done"},
        ],
    }
    res = verify_whiteboard(wb)
    assert res["has_items"] is True
    assert res["total_count"] == 2
    assert res["done_count"] == 1
    assert res["pending_count"] == 1


def test_verify_badge_complete_and_incomplete():
    ok = verify_badge({"event_name": "AI Meetup", "speaker_name": "Lin", "topic": "Demo"})
    assert ok["all_ok"] is True
    assert ok["missing_fields"] == []

    missing = verify_badge({"event_name": "AI Meetup", "speaker_name": "", "topic": None})
    assert missing["all_ok"] is False
    assert missing["missing_fields"] == ["嘉宾姓名", "分享主题"]


def test_post_process_unknown():
    res = post_process_result({"category": "other", "confidence": 0.2})
    assert res["category"] == "unknown"


def test_health_and_bad_mime():
    client = TestClient(app)
    assert client.get("/api/health").json() == {"status": "ok"}
    resp = client.post("/api/analyze", files={"file": ("note.txt", b"hello", "text/plain")})
    assert resp.status_code == 400
