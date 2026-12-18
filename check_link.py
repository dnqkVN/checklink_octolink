import html
import json
import os
import re
import shutil
import signal
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timezone

import requests

# ============================================================
# 1. CẤU HÌNH
# ============================================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "9088038999:AAEPTPECHSngFAIoFHNpkqDrg6O6zymRZiE")
CHAT_ID = os.getenv("CHAT_ID", "7926748519")

API_BASE = os.getenv("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
SCAN_PERIOD = max(30, int(os.getenv("SCAN_PERIOD", "120")))
TARGET_KEYWORD = os.getenv("TARGET_KEYWORD", "linkhuongdan.online")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LINKS_FILE = os.getenv("LINKS_FILE", os.path.join(BASE_DIR, "links.json"))
STATE_FILE = os.getenv("STATE_FILE", os.path.join(BASE_DIR, "state.json"))

DEFAULT_LINKS = ["https://link999.win/FV5pj"]

HTTP_TIMEOUT = 5
MAX_MESSAGE = 3800

UA = (
    "Mozilla/5.0 (Linux; Android 13; SM-A536E) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)

START_TS = time.time()
_lock = threading.RLock()
STOP_EVENT = threading.Event()

STATS = {"scans": 0, "last_scan": 0, "found_total": 0, "errors": 0}

KEY_MAIN = {
    "keyboard": [
        [
            {"text": "🔍 Check ngay"},
            {"text": "🏓 Ping"},
        ],
        [
            {"text": "📋 Danh sách link"},
            {"text": "/Stats"},
        ],
    ],
    "resize_keyboard": True,
}


# ============================================================
# 2. TIỆN ÍCH
# ============================================================
def log(*args):
    print(datetime.now().strftime("[%H:%M:%S]"), *args, flush=True)


def now_ts():
    return int(time.time())


def fmt_ts(ts):
    if not ts:
        return "chưa có"
    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().strftime("%d/%m/%Y %H:%M:%S")


def human_time(sec):
    sec = int(sec)
    d, sec = divmod(sec, 86400)
    h, sec = divmod(sec, 3600)
    m, s = divmod(sec, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h or d:
        parts.append(f"{h}h")
    if m or h or d:
        parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)


def cut(text, limit=MAX_MESSAGE):
    text = text or ""
    return text if len(text) <= limit else text[: limit - 20] + "\n…(đã cắt bớt)"


def norm_url(u):
    """Chuẩn hoá URL: bỏ escape \\/, khoảng trắng, dấu câu cuối."""
    if not u:
        return ""
    u = str(u).replace("\\/", "/").replace("\\u002F", "/").strip()
    u = u.strip("\"'`<>()[] \t\r\n")
    u = u.rstrip(".,;:!?)")
    return u


def host_of(u):
    try:
        h = urllib.parse.urlparse(u).hostname or ""
        return h.lower().lstrip("www.") if h.lower().startswith("www.") else h.lower()
    except Exception:
        return ""


def is_target(u):
    h = host_of(u)
    return TARGET_KEYWORD.lower() in h or TARGET_KEYWORD.lower() in str(u).lower()


def _handle_sigterm(signum, frame):
    log(f"Nhận tín hiệu {signum}, đang lưu trạng thái và thoát gọn...")
    STOP_EVENT.set()


# ============================================================
# 3. links.json — tự tạo, chống trùng, giữ thứ tự
# ============================================================
def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) or isinstance(data, list):
                return data
    except Exception:
        pass
    return default


def save_json(path, data):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception as e:
        log("save_json lỗi:", e)
        return False


def load_links():
    with _lock:
        raw = load_json(LINKS_FILE, None)
        links = []
        if isinstance(raw, dict):
            raw = raw.get("links", [])
        if isinstance(raw, list):
            for item in raw:
                u = norm_url(item.get("url") if isinstance(item, dict) else item)
                if u and u not in links:
                    links.append(u)
        for u in DEFAULT_LINKS:
            if u not in links:
                links.insert(0, u)
        if not os.path.exists(LINKS_FILE):
            save_json(LINKS_FILE, {"links": links})
            log("Tạo mới", LINKS_FILE, "với", len(links), "link")
        return links


def save_links(links):
    with _lock:
        seen, out = set(), []
        for u in links:
            u = norm_url(u)
            if u and u not in seen:
                seen.add(u)
                out.append(u)
        save_json(LINKS_FILE, {"links": out})
        return out


def add_link(u):
    u = norm_url(u)
    if not u.startswith(("http://", "https://")):
        return False, "URL phải bắt đầu bằng http:// hoặc https://"
    with _lock:
        links = load_links()
        if u in links:
            return False, "Link này đã có trong danh sách"
        links.append(u)
        save_links(links)
    return True, f"Đã thêm:\n{u}"


def del_link(key):
    key = str(key).strip()
    with _lock:
        links = load_links()
        if key.isdigit():
            idx = int(key) - 1
            if idx < 0 or idx >= len(links):
                return False, f"Số thứ tự ngoài phạm vi (1…{len(links)})"
            removed = links.pop(idx)
            save_links(links)
            return True, f"Đã xoá #{idx + 1}:\n{removed}"
        u = norm_url(key)
        if u in links:
            links.remove(u)
            save_links(links)
            return True, f"Đã xoá:\n{u}"
        return False, "Không tìm thấy link để xoá (dùng số thứ tự hoặc URL đầy đủ)"


# ============================================================
# 4. TRẠNG THÁI ĐÃ THÔNG BÁO
# ============================================================
def load_state():
    with _lock:
        st = load_json(STATE_FILE, {})
        if not isinstance(st, dict):
            st = {}
        st.setdefault("notified", {})
        return st


def save_state(st):
    with _lock:
        save_json(STATE_FILE, st)


# ============================================================
# 5. TELEGRAM API
# ============================================================
def tg(method, payload=None, timeout=30):
    url = f"{API_BASE}/bot{BOT_TOKEN}/{method}"
    try:
        r = requests.post(url, json=payload or {}, timeout=timeout)
        return r.json()
    except Exception as e:
        log("tg lỗi", method, e)
        return {"ok": False, "description": str(e)}


def send(text, chat_id=None, kb=None):
    payload = {
        "chat_id": chat_id or CHAT_ID,
        "text": cut(text),
        "disable_web_page_preview": True,
    }
    if kb is not None:
        payload["reply_markup"] = kb
    res = tg("sendMessage", payload)
    if not res.get("ok"):
        log("sendMessage fail:", res.get("description"))
    return res


def get_updates(offset=None, timeout=25):
    payload = {"timeout": timeout, "allowed_updates": ["message", "edited_message"]}
    if offset:
        payload["offset"] = offset
    return tg("getUpdates", payload, timeout=timeout + 10)


# ============================================================
# 6. BÓC TÁCH URL TỪ RESPONSE
# ============================================================
RE_META = re.compile(
    r'<meta[^>]+http-equiv\s*=\s*["\']?refresh["\']?[^>]*content\s*=\s*["\']([^"\']+)["\']',
    re.I,
)
RE_META2 = re.compile(
    r'<meta[^>]+content\s*=\s*["\']([^"\']*url\s*=[^"\']+)["\'][^>]*http-equiv\s*=\s*["\']?refresh',
    re.I,
)
RE_LOCATION = re.compile(
    r'(?:location\s*\.\s*(?:href|replace|assign)\s*[=(]|window\.open\s*\()\s*["\']([^"\']+)',
    re.I,
)
RE_RAW_URL = re.compile(r'https?:(?:\\?/){2}[^\s"\'<>()\\]+', re.I)
RE_JS_URL = re.compile(r'["\'](https?:\\?/[^"\']{6,300})["\']', re.I)


def urls_from_query(url):
    """Bắt URL nằm trong tham số query (vd ?url=..., ?redirect=...)."""
    out = []
    try:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    except Exception:
        return out
    keys = (
        "url", "u", "link", "redirect", "redirect_url", "next", "goto",
        "target", "dest", "destination", "return", "r", "to", "continue",
    )
    for k, vals in qs.items():
        for v in vals:
            v = norm_url(urllib.parse.unquote(v))
            if v.startswith(("http://", "https://")):
                out.append(v)
            elif k.lower() in keys and "." in v:
                out.append(v)
    return out


def candidates_from(resp, body):
    """Gom mọi URL khả nghi từ response: history, final, meta refresh, JS, query."""
    raw = []
    for h in list(resp.history) + [resp]:
        raw.append(h.headers.get("Location", ""))
        raw.append(h.url)

    text = body or ""
    for m in RE_META.findall(text) + RE_META2.findall(text):
        mm = re.search(r'url\s*=\s*([^;]+)', m, re.I)
        if mm:
            raw.append(mm.group(1))
    for m in RE_LOCATION.findall(text):
        raw.append(m)
    for m in RE_RAW_URL.findall(text):
        raw.append(m)
    for m in RE_JS_URL.findall(text):
        raw.append(m)

    out = []
    for item in raw:
        u = norm_url(html.unescape(item))
        if not u:
            continue
        if not u.startswith(("http://", "https://")):
            if u.startswith("//"):
                u = "https:" + u
            else:
                try:
                    u = urllib.parse.urljoin(resp.url, u)
                except Exception:
                    continue
        if not u.startswith(("http://", "https://")):
            continue
        out.append(u)
        out.extend(urls_from_query(u))

    seen, uniq = set(), []
    for u in out:
        if u not in seen:
            seen.add(u)
            uniq.append(u)
    return uniq


def extract_page_tokens(body):
    """Bóc các 'token' hữu ích của trang: nonce, ajax_url, api key, id bài viết, form action."""
    body = body or ""
    found = {}

    def put(k, v):
        v = (v or "").strip()
        if v and k not in found:
            found[k] = v[:200]

    for pat, name in (
        (r'_wpnonce["\']?\s*[:=]\s*["\']([a-z0-9]+)', "wpnonce"),
        (r'nonce["\']?\s*[:=]\s*["\']([a-zA-Z0-9]+)', "nonce"),
        (r'admin-ajax\.php', "admin_ajax"),
        (r'ajaxurl["\']?\s*[:=]\s*["\']([^"\']+)', "ajax_url"),
        (r'(?:api[_-]?key|apikey|access[_-]?token|token)["\']?\s*[:=]\s*["\']([^"\']{6,120})', "api_token"),
        (r'wp-json/wp/v2/posts/(\d+)', "post_id"),
        (r'<form[^>]+action=["\']([^"\']+)["\']', "form_action"),
        (r'data-(?:token|key|nonce)=["\']([^"\']+)', "data_attr_token"),
    ):
        m = re.search(pat, body, re.I)
        if m:
            put(name, m.group(1) if m.groups() else "có")
    return found


# ============================================================
# 7. QUÉT 1 LINK
# ============================================================
def scan_url(url):
    """
    Trả về dict: {url, ok, status, final, found:[...], tokens:{}, error, tried:[]}
    Session riêng cho mỗi lần quét, đóng trong finally.
    """
    result = {
        "url": url,
        "ok": False,
        "status": 0,
        "final": "",
        "found": [],
        "tokens": {},
        "error": "",
        "tried": [],
    }
    sess = requests.Session()
    try:
        sess.headers.update({
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
            "Upgrade-Insecure-Requests": "1",
        })
        resp = sess.get(url, allow_redirects=True, timeout=HTTP_TIMEOUT)
        body = resp.text if resp.encoding else resp.content.decode("utf-8", "replace")
        result.update({
            "ok": True,
            "status": resp.status_code,
            "final": resp.url,
            "tokens": extract_page_tokens(body),
        })
        cands = candidates_from(resp, body)
        result["tried"] = cands[:40]
        found = [u for u in cands if is_target(u)]
        seen, out = set(), []
        for u in found:
            if u not in seen:
                seen.add(u)
                out.append(u)
        result["found"] = out
    except requests.exceptions.SSLError as e:
        result["error"] = f"SSL: {e}"
    except requests.exceptions.ConnectTimeout:
        result["error"] = "Timeout kết nối"
    except requests.exceptions.ReadTimeout:
        result["error"] = "Timeout đọc dữ liệu"
    except requests.exceptions.TooManyRedirects:
        result["error"] = "Quá nhiều chuyển hướng"
    except requests.exceptions.RequestException as e:
        result["error"] = f"Lỗi request: {type(e).__name__}"
    except Exception as e:
        result["error"] = f"Lỗi khác: {e}"
    finally:
        try:
            sess.close()
        except Exception:
            pass
    return result


def scan_all():
    links = load_links()
    results = []
    for u in links:
        if STOP_EVENT.is_set():
            break
        r = scan_url(u)
        results.append(r)
        with _lock:
            STATS["scans"] += 1
            if r["found"]:
                STATS["found_total"] += len(r["found"])
            if r["error"]:
                STATS["errors"] += 1
        STOP_EVENT.wait(1.0)
    with _lock:
        STATS["last_scan"] = now_ts()
    return results


# ============================================================
# 8. BÁO CÁO
# ============================================================
def report(results, title="🔍 Kết quả kiểm tra"):
    lines = [f"{title} ({len(results)} link) — {datetime.now().strftime('%H:%M:%S')}", ""]
    for i, r in enumerate(results, 1):
        lines.append(f"{i}) {r['url']}")
        if not r["ok"]:
            lines.append(f"   ❌ {r['error'] or 'không lấy được dữ liệu'}")
            lines.append("")
            continue
        if r["found"]:
            lines.append(f"   ✅ Thấy {len(r['found'])} link đích:")
            for f in r["found"][:8]:
                lines.append(f"   • {f}")
            if len(r["found"]) > 8:
                lines.append(f"   … +{len(r['found']) - 8} link nữa")
        else:
            lines.append(f"   Status: {r['status']} · Final: {r['final']}")
            lines.append(f"   ⚠️ Chưa thấy {TARGET_KEYWORD} trong lần quét này")
            lines.append("      (có thể do chuyển hướng bằng JS, captcha, hoặc trang đã hết lượt)")
        if r["tokens"]:
            tk = ", ".join(f"{k}={v}" for k, v in list(r["tokens"].items())[:4])
            lines.append(f"   🔑 token: {tk}")
        lines.append("")
    return "\n".join(lines).strip()


def notify_new_findings(results):
    """Chỉ gửi khi có link đích MỚI so với lần thông báo trước."""
    st = load_state()
    notified = st.get("notified", {})
    changed = False
    for r in results:
        if not r["found"]:
            continue
        old = set(notified.get(r["url"], []))
        new = [u for u in r["found"] if u not in old]
        if not new:
            continue
        notified[r["url"]] = sorted(old | set(r["found"]))
        changed = True
        msg = [f"🚨 Phát hiện {len(new)} link {TARGET_KEYWORD} mới", ""]
        msg.append(f"Từ: {r['url']}")
        msg.append(f"Status: {r['status']} · Final: {r['final']}")
        msg.append("")
        for u in new[:10]:
            msg.append(f"• {u}")
        if len(new) > 10:
            msg.append(f"… +{len(new) - 10} link nữa")
        msg.append("")
        msg.append(f"🕒 {fmt_ts(now_ts())}")
        send("\n".join(msg), kb=KEY_MAIN)
        log("Đã thông báo", len(new), "link mới từ", r["url"])
        STOP_EVENT.wait(1.0)
    if changed:
        st["notified"] = notified
        save_state(st)


def stats_text():
    up = time.time() - START_TS
    links = load_links()
    mem = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                k, _, rest = line.partition(":")
                mem[k.strip()] = rest.strip()
    except Exception:
        pass

    def mb(key):
        try:
            return int(mem.get(key, "0 kB").split()[0]) // 1024
        except Exception:
            return 0

    free_mb, total_mb = mb("MemAvailable"), mb("MemTotal")
    mem_str = f"{free_mb} MB trống / {total_mb} MB" if total_mb else "không đọc được /proc/meminfo"

    try:
        du = shutil.disk_usage(BASE_DIR)
        disk = f"{du.free // (1024 ** 3)} GB trống / {du.total // (1024 ** 3)} GB"
    except Exception:
        disk = "không đọc được"

    with _lock:
        scans = STATS["scans"]
        last_scan = STATS["last_scan"]
        found_total = STATS["found_total"]
        errors = STATS["errors"]

    return cut("\n".join([
        "📊 Thống kê bot",
        "",
        f"⏱ Uptime: {human_time(up)}",
        f"🔁 Tổng lượt quét: {scans}",
        f"🕒 Quét gần nhất: {fmt_ts(last_scan)}",
        f"🔗 Đang theo dõi: {len(links)} link",
        f"⏳ Chu kỳ quét: {SCAN_PERIOD}s",
        f"✅ Tổng link đích đã thấy: {found_total}",
        f"⚠️ Lỗi request: {errors}",
        f"🧠 RAM: {mem_str}",
        f"💾 Ổ đĩa: {disk}",
        f"🎯 Từ khoá: {TARGET_KEYWORD}",
    ]))


def list_text():
    links = load_links()
    if not links:
        return "Danh sách trống."
    lines = [f"📋 Danh sách link ({len(links)})", ""]
    for i, u in enumerate(links, 1):
        lines.append(f"{i}. {u}")
    return "\n".join(lines)


# ============================================================
# 9. XỬ LÝ LỆNH
# ============================================================
HELP = """🤖 Bot giám sát link

/check – quét ngay và báo cáo chi tiết
/list – danh sách link đang theo dõi
/addlink <url> – thêm link
/dellink <số thứ tự|url> – xoá link
/stats – uptime, số lượt quét, RAM, ổ đĩa
/ping – kiểm tra bot sống
/help – trợ giúp

Chu kỳ quét nền: {period}s. Chỉ nhắn khi có link {target} MỚI.""".format(
    period=SCAN_PERIOD, target=TARGET_KEYWORD
)


def handle_text(text, chat_id):
    t = (text or "").strip()
    low = t.lower()

    if low in ("/start", "start"):
        send("👋 Bot đã sẵn sàng.\n\n" + HELP, chat_id, KEY_MAIN)
        return

    if low in ("/help", "help"):
        send(HELP, chat_id, KEY_MAIN)
        return

    if low in ("/ping", "ping", "🏓 ping"):
        send(f"🏓 Pong!\nUptime: {human_time(time.time() - START_TS)}", chat_id, KEY_MAIN)
        return

    if low in ("/list", "📋 danh sách link", "danh sách link", "/links"):
        send(list_text(), chat_id, KEY_MAIN)
        return

    if low in ("/stats", "stats", "/status"):
        send(stats_text(), chat_id, KEY_MAIN)
        return

    if low in ("/check", "check", "🔍 check link", "check link", "🔍 check ngay", "/checknow"):
        send("⏳ Đang quét " + str(len(load_links())) + " link…", chat_id)
        results = scan_all()
        send(report(results), chat_id, KEY_MAIN)
        notify_new_findings(results)
        return

    if low.startswith("/addlink") or low.startswith("addlink"):
        parts = t.split(None, 1)
        if len(parts) < 2 or not norm_url(parts[1]):
            send("Cú pháp: /addlink https://vidu.com/abc", chat_id, KEY_MAIN)
            return
        ok, msg = add_link(parts[1])
        send(("✅ " if ok else "⚠️ ") + msg, chat_id, KEY_MAIN)
        return

    if low.startswith("/dellink") or low.startswith("dellink"):
        parts = t.split(None, 1)
        if len(parts) < 2:
            send("Cú pháp: /dellink 2   hoặc   /dellink https://vidu.com/abc", chat_id, KEY_MAIN)
            return
        ok, msg = del_link(parts[1])
        send(("✅ " if ok else "⚠️ ") + msg, chat_id, KEY_MAIN)
        return

    if t.startswith("/"):
        send("Lệnh không rõ. Gõ /help", chat_id, KEY_MAIN)
        return

    send("Dùng các nút bên dưới hoặc /help.", chat_id, KEY_MAIN)


# ============================================================
# 10. QUÉT NỀN
# ============================================================
def background_watcher():
    log(f"Watcher bắt đầu, chu kỳ {SCAN_PERIOD}s")
    while not STOP_EVENT.is_set():
        try:
            results = scan_all()
            if STOP_EVENT.is_set():
                break
            log(
                f"Quét xong {len(results)} link, "
                f"{sum(1 for r in results if r['found'])} link có đích"
            )
            notify_new_findings(results)
        except Exception as e:
            log("Watcher lỗi:", e)
            with _lock:
                STATS["errors"] += 1
        STOP_EVENT.wait(SCAN_PERIOD)


# ============================================================
# 11. MAIN
# ============================================================
def main():
    signal.signal(signal.SIGTERM, _handle_sigterm)
    signal.signal(signal.SIGINT, _handle_sigterm)

    if not os.path.exists(LINKS_FILE):
        save_links(DEFAULT_LINKS)
        log("Đã tạo links.json với link mặc định")
    if not os.path.exists(STATE_FILE):
        save_state({"notified": {}})
        log("Đã tạo state.json")

    log("LINKS_FILE =", LINKS_FILE)
    log("STATE_FILE =", STATE_FILE)

    me = tg("getMe", {})
    if not me.get("ok"):
        log("CẢNH BÁO: getMe thất bại —", me.get("description"), "| kiểm tra BOT_TOKEN")

    send(
        f"🤖 Bot online\nChu kỳ quét: {SCAN_PERIOD}s · Đang theo dõi "
        f"{len(load_links())} link\nTừ khoá: {TARGET_KEYWORD}",
        kb=KEY_MAIN,
    )

    threading.Thread(target=background_watcher, daemon=True).start()

    offset = None
    while not STOP_EVENT.is_set():
        try:
            res = get_updates(offset, timeout=15)
            if not res.get("ok"):
                STOP_EVENT.wait(5)
                continue
            for upd in res.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or upd.get("edited_message") or {}
                text = msg.get("text", "")
                chat_id = str((msg.get("chat") or {}).get("id", CHAT_ID))
                if not text:
                    continue
                if str(chat_id) != str(CHAT_ID):
                    send("Bot này chỉ phục vụ chủ sở hữu.", chat_id)
                    continue
                handle_text(text, chat_id)
        except KeyboardInterrupt:
            log("Dừng theo yêu cầu")
            STOP_EVENT.set()
            break
        except Exception as e:
            log("Polling lỗi:", e)
            STOP_EVENT.wait(5)

    save_state(load_state())
    log("Đã thoát gọn.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
