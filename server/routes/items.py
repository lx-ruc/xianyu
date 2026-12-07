"""Item management routes."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from time import time

from fastapi import APIRouter, Query
from openai import OpenAI

from server.deps import BridgeDep, UserDep

router = APIRouter()


@router.get("/items")
async def list_items(
    bridge: BridgeDep,
    user: UserDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """List seller's items with pagination."""
    bot = bridge.bot
    if bot is None:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}

    result = bot.xianyu.list_my_items(page_number=page, page_size=page_size)
    if "error" in result:
        return {"items": [], "total": 0, "page": page, "page_size": page_size, "error": result["error"]}

    data = result.get("data", {})
    card_list = data.get("cardList", [])

    items = []
    for card in card_list:
        cd = card.get("cardData", {})
        dp = cd.get("detailParams", {})
        items.append({
            "item_id": cd.get("id", ""),
            "title": dp.get("title", ""),
            "price": dp.get("soldPrice", ""),
            "pic": dp.get("pic", ""),
        })

    return {
        "items": items,
        "total": data.get("totalCount", len(items)),
        "page": page,
        "page_size": page_size,
    }


@router.get("/items/{item_id}")
async def get_item(item_id: str, bridge: BridgeDep, user: UserDep):
    """Get item detail by ID."""
    bot = bridge.bot
    if bot is None:
        return {"error": "Bot not initialized"}

    # Try cache first
    item_info = bot.context_manager.get_item_info(item_id)
    if not item_info:
        result = bot.xianyu.get_item_info(item_id)
        if "data" in result and "itemDO" in result["data"]:
            item_info = result["data"]["itemDO"]
            bot.context_manager.save_item_info(item_id, item_info)
        else:
            return {"error": "商品不存在"}

    return {"item_id": item_id, "data": item_info}


@router.post("/items/{item_id}/bump")
async def bump_item(item_id: str, bridge: BridgeDep, user: UserDep):
    """Bump (擦亮) a single item."""
    bot = bridge.bot
    if bot is None:
        return {"error": "Bot not initialized"}

    result = bot.xianyu.republish_item(item_id)
    ret = str(result.get("ret", []))
    if "SUCCESS" in ret:
        return {"success": True, "message": f"擦亮成功: {item_id}"}
    elif "POLISH_AGAIN" in ret:
        return {"success": False, "message": "该商品刚刚已擦亮，请稍后再试"}
    return {"success": False, "message": f"擦亮失败: {ret}"}


@router.post("/items/bump-all")
async def bump_all_items(bridge: BridgeDep, user: UserDep):
    """Bump all listed items."""
    bot = bridge.bot
    if bot is None:
        return {"error": "Bot not initialized"}

    import asyncio
    import random

    # Paginate to get all items (API limits page_size)
    all_cards: list[dict] = []
    page = 1
    while True:
        result = bot.xianyu.list_my_items(page_number=page, page_size=20)
        if "error" in result:
            if page == 1:
                return {"error": result["error"]}
            break
        card_list = result.get("data", {}).get("cardList", [])
        if not card_list:
            break
        all_cards.extend(card_list)
        if len(card_list) < 20:
            break
        page += 1

    if not all_cards:
        return {"success": 0, "already": 0, "fail": 0}

    success, already, fail = 0, 0, 0
    for card in all_cards:
        item_id = card.get("cardData", {}).get("id", "")
        if not item_id:
            continue
        bump_result = bot.xianyu.republish_item(item_id)
        ret = str(bump_result.get("ret", []))
        if "SUCCESS" in ret:
            success += 1
        elif "POLISH_AGAIN" in ret:
            already += 1
        else:
            fail += 1
        await asyncio.sleep(random.uniform(1.5, 3.0))

    return {"success": success, "already": already, "fail": fail}


@router.get("/items/{item_id}/suggestions")
async def get_item_suggestions(
    item_id: str,
    bridge: BridgeDep,
    user: UserDep,
    force: bool = Query(False),
):
    """Generate AI-powered optimization suggestions for an item."""
    bot = bridge.bot
    if bot is None:
        return {"error": "Bot not initialized"}

    # --- cache check ---
    cache_path = Path("data/item_suggestions.json")
    ttl = 12 * 3600  # 12 hours
    if cache_path.exists() and not force:
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                cache = json.load(f)
            entry = cache.get(item_id, {})
            if entry.get("ts", 0) + ttl > time():
                return {**entry["data"], "cached": True}
        except (json.JSONDecodeError, KeyError):
            pass

    # --- gather data ---
    # 1) health metrics
    health_data = {}
    health_path = Path("data/my_items_current.json")
    if health_path.exists():
        with open(health_path, "r", encoding="utf-8") as f:
            for h in json.load(f):
                if h.get("item_id") == item_id:
                    health_data = h
                    break

    # 2) item detail
    item_info = bot.context_manager.get_item_info(item_id)
    if not item_info:
        result = bot.xianyu.get_item_info(item_id)
        if "data" in result and "itemDO" in result["data"]:
            item_info = result["data"]["itemDO"]
            bot.context_manager.save_item_info(item_id, item_info)
        else:
            return {"error": "商品不存在"}

    # 3) competitor data
    competitors: list[dict] = []
    data_dir = Path("data")
    for cp in sorted(data_dir.glob("competitor_*.json")):
        try:
            with open(cp, "r", encoding="utf-8") as f:
                competitors.extend(json.load(f)[:10])
        except (json.JSONDecodeError, TypeError):
            pass

    # --- build prompt ---
    title = item_info.get("title", "")
    price = item_info.get("soldPrice", item_info.get("price", ""))
    desc = item_info.get("desc", "")
    images = item_info.get("images", [])
    browse_cnt = health_data.get("browseCnt", item_info.get("browseCnt", 0))
    want_cnt = health_data.get("wantCnt", item_info.get("wantCnt", 0))
    daily_browse = health_data.get("daily_browse", 0)
    days = health_data.get("days", 0)

    comp_text = ""
    if competitors:
        lines = []
        for c in competitors[:15]:
            lines.append(f"- 「{c.get('title', '')}」价格:{c.get('price', '?')} 浏览:{c.get('browseCnt', '?')} 想要:{c.get('wantCnt', '?')}")
        comp_text = "\n".join(lines)

    prompt = f"""你是闲鱼商品运营专家。请根据以下商品数据和竞品信息，给出优化建议。

## 我的商品
- 标题: {title}
- 价格: {price}
- 描述: {desc[:500] if desc else '无'}
- 图片数: {len(images) if isinstance(images, list) else images}
- 浏览量: {browse_cnt}, 想要数: {want_cnt}, 上架天数: {days}, 日均浏览: {daily_browse}

## 竞品数据（共{len(competitors)}条，展示前15条）
{comp_text if comp_text else '暂无竞品数据'}

请严格按以下JSON格式返回，不要输出其他内容：
{{"title":"标题优化建议","price":"定价优化建议","description":"描述优化建议","images":"图片优化建议","exposure":"曝光优化建议","summary":"一句话总结最需要优化的方向"}}"""

    # --- call LLM ---
    try:
        client = OpenAI(
            api_key=os.getenv("API_KEY"),
            base_url=os.getenv("MODEL_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        )
        resp = client.chat.completions.create(
            model=os.getenv("MODEL_NAME", "qwen-max"),
            messages=[{"role": "user", "content": prompt}],
            temperature=0.6,
            max_tokens=800,
        )
        raw = resp.choices[0].message.content.strip()
        # strip possible markdown fences
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            raw = raw.strip()
        suggestions = json.loads(raw)
    except Exception as e:
        return {"error": f"生成建议失败: {e}"}

    result = {
        "suggestions": suggestions,
        "metrics": {
            "browse_cnt": browse_cnt,
            "want_cnt": want_cnt,
            "daily_browse": daily_browse,
            "days": days,
        },
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "cached": False,
    }

    # --- save cache ---
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if cache_path.exists():
            with open(cache_path, "r", encoding="utf-8") as f:
                cache = json.load(f)
        else:
            cache = {}
        cache[item_id] = {"ts": time(), "data": result}
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    return result


@router.post("/items/sync")
async def sync_items(bridge: BridgeDep, user: UserDep):
    """Sync items from Xianyu API to local database."""
    bot = bridge.bot
    if bot is None:
        return {"error": "Bot not initialized"}

    import json
    from pathlib import Path
    from datetime import datetime, timezone

    all_items = []
    health_items = []
    page = 1
    while True:
        result = bot.xianyu.list_my_items(page_number=page, page_size=20)
        card_list = result.get("data", {}).get("cardList", [])
        if not card_list:
            break
        for card in card_list:
            cd = card.get("cardData", {})
            dp = cd.get("detailParams", {})
            item_id = cd.get("id", "")
            if item_id:
                item_result = bot.xianyu.get_item_info(item_id)
                if "data" in item_result and "itemDO" in item_result["data"]:
                    bot.context_manager.save_item_info(item_id, item_result["data"]["itemDO"])
                    all_items.append(item_id)
                    item_do = item_result["data"]["itemDO"]
                    browse_cnt = item_do.get("browseCnt", 0)
                    want_cnt = item_do.get("wantCnt", 0)
                    # Calculate days from GMT_CREATE_DATE_KEY
                    days = 1
                    gmt_create = item_do.get("GMT_CREATE_DATE_KEY", "")
                    if gmt_create:
                        try:
                            created = datetime.strptime(gmt_create, "%Y-%m-%d %H:%M:%S")
                            days = max(1, (datetime.now() - created).days)
                        except ValueError:
                            pass
                    health_items.append({
                        "item_id": item_id,
                        "title": item_do.get("title", dp.get("title", "")),
                        "browseCnt": browse_cnt,
                        "wantCnt": want_cnt,
                        "days": days,
                        "daily_browse": round(browse_cnt / days, 2) if days else 0,
                    })
        if len(card_list) < 20:
            break
        page += 1

    # Save to my_items_current.json for analytics/item-health
    data_path = Path("data/my_items_current.json")
    data_path.parent.mkdir(parents=True, exist_ok=True)
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(health_items, f, ensure_ascii=False, indent=2)

    # Clear suggestions cache after sync
    suggestions_cache = Path("data/item_suggestions.json")
    if suggestions_cache.exists():
        suggestions_cache.unlink()

    return {"synced": len(all_items), "items": all_items}
