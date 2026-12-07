"""Status and stats routes."""
from __future__ import annotations

import asyncio
import os

from dotenv import load_dotenv, set_key
from fastapi import APIRouter
from loguru import logger
from pydantic import BaseModel

from server.deps import BridgeDep, UserDep

router = APIRouter()


class CookieUpdate(BaseModel):
    cookies_str: str


@router.get("/status")
async def get_status(bridge: BridgeDep, user: UserDep):
    """System status: bot online/offline, connection state."""
    bot = bridge.bot
    if bot is None:
        return {"bot_online": False, "ws_connected": False}

    return {
        "bot_online": bot.ws is not None,
        "ws_connected": bot.ws is not None and not bot.ws.closed,
        "last_heartbeat": bot.last_heartbeat_time,
        "last_token_refresh": bot.last_token_refresh_time,
        "manual_mode_count": len(bot.manual_mode_conversations),
    }


@router.post("/bot/start")
async def start_bot(bridge: BridgeDep, user: UserDep):
    """Start the bot background task."""
    bot = bridge.bot
    if bot is None:
        return {"error": "Bot 实例未初始化，请通过 main.py 启动"}

    if bot.ws is not None:
        return {"error": "Bot 已在线，无需重复启动"}

    # Reset stop flag and start
    bot._stop_requested = False
    task = asyncio.create_task(bot.main())
    bridge.bot_task = task
    return {"message": "Bot 启动中..."}


@router.post("/bot/stop")
async def stop_bot(bridge: BridgeDep, user: UserDep):
    """Stop the bot."""
    bot = bridge.bot
    if bot is None:
        return {"error": "Bot 实例未初始化"}

    if bot.ws is None:
        return {"error": "Bot 已离线"}

    bot.request_stop()
    return {"message": "Bot 正在停止..."}


@router.get("/stats/summary")
async def get_stats_summary(bridge: BridgeDep, user: UserDep):
    """Dashboard summary: today's conversations, items, next bump time."""
    from datetime import datetime

    bot = bridge.bot
    ctx = bot.context_manager if bot else None

    # Count today's messages from SQLite
    today_msg_count = 0
    active_conversations = 0
    if ctx:
        import sqlite3
        conn = sqlite3.connect(ctx.db_path)
        try:
            cursor = conn.cursor()
            today = datetime.now().strftime("%Y-%m-%d")
            cursor.execute(
                "SELECT COUNT(DISTINCT chat_id) FROM messages WHERE date(timestamp) = ?",
                (today,),
            )
            row = cursor.fetchone()
            active_conversations = row[0] if row else 0

            cursor.execute(
                "SELECT COUNT(*) FROM messages WHERE date(timestamp) = ?",
                (today,),
            )
            row = cursor.fetchone()
            today_msg_count = row[0] if row else 0
        finally:
            conn.close()

    # Item count (try cached data)
    item_count = 0
    try:
        import json
        data_path = "data/my_items_current.json"
        with open(data_path, "r", encoding="utf-8") as f:
            items = json.load(f)
            item_count = len(items)
    except Exception:
        pass

    return {
        "bot_online": bot.ws is not None if bot else False,
        "today_messages": today_msg_count,
        "today_conversations": active_conversations,
        "item_count": item_count,
        "manual_mode_count": len(bot.manual_mode_conversations) if bot else 0,
    }


@router.get("/cookie/status")
async def check_cookie_status(bridge: BridgeDep, user: UserDep):
    """Check if the current cookie is valid by calling hasLogin API."""
    bot = bridge.bot
    if bot is None:
        return {"valid": False, "reason": "Bot 未初始化"}

    try:
        xianyu = bot.xianyu
        # Check essential cookie fields first (fast check, no network)
        cookies = xianyu.session.cookies
        unb = cookies.get("unb", "")
        cookie2 = cookies.get("cookie2", "")

        if not unb or not cookie2:
            return {"valid": False, "reason": "Cookie 缺少关键字段 (unb/cookie2)"}

        # Run hasLogin in thread pool with timeout to avoid blocking
        import concurrent.futures
        loop = asyncio.get_event_loop()
        with concurrent.futures.ThreadPoolExecutor() as pool:
            login_ok = await asyncio.wait_for(
                loop.run_in_executor(pool, xianyu.hasLogin),
                timeout=10.0
            )

        if login_ok:
            return {"valid": True, "reason": ""}
        else:
            return {"valid": False, "reason": "Cookie 已失效或被风控，请在闲鱼网页版过滑块后更新"}
    except asyncio.TimeoutError:
        return {"valid": False, "reason": "检查超时，网络或风控限制中"}
    except Exception as e:
        return {"valid": False, "reason": f"检查失败: {str(e)}"}


@router.put("/cookie/update")
async def update_cookie(body: CookieUpdate, bridge: BridgeDep, user: UserDep):
    """Update COOKIES_STR in .env and reload bot cookies."""
    new_cookies = body.cookies_str.strip()
    if not new_cookies:
        return {"error": "Cookie 不能为空"}

    # 1. Persist to .env
    env_path = ".env"
    if not os.path.exists(env_path):
        with open(env_path, "w", encoding="utf-8") as f:
            pass
    set_key(env_path, "COOKIES_STR", new_cookies)
    os.environ["COOKIES_STR"] = new_cookies
    logger.info("Cookie 已更新到 .env 文件")

    # 2. Update bot instance cookies in memory
    bot = bridge.bot
    if bot is not None:
        from utils.xianyu_utils import trans_cookies
        bot.cookies_str = new_cookies
        bot.cookies = trans_cookies(new_cookies)
        bot.xianyu.session.cookies.clear()
        bot.xianyu.session.cookies.update(bot.cookies)
        logger.info("Bot 实例 Cookie 已热更新")

    # 3. Verify the new cookie
    try:
        login_ok = bot.xianyu.hasLogin() if bot else False
        if login_ok:
            return {"success": True, "valid": True, "message": "Cookie 更新成功且有效"}
        else:
            return {"success": True, "valid": False, "message": "Cookie 已保存，但验证失败（可能需要过滑块验证）"}
    except Exception as e:
        return {"success": True, "valid": False, "message": f"Cookie 已保存，验证异常: {e}"}
