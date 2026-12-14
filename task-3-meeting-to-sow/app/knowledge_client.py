from __future__ import annotations

from typing import Any
import httpx
from app.config import settings


async def check_product_setting(requirement_text: str) -> dict[str, Any]:
    """Query Task 1 Knowledge Brain API to see if a requirement is already a built-in setting."""
    question = (
        f"Does Brilliant Directories have a built-in setting, admin tool, or add-on for: "
        f"{requirement_text}? If yes, name the exact menu path or setting."
    )
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                f"{settings.knowledge_brain_url}/api/ask",
                json={"question": question, "top_k": 3},
            )
            resp.raise_for_status()
            data = resp.json()
            citations = data.get("citations", [])
            top_url = citations[0]["url"] if citations else ""
            grounded = bool(data.get("grounded", False)) and float(data.get("confidence", 0.0)) >= 0.45
            return {
                "is_built_in": grounded,
                "note": data.get("answer", ""),
                "url": top_url,
                "confidence": float(data.get("confidence", 0.0)),
            }
    except Exception:
        return {
            "is_built_in": False,
            "note": "Knowledge Brain API unreachable; flagged for consultant verification.",
            "url": "",
            "confidence": 0.0,
        }
