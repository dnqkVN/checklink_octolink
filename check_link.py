import os
import re
import requests

BOT_TOKEN = os.environ.get("9088038999:AAHJE8rbr--Ho8YTqQQ7_uNCqjQak-6kyb4", "")
CHAT_ID = os.environ.get("7926748519", "")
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
    print("Thiếu BOT_TOKEN hoặc CHAT_ID")
    return
  url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
  r = requests.post(url, json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
  print("Telegram status:", r.status_code)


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
  for link in found:
    send_telegram(f"🎯 Thấy link nè:\n{link}")


if __name__ == "__main__":
  main()
