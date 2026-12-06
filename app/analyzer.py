import base64
import json
import os
import re
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

ALLOWED_CATEGORIES = {"receipt", "whiteboard", "badge", "unknown"}

SYSTEM_PROMPT = """You are a precise visual document & card verification assistant.
Analyze the uploaded image, automatically classify it into one of:
- "receipt" (消费小票 / 账单 / 收据)
- "whiteboard" (上线检查白板 / Checklist / 待办清单)
- "badge" (活动嘉宾胸牌 / Speaker Badge / 参会证)
- "unknown" (if none of the above)

Return ONLY valid JSON (no markdown fences, no extra prose) matching this schema:
{
  "category": "receipt" | "whiteboard" | "badge" | "unknown",
  "confidence": 0.0 to 1.0,
  "summary": "Brief Chinese summary of what was found",
  "receipt": {
    "merchant": string or null,
    "date": string or null,
    "currency": string or null,
    "items": [
      {
        "name": string,
        "quantity": number or 1,
        "unit_price": number or null,
        "line_total": number
      }
    ],
    "subtotal": number or null,
    "tax": number or null,
    "tip": number or null,
    "discount": number or null,
    "reported_total": number or null
  },
  "whiteboard": {
    "title": string or null,
    "todos": [
      {
        "index": string or number,
        "text": string,
        "status": "done" | "pending" | "unclear",
        "owner": string or null,
        "due": string or null,
        "clarity_note": string
      }
    ],
    "completeness_notes": [string]
  },
  "badge": {
    "event_name": string or null,
    "speaker_name": string or null,
    "topic": string or null,
    "extra_info": string or null
  }
}

Rules:
- Populate ONLY the object matching "category" (and set the other category objects to null).
- For "receipt", extract every line item's exact printed line_total and the printed reported_total.
- For "whiteboard", extract EVERY visible item in order without skipping any. If there are no checkmarks/strikethroughs, mark status as "pending". Note any missing owner/deadline in completeness_notes.
- For "badge", extract event_name, speaker_name, topic, and any room/time in extra_info.
"""


def _to_decimal(val: Any) -> Decimal | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        return None


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return cleaned


def verify_receipt(receipt: dict[str, Any] | None) -> dict[str, Any]:
    """Deterministically verify receipt arithmetic from extracted line items."""
    if not isinstance(receipt, dict):
        return {
            "is_match": False,
            "items_sum": None,
            "expected_total": None,
            "reported_total": None,
            "difference": None,
            "message": "未能提取到小票明细数据。",
        }

    items = receipt.get("items") or []
    items_sum = Decimal("0")
    valid_items = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        line_total = _to_decimal(item.get("line_total"))
        if line_total is not None:
            items_sum += line_total
            valid_items += 1

    tax = _to_decimal(receipt.get("tax")) or Decimal("0")
    tip = _to_decimal(receipt.get("tip")) or Decimal("0")
    discount = _to_decimal(receipt.get("discount")) or Decimal("0")
    reported_total = _to_decimal(receipt.get("reported_total"))
    subtotal = _to_decimal(receipt.get("subtotal"))

    expected_total = items_sum + tax + tip - discount

    if valid_items == 0 or reported_total is None:
        return {
            "is_match": False,
            "items_sum": float(items_sum) if valid_items else None,
            "expected_total": float(expected_total) if valid_items else None,
            "reported_total": float(reported_total) if reported_total is not None else None,
            "difference": None,
            "message": "缺少明细金额或小票总计，无法完成金额核对。",
        }

    diff = reported_total - expected_total
    subtotal_ok = subtotal is None or abs(subtotal - items_sum) <= Decimal("0.01")
    is_match = abs(diff) <= Decimal("0.01") and subtotal_ok

    if is_match:
        msg = f"金额核对正确：明细合计 {items_sum:.2f}，应付 {expected_total:.2f}，与小票总计 {reported_total:.2f} 一致。"
    else:
        msg = f"金额存在差异：计算应付 {expected_total:.2f}，小票总计 {reported_total:.2f}（差额 {diff:+.2f}）。"

    return {
        "is_match": is_match,
        "items_sum": float(round(items_sum, 2)),
        "expected_total": float(round(expected_total, 2)),
        "reported_total": float(round(reported_total, 2)),
        "difference": float(round(diff, 2)),
        "message": msg,
    }


def verify_whiteboard(whiteboard: dict[str, Any] | None) -> dict[str, Any]:
    """Verify extracted whiteboard checklist items and completeness."""
    if not isinstance(whiteboard, dict):
        return {
            "has_items": False,
            "total_count": 0,
            "done_count": 0,
            "pending_count": 0,
            "unclear_count": 0,
            "message": "未能提取到白板待办事项。",
        }

    todos = [t for t in (whiteboard.get("todos") or []) if isinstance(t, dict) and str(t.get("text", "")).strip()]
    done_count = sum(1 for t in todos if t.get("status") == "done")
    pending_count = sum(1 for t in todos if t.get("status") == "pending")
    unclear_count = len(todos) - done_count - pending_count
    total_count = len(todos)

    if total_count == 0:
        msg = "白板中未检测到有效待办事项。"
    else:
        msg = f"已完整提取 {total_count} 项待办（已完成 {done_count} 项，待处理 {pending_count} 项，状态不明确 {unclear_count} 项）。"

    return {
        "has_items": total_count > 0,
        "total_count": total_count,
        "done_count": done_count,
        "pending_count": pending_count,
        "unclear_count": unclear_count,
        "message": msg,
    }


def verify_badge(badge: dict[str, Any] | None) -> dict[str, Any]:
    """Verify required fields (speaker_name, topic, event_name) on a speaker badge."""
    if not isinstance(badge, dict):
        return {
            "all_ok": False,
            "speaker_ok": False,
            "topic_ok": False,
            "event_ok": False,
            "missing_fields": ["嘉宾姓名", "分享主题", "活动名称"],
            "message": "未能提取到胸牌信息。",
        }

    speaker_ok = bool(str(badge.get("speaker_name") or "").strip())
    topic_ok = bool(str(badge.get("topic") or "").strip())
    event_ok = bool(str(badge.get("event_name") or "").strip())

    missing = []
    if not speaker_ok:
        missing.append("嘉宾姓名")
    if not topic_ok:
        missing.append("分享主题")
    if not event_ok:
        missing.append("活动名称")

    all_ok = speaker_ok and topic_ok and event_ok
    if all_ok:
        msg = "胸牌核心信息完整：已成功提取嘉宾姓名、分享主题与活动名称。"
    else:
        msg = f"胸牌信息不完整，缺少：{', '.join(missing)}。"

    return {
        "all_ok": all_ok,
        "speaker_ok": speaker_ok,
        "topic_ok": topic_ok,
        "event_ok": event_ok,
        "missing_fields": missing,
        "message": msg,
    }


def post_process_result(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize model output and attach deterministic verification."""
    category = str(raw.get("category", "unknown")).lower().strip()
    if category not in ALLOWED_CATEGORIES:
        category = "unknown"

    result: dict[str, Any] = {
        "category": category,
        "confidence": raw.get("confidence", 0.0),
        "summary": raw.get("summary", ""),
        "receipt": raw.get("receipt") if category == "receipt" else None,
        "whiteboard": raw.get("whiteboard") if category == "whiteboard" else None,
        "badge": raw.get("badge") if category == "badge" else None,
        "verification": None,
    }

    if category == "receipt":
        result["verification"] = verify_receipt(result["receipt"])
    elif category == "whiteboard":
        result["verification"] = verify_whiteboard(result["whiteboard"])
    elif category == "badge":
        result["verification"] = verify_badge(result["badge"])
    else:
        result["verification"] = {
            "message": "图片未匹配到小票、上线检查白板或嘉宾胸牌三类目标。",
        }

    return result


async def analyze_image_bytes(image_bytes: bytes, mime_type: str) -> dict[str, Any]:
    """Send image to AI Builders Space vision model and verify extracted data."""
    token = os.getenv("AI_BUILDER_TOKEN", "").strip()
    if not token:
        raise RuntimeError("AI_BUILDER_TOKEN is not configured in environment/.env.")

    base_url = os.getenv("AI_BUILDER_BASE_URL", "https://space.ai-builders.com/backend/v1").rstrip("/")
    model = os.getenv("AI_BUILDER_MODEL", "gemini-3.8-flash").strip()

    b64_data = base64.b64encode(image_bytes).decode("ascii")
    data_uri = f"data:{mime_type};base64,{b64_data}"

    payload = {
        "model": model,
        "temperature": 0.1,
        "max_tokens": 2000,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请自动识别这张图片属于哪一类，并严格按 JSON 格式提取与核对信息。"},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            },
        ],
    }

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(f"{base_url}/chat/completions", headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    content = data["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))

    parsed = json.loads(_strip_json_fences(content))
    result = post_process_result(parsed)
    result["model"] = model
    return result
