#!/usr/bin/env python3
"""Run ONCE on your own computer to let the daily job upload to your channel.

    python3 youtube_auth.py client_secret.json

It opens a browser, you log in to the Google account that owns the channel
and press Allow. It then prints the three values to save in the Claude
environment settings: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN.
Only the Python standard library is needed. Never paste these values in chat.
"""
import base64, hashlib, http.server, json, secrets, sys, urllib.parse, urllib.request, webbrowser

SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 youtube_auth.py client_secret.json")
    cfg = json.load(open(sys.argv[1]))
    cfg = cfg.get("installed") or cfg.get("web") or cfg
    cid, csec = cfg["client_id"], cfg["client_secret"]

    result = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" in q or "error" in q:
                result.update({k: v[0] for k, v in q.items()})
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write("<h2>เรียบร้อย! กลับไปดูที่หน้าต่าง Terminal ได้เลย</h2>".encode())
            else:
                self.send_response(404); self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    print("กำลังเปิดเบราว์เซอร์... ถ้าไม่เปิดเอง ให้คัดลอกลิงก์นี้ไปเปิด:\n" + url + "\n")
    webbrowser.open(url)
    while "code" not in result and "error" not in result:
        srv.handle_request()
    if "error" in result:
        sys.exit("ถูกปฏิเสธ: " + result["error"])
    if result.get("state") != state:
        sys.exit("state ไม่ตรงกัน ลองใหม่อีกครั้ง")

    body = urllib.parse.urlencode({
        "code": result["code"], "client_id": cid, "client_secret": csec,
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier}).encode()
    tok = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", body))
    if "refresh_token" not in tok:
        sys.exit("ไม่ได้ refresh token: " + json.dumps(tok))
    print("สำเร็จ! นำ 3 ค่านี้ไปใส่ใน Environment variables ของ Claude (ห้ามวางในแชต):\n")
    print(f"YT_CLIENT_ID={cid}")
    print(f"YT_CLIENT_SECRET={csec}")
    print(f"YT_REFRESH_TOKEN={tok['refresh_token']}")


if __name__ == "__main__":
    main()
