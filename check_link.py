import os, re, requests

BOT_TOKEN = os.environ.get("9088038999:AAEPTPECHSngFAIoFHNpkqDrg6O6zymRZiE
", "").strip()
CHAT_ID = os.environ.get("7926748519", "").strip()
TARGET_URL = "https://link999.win/FV5pj"
HEADERS = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36"}

def send_tg(msg, cid=None):
    target = (cid or CHAT_ID).strip()
    if BOT_TOKEN and target:
        r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": target, "text": msg}, timeout=10)
        print("TG:", r.status_code)

def scan_link():
    resp = requests.get(TARGET_URL, headers=HEADERS, timeout=15, allow_redirects=True)
    found = {u for u in [resp.url] + [h.url for h in resp.history] + re.findall(r'https?://[^\s"\'<>]+', resp.text) if "linkhuongdan.online" in u}
    return resp.status_code, resp.url, found

def chat_loop():
    if not BOT_TOKEN:
        return
    try:
        data = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates", timeout=15).json()
    except Exception as e:
        print("Err getUpdates:", e)
        return
    for upd in data.get("result", []):
        msg = upd.get("message") or {}
        cid = str(msg.get("chat", {}).get("id", ""))
        txt = (msg.get("text") or "").strip().lower()
        if not txt or (CHAT_ID and cid != CHAT_ID):
            continue
        if txt in ("/ping", "ping"):
            send_tg("🏓 Pong! Bot đang chạy.", cid)
        elif txt in ("/check", "check", "/start"):
            st, furl, found = scan_link()
            send_tg("🎯 Thấy link:\n" + "\n".join(sorted(found)) if found else f"ℹ️ Status: {st} | URL: {furl} — Chưa thấy linkhuongdan.online", cid)
        else:
            send_tg("Gõ /ping hoặc /check để test nhé.", cid)

def main():
    chat_loop()
    st, furl, found = scan_link()
    print("Status:", st, "| Final URL:", furl, "| Found:", found)
    for link in sorted(found):
        send_tg(f"🎯 Thấy link nè:\n{link}")

if __name__ == "__main__":
    main()
