import os
import re
import requests

BOT_TOKEN = os.environ.get("9088038999:AAEPTPECHSngFAIoFHNpkqDrg6O6zymRZiE
", "").strip()
CHAT_ID = os.environ.get("7926748519", "").strip()
TARGET_URL = "https://link999.win/FV5pj"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
    ),
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
}


def send_telegram(msg: str):
    if not BOT_TOKEN or not CHAT_ID:
        print("Thieu BOT_TOKEN hoac CHAT_ID")
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    r = requests.post(
        url,
        json={"chat_id": CHAT_ID, "text": msg, "disable_web_page_preview": False},
        timeout=10,
    )
    print("Telegram status:", r.status_code, r.text)


def main():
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

    print("Status:", resp.status_code, "| Final URL:", resp.url, "| Found:", found)

    if found:
        for link in found:
            send_telegram(f"🎯 Thấy link nè:\n{link}")
    else:
        print("Lan nay chua thay link linkhuongdan.online nao.")


if __name__ == "__main__":
    main()
