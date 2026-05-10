import httpx

from config import FALLBACK_AUDIO_ID

keyword_map = {
    "dark ambient": "ambient dark",
    "hopeful":      "adventure peaceful",
    "intense":      "action epic",
    "mysterious":   "mystery suspense",
}


async def get_audio_id(client: httpx.AsyncClient, mood: str) -> str:
    keyword = next(
        (v for k, v in keyword_map.items() if k in (mood or "").lower()),
        mood or "",
    )
    try:
        res = await client.get(
            "https://catalog.roblox.com/v1/search/items",
            params={"category": "Audio", "keyword": keyword, "limit": 10, "isFreeToUse": True},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10.0,
        )
        items = res.json().get("data", []) if res.status_code == 200 else []
        return str(items[0]["id"]) if items else FALLBACK_AUDIO_ID
    except Exception:
        return FALLBACK_AUDIO_ID
