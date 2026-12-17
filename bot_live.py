cat << 'EOF' > bot_live.py
import re
import time
import requests

BOT_TOKEN = "9088038999:AAEPTPECHSngFAIoFHNpkqDrg6O6zymRZiE"
CHAT_ID = "7926748519"
TARGET_URL = "https://link999.win/FV5pj"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36"
        " Chrome/120.0.0.0 Mobile Safari/537.36"
    )
}


def send_tg(msg, cid=None):
  target = (cid or CHAT_ID).strip()
  if BOT_TOKEN and target:
    requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={"chat_id": target, "text": msg},
        timeout=10,
    )


def scan_link():
  resp = requests.get(
      TARGET_URL, headers=HEADERS, timeout=15, allow_redirects=True
  )
  found = {
      u
      for u in [resp.url]
      + [h.url for h in resp.history]
      + re.findall(r'https?://[^\s"\'<>]+', resp.text)
      if "linkhuongdan.online" in u
  }
  return resp.status_code, resp.url, found


def main():
  offset = None
  print("Bot dang chay truc tiep tren Termux...")
  while True:
    try:
      params = {"timeout": 10}
      if offset is not None:
        params["offset"] = offset
      data = requests.get(
          f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates",
          params=params,
          timeout=15,
      ).json()
      for upd in data.get("result", []):
        offset = upd["update_id"] + 1
        msg = upd.get("message") or {}
        cid = str(msg.get("chat", {}).get("id", ""))
        txt = (msg.get("text") or "").strip().lower()
        if not txt or (CHAT_ID and cid != CHAT_ID):
          continue
        if txt in ("/ping", "ping"):
          send_tg("🏓 Pong! Bot đang chạy live trên Termux.", cid)
        elif txt in ("/check", "check", "/start"):
          st, furl, found = scan_link()
          send_tg(
              (
                  "🎯 Thấy link:\n" + "\n".join(sorted(found))
                  if found
                  else (
                      f"ℹ️ Status: {st} | URL: {furl} — Chưa thấy"
                      " linkhuongdan.online"
                  )
              ),
              cid,
          )
        else:
          send_tg("Gõ /ping hoặc /check để test nhé.", cid)
    except Exception as e:
      print("Loi:", e)
      time.sleep(2)


if __name__ == "__main__":
  main()
EOF
