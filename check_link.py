import json
import os
import re
import requests

BOT_TOKEN = os.environ.get("9088038999:AAEPTPECHSngFAIoFHNpkqDrg6O6zymRZiE
", "").strip()
CHAT_ID = os.environ.get("7926748519", "").strip()
TARGET_URL = "https://link999.win/FV5pj"
OFFSET_FILE = ".tg_offset.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
}


def send_telegram(msg: str, target_chat_id: str = None):
    cid = (target_chat_id or CHAT_ID).strip()
    if not BOT_TOKEN or not cid:
        print("Thieu BOT_TOKEN hoac CHAT_ID")
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(
            url,
            json={
                "chat_id": cid,
                "text": msg,
                "disable_web_page_preview": False,
            },
            timeout=10,
        )
        print("Telegram status:", r.status_code)
    except Exception as e:
        print("Loi gui Telegram:", e)


def load_last_offset() -> int:
    if os.path.exists(OFFSET_FILE):
        try:
            with open(OFFSET_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return int(data.get("offset", 0))
        except Exception:
            return 0
    return 0


def save_last_offset(offset: int):
    try:
        with open(OFFSET_FILE, "w", encoding="utf-8") as f:
            json.dump({"offset": offset}, f)
    except Exception as e:
        print("Khong luu duoc offset:", e)


def scan_target_link() -> tuple[int, str, set[str]]:
    session = requests.Session()
    resp = session.get(
        TARGET_URL, headers=HEADERS, timeout=15, allow_redirects=True
    )

    found = set()
    for h in resp.history:
        if "linkhuongdan.online" in h.url:
            found.add(h.url)
    if "linkhuongdan.online" in resp.url:
        found.add(resp.url)

    for u in re.findall(r'https?://[^\s"\'<>]+', resp.text):
        if "linkhuongdan.online" in u:
            found.add(u)

    return resp.status_code, resp.url, found


def handle_chat_messages():
    if not BOT_TOKEN:
        return
    offset = load_last_offset()
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    params = {"timeout": 2}
    if offset > 0:
        params["offset"] = offset

    try:
        r = requests.get(url, params=params, timeout=15)
        data = r.json()
    except Exception as e:
        print("Loi doc tin nhan Telegram:", e)
        return

    if not data.get("ok"):
        print("Telegram getUpdates khong ok:", data)
        return

    updates = data.get("result", [])
    max_update_id = None

    for upd in updates:
        uid = upd.get("update_id")
        if uid is not None:
            max_update_id = uid if max_update_id is None else max(max_update_id, uid)

        msg = upd.get("message") or upd.get("edited_message")
        if not msg:
            continue

        sender_id = str(msg.get("chat", {}).get("id", ""))
        text = (msg.get("text") or "").strip()

        # Chỉ phản hồi đúng CHAT_ID của bạn để người lạ không điều khiển bot
        if CHAT_ID and sender_id != CHAT_ID:
            continue

        if not text:
            continue

        cmd = text.lower()
        if cmd in ("/start", "/help", "help"):
            send_telegram(
                "👋 Mình đây! Bạn có thể nhắn:\n"
                "• /check hoặc check : quét link ngay\n"
                "• /ping hoặc ping : kiểm tra bot",
                sender_id,
            )
        elif cmd in ("/ping", "ping"):
            send_telegram("🏓 Pong! Bot vẫn hoạt động nhé.", sender_id)
        elif cmd in ("/check", "check", "/status", "status"):
            status, final_url, found = scan_target_link()
            if found:
                links_text = "\n".join(sorted(found))
                send_telegram(f"🎯 Thấy link nè:\n{links_text}", sender_id)
            else:
                send_telegram(
                    f"ℹ️ Đã quét xong (Status: {status}).\n"
                    f"URL cuối: {final_url}\n"
                    "Chưa thấy link linkhuongdan.online nào.",
                    sender_id,
                )
        else:
            send_telegram(
                f"Bạn vừa nhắn: \"{text}\"\n"
                "Gõ /check để mình quét link ngay hoặc /ping để test nhé.",
                sender_id,
            )

    if max_update_id is not None:
        save_last_offset(max_update_id + 1)


def main():
    # 1. Đọc và phản hồi tin nhắn chat bạn gửi cho bot
    handle_chat_messages()

    # 2. Quét định kỳ tự động và báo nếu bắt được link
    status, final_url, found = scan_target_link()
    print("Status:", status, "| Final URL:", final_url, "| Found:", found)

    if found:
        for link in sorted(found):
            send_telegram(f"🎯 Thấy link nè:\n{link}")
    else:
        print("Lan nay chua thay link linkhuongdan.online nao.")


if __name__ == "__main__":
    main()
