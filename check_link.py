import hashlib
import html
import json
import os
import re
import shutil
import threading
import time
import urllib.parse
import requests

BOT_TOKEN = "9088038999:AAEPTPECHSngFAIoFHNpkqDrg6O6zymRZiE"
CHAT_ID = "7926748519"
DEFAULT_URL = "https://link999.win/FV5pj"
TARGET_KEYWORD = "linkhuongdan.online"

LINKS_FILE = "links.json"
SCAN_INTERVAL = 200  # 2 phut moi lan tu quet ngam

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
}

START_TIME = time.time()
STATE_LOCK = threading.Lock()
TG_SESSION_LOCK = threading.Lock()
SCAN_COUNT = 0
LAST_SCAN_AT = "Chưa quét"
LAST_SNAPSHOTS = {}
TG_SESSION = None

MENU_KEYBOARD = {
    "keyboard": [
        [
            {"text": "🔍 Check ngay"},
            {"text": "🏓 Ping"},
            {"text": "📋 Danh sách link"},
        ]
    ],
    "resize_keyboard": True,
}


def get_tg_session() -> requests.Session:
    global TG_SESSION
    with TG_SESSION_LOCK:
        if TG_SESSION is None:
            s = requests.Session()
            s.headers.update({"Connection": "keep-alive"})
            TG_SESSION = s
        return TG_SESSION


def reset_tg_session():
    global TG_SESSION
    with TG_SESSION_LOCK:
        if TG_SESSION is not None:
            try:
                TG_SESSION.close()
            except Exception:
                pass
            TG_SESSION = None


def is_connection_reset_error(exc: BaseException) -> bool:
    cur = exc
    seen = set()
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, (ConnectionResetError, requests.exceptions.ConnectionError)):
            return True
        if getattr(cur, "errno", None) == 104:
            return True
        cur = getattr(cur, "__cause__", None) or getattr(cur, "__context__", None)
    return False


def load_links() -> list[str]:
    if not os.path.exists(LINKS_FILE):
        links = [DEFAULT_URL]
        save_links(links)
        return links
    try:
        with open(LINKS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            cleaned = [u.strip() for u in data if isinstance(u, str) and u.strip()]
            return cleaned if cleaned else [DEFAULT_URL]
    except Exception:
        pass
    return [DEFAULT_URL]


def save_links(links: list[str]):
    unique = []
    for u in links:
        u = u.strip()
        if u and u not in unique:
            unique.append(u)
    if not unique:
        unique = [DEFAULT_URL]
    with open(LINKS_FILE, "w", encoding="utf-8") as f:
        json.dump(unique, f, ensure_ascii=False, indent=2)


def send_tg(msg: str, cid: str = None, with_menu: bool = False):
    target = (cid or CHAT_ID).strip()
    if not BOT_TOKEN or not target:
        return
    payload = {
        "chat_id": target,
        "text": msg,
        "disable_web_page_preview": False,
    }
    if with_menu:
        payload["reply_markup"] = MENU_KEYBOARD

    for attempt in range(2):
        try:
            sess = get_tg_session()
            r = sess.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                json=payload,
                timeout=12,
            )
            if r.status_code != 200:
                print("TG send err:", r.status_code, r.text[:200])
            return
        except Exception as e:
            reset_tg_session()
            if attempt == 0 and is_connection_reset_error(e):
                time.sleep(0.5)
                continue
            print("TG exception:", e)
            return


def extract_candidate_urls(text: str, base_url: str) -> set[str]:
    candidates = set()
    if not text:
        return candidates

    unescaped = html.unescape(text)

    for raw in re.findall(r'https?://[^\s"\'<>\\)\]]+', unescaped):
        candidates.add(raw.rstrip(".,;)"))

    for raw in re.findall(r'https?:\\/\\/[^\s"\'<>\\)\]]+', unescaped):
        candidates.add(raw.replace("\\/", "/").rstrip(".,;)"))

    for m in re.findall(
        r'(?:url=|location(?:\.href)?\s*=\s*|window\.open\()\s*["\']?([^"\'\s;>)]+)',
        unescaped,
        flags=re.IGNORECASE,
    ):
        full = urllib.parse.urljoin(base_url, m.strip())
        if full.startswith("http"):
            candidates.add(full)

    extra = set()
    for u in list(candidates):
        parsed = urllib.parse.urlparse(u)
        qs = urllib.parse.parse_qs(parsed.query)
        for key, vals in qs.items():
            if any(k in key.lower() for k in ("url", "link", "target", "to", "redirect", "dest", "go")):
                for v in vals:
                    dec = urllib.parse.unquote(v).strip()
                    if dec.startswith("http"):
                        extra.add(dec)
                    elif TARGET_KEYWORD in dec:
                        extra.add(dec)

    return candidates | extra


def scan_single_url(url: str) -> dict:
    session = requests.Session()
    found = set()
    status = 0
    final_url = url
    body_hash = ""

    try:
        resp = session.get(url, headers=HEADERS, timeout=15, allow_redirects=True)
        status = resp.status_code
        final_url = resp.url
        content = resp.text or ""
        body_hash = hashlib.md5(content.encode("utf-8", errors="ignore")).hexdigest()

        for h in resp.history:
            if TARGET_KEYWORD in h.url:
                found.add(h.url)
        if TARGET_KEYWORD in resp.url:
            found.add(resp.url)

        for cand in extract_candidate_urls(content, resp.url):
            if TARGET_KEYWORD in cand:
                found.add(cand)

        meta_match = re.search(
            r'<meta[^>]+http-equiv=["\']?refresh["\']?[^>]+content=["\']?[^"\']*url=([^"\'\s;>]+)',
            content,
            flags=re.IGNORECASE,
        )
        if meta_match:
            next_url = urllib.parse.urljoin(resp.url, html.unescape(meta_match.group(1)))
            if next_url != resp.url:
                r2 = session.get(next_url, headers=HEADERS, timeout=12, allow_redirects=True)
                if TARGET_KEYWORD in r2.url:
                    found.add(r2.url)
                for cand in extract_candidate_urls(r2.text or "", r2.url):
                    if TARGET_KEYWORD in cand:
                        found.add(cand)

    except Exception as e:
        return {
            "url": url,
            "status": f"ERR({type(e).__name__})",
            "final_url": final_url,
            "found": [],
            "hash": "",
        }
    finally:
        session.close()

    return {
        "url": url,
        "status": status,
        "final_url": final_url,
        "found": sorted(found),
        "hash": body_hash,
    }


def run_all_scans(notify_on_change: bool = False, cid: str = None) -> list[dict]:
    global SCAN_COUNT, LAST_SCAN_AT
    links = load_links()
    results = [scan_single_url(u) for u in links]

    now_str = time.strftime("%H:%M:%S %d/%m", time.localtime())
    with STATE_LOCK:
        SCAN_COUNT += 1
        LAST_SCAN_AT = now_str

        for item in results:
            u = item["url"]
            prev = LAST_SNAPSHOTS.get(u)
            curr_sig = (str(item["status"]), item["hash"], tuple(item["found"]))
            prev_sig = (
                (str(prev["status"]), prev["hash"], tuple(prev["found"]))
                if prev
                else None
            )
            LAST_SNAPSHOTS[u] = item

            if notify_on_change and prev_sig is not None and curr_sig != prev_sig:
                if item["found"]:
                    msg = (
                        f"🎯 PHÁT HIỆN LINK MỤC TIÊU!\n"
                        f"Nguồn: {u}\n"
                        f"Đích: {item['final_url']}\n"
                        f"Tìm thấy:\n" + "\n".join(item["found"])
                    )
                else:
                    msg = (
                        f"🔄 TRẠNG THÁI TRANG THAY ĐỔI!\n"
                        f"Link: {u}\n"
                        f"Status: {item['status']} | URL cuối: {item['final_url']}"
                    )
                send_tg(msg, cid=cid, with_menu=True)
            elif notify_on_change and item["found"]:
                msg = (
                    f"🎯 THẤY LINK MỤC TIÊU!\n"
                    f"Nguồn: {u}\n"
                    f"Tìm thấy:\n" + "\n".join(item["found"])
                )
                send_tg(msg, cid=cid, with_menu=True)

    return results


def format_scan_report(results: list[dict]) -> str:
    lines = ["🔎 KẾT QUẢ QUÉT:"]
    for r in results:
        if r["found"]:
            lines.append(f"✅ {r['url']} -> THẤY:\n" + "\n".join(f"   • {x}" for x in r["found"]))
        else:
            lines.append(
                f"▫️ {r['url']}\n"
                f"   Status: {r['status']} | Final: {r['final_url']}\n"
                f"   Chưa thấy {TARGET_KEYWORD}"
            )
    return "\n".join(lines)


def format_uptime(seconds: float) -> str:
    s = int(seconds)
    days, s = divmod(s, 86400)
    hours, s = divmod(s, 3600)
    mins, secs = divmod(s, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if mins:
        parts.append(f"{mins}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def get_stats_text() -> str:
    with STATE_LOCK:
        cnt = SCAN_COUNT
        last_at = LAST_SCAN_AT
        links_total = len(load_links())

    up = format_uptime(time.time() - START_TIME)
    try:
        usage = shutil.disk_usage(".")
        free_gb = usage.free / (1024 ** 3)
        total_gb = usage.total / (1024 ** 3)
        disk_info = f"{free_gb:.1f}GB trống / {total_gb:.1f}GB"
    except Exception:
        disk_info = "Không đọc được"

    mem_info = "N/A"
    if os.path.exists("/proc/meminfo"):
        try:
            mem = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    k, v = line.split(":", 1)
                    mem[k.strip()] = int(v.strip().split()[0])
            if "MemTotal" in mem and "MemAvailable" in mem:
                avail_mb = mem["MemAvailable"] / 1024
                total_mb = mem["MemTotal"] / 1024
                mem_info = f"{avail_mb:.0f}MB trống / {total_mb:.0f}MB"
        except Exception:
            pass

    return (
        "📊 TRẠNG THÁI BOT\n"
        f"• Uptime: {up}\n"
        f"• Số lần đã quét: {cnt}\n"
        f"• Quét gần nhất: {last_at}\n"
        f"• Số link đang theo dõi: {links_total} (chu kỳ {SCAN_INTERVAL}s)\n"
        f"• RAM: {mem_info}\n"
        f"• Ổ đĩa: {disk_info}"
    )


def help_text() -> str:
    return (
        "🤖 HƯỚNG DẪN LỆNH NHANH\n"
        "• /check — Quét tất cả link ngay\n"
        "• /ping — Kiểm tra bot sống\n"
        "• /list — Xem danh sách link\n"
        "• /addlink <url> — Thêm link cần canh\n"
        "• /dellink <url hoặc số thứ tự> — Xóa link\n"
        "• /stats — Xem uptime, lượt quét & máy"
    )


def background_watcher():
    run_all_scans(notify_on_change=True)
    while True:
        time.sleep(SCAN_INTERVAL)
        try:
            run_all_scans(notify_on_change=True)
        except Exception as e:
            print("Background scan error:", e)


def handle_text_command(raw_text: str, cid: str):
    text = raw_text.strip()
    low = text.lower()

    if low in ("/start", "/help", "help"):
        send_tg(help_text(), cid=cid, with_menu=True)

    elif low in ("/ping", "ping", "🏓 ping"):
        send_tg("🏓 Pong! Bot đang chạy mượt.", cid=cid, with_menu=True)

    elif low in ("/check", "check", "/status", "🔍 check ngay"):
        res = run_all_scans(notify_on_change=False)
        send_tg(format_scan_report(res), cid=cid, with_menu=True)

    elif low in ("/list", "list", "📋 danh sách link"):
        links = load_links()
        body = "\n".join(f"{i+1}. {u}" for i, u in enumerate(links))
        send_tg(f"📋 Danh sách link ({len(links)}):\n{body}", cid=cid, with_menu=True)

    elif low.startswith("/addlink"):
        parts = text.split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            send_tg("Cú pháp: /addlink https://example.com", cid=cid, with_menu=True)
            return
        new_url = parts[1].strip()
        if not new_url.startswith(("http://", "https://")):
            new_url = "https://" + new_url
        links = load_links()
        if new_url in links:
            send_tg(f"ℹ️ Link này đã có trong danh sách:\n{new_url}", cid=cid, with_menu=True)
        else:
            links.append(new_url)
            save_links(links)
            send_tg(f"✅ Đã thêm link:\n{new_url}", cid=cid, with_menu=True)

    elif low.startswith("/dellink"):
        parts = text.split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            send_tg("Cú pháp: /dellink <số thứ tự hoặc url>", cid=cid, with_menu=True)
            return
        target = parts[1].strip()
        links = load_links()
        removed = None

        if target.isdigit():
            idx = int(target) - 1
            if 0 <= idx < len(links):
                removed = links.pop(idx)
        else:
            if target in links:
                links.remove(target)
                removed = target

        if removed:
            save_links(links)
            send_tg(f"🗑️ Đã xóa link:\n{removed}", cid=cid, with_menu=True)
        else:
            send_tg("⚠️ Không tìm thấy link hoặc số thứ tự phù hợp. Gõ /list để xem.", cid=cid, with_menu=True)

    elif low in ("/stats", "stats"):
        send_tg(get_stats_text(), cid=cid, with_menu=True)

    else:
        send_tg(
            "Dùng nút bên dưới hoặc gõ /help để xem danh sách lệnh nhé.",
            cid=cid,
            with_menu=True,
        )


def main():
    if not BOT_TOKEN:
        print("Thieu BOT_TOKEN")
        return

    # Khoi tao session sach ngay tu dau
    reset_tg_session()
    get_tg_session()

    t = threading.Thread(target=background_watcher, daemon=True)
    t.start()

    offset = None
    print("Bot live dang chay (da bat quan ly TG Session)...")
    if CHAT_ID:
        send_tg("🟢 Bot đã khởi động! Gõ /help hoặc bấm menu bên dưới.", cid=CHAT_ID, with_menu=True)

    try:
        while True:
            try:
                params = {"timeout": 10}
                if offset is not None:
                    params["offset"] = offset

                sess = get_tg_session()
                resp = sess.get(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
                    params=params,
                    timeout=15,
                )
                data = resp.json()
                if not data.get("ok"):
                    time.sleep(2)
                    continue

                for upd in data.get("result", []):
                    offset = upd["update_id"] + 1
                    msg = upd.get("message") or upd.get("edited_message") or {}
                    cid = str(msg.get("chat", {}).get("id", ""))
                    txt = msg.get("text") or ""
                    if not txt.strip():
                        continue
                    if CHAT_ID and cid != CHAT_ID:
                        continue
                    handle_text_command(txt, cid)

            except Exception as e:
                if is_connection_reset_error(e):
                    print("Connection reset detected -> lam moi TG Session...")
                    reset_tg_session()
                    time.sleep(1.5)
                else:
                    print("Poll error:", e)
                    reset_tg_session()
                    time.sleep(2)
    finally:
        reset_tg_session()


if __name__ == "__main__":
    main()
