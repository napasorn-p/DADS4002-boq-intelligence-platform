#!/usr/bin/env python3
"""Upload a rendered "รู้แล้วว้าว!" episode to YouTube (YouTube Data API v3).

    python3 upload.py facts/ep019.json --out output [--privacy private|unlisted|public]

Needs env vars YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (see YOUTUBE_SETUP.md).
Uploads output/factsNNN.mp4, then tries to set factsNNN_thumbnail.png
(custom thumbnails need a phone-verified channel; failure there is only a warning).
Records each upload in facts/uploaded.json so an episode is never uploaded twice.
Note: until the Google Cloud project passes YouTube's API audit, YouTube forces
API uploads to private no matter what --privacy says.
"""
import argparse, json, os, sys, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "facts", "uploaded.json")


def call(url, data=None, headers=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        return urllib.request.urlopen(req, timeout=600)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} from {url.split('?')[0]}: {e.read().decode(errors='replace')[:800]}")


def access_token():
    miss = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN") if not os.environ.get(k)]
    if miss:
        sys.exit("missing env vars: " + ", ".join(miss) + " (see YOUTUBE_SETUP.md)")
    body = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    return json.load(call("https://oauth2.googleapis.com/token", body))["access_token"]


def metadata(ep, privacy):
    tags = ep["tags"]
    hashtags = " ".join("#" + t.replace(" ", "") for t in tags[:5])
    return {
        "snippet": {
            "title": f"{ep['title']} | รู้แล้วว้าว! EP.{ep['number']}"[:100],
            "description": f"{ep['description']}\n\n{hashtags} #shorts",
            "tags": tags,
            "categoryId": "27",  # Education
            "defaultLanguage": "th",
        },
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--out", default="output")
    ap.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    ap.add_argument("--force", action="store_true", help="upload even if already logged")
    a = ap.parse_args()

    ep = json.load(open(a.episode, encoding="utf-8"))
    tag = f"facts{ep['number']:03d}"
    video = os.path.join(a.out, f"{tag}.mp4")
    thumb = os.path.join(a.out, f"{tag}_thumbnail.png")
    log = json.load(open(LOG)) if os.path.exists(LOG) else {}
    if tag in log and not a.force:
        print(f"{tag} already uploaded: https://youtu.be/{log[tag]['id']}")
        return
    if not os.path.exists(video):
        sys.exit(f"missing {video}; render it first")

    tok = access_token()
    auth = {"Authorization": f"Bearer {tok}"}
    size = os.path.getsize(video)
    init = call(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        json.dumps(metadata(ep, a.privacy)).encode(),
        {**auth, "Content-Type": "application/json; charset=UTF-8",
         "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    loc = init.headers["Location"]
    with open(video, "rb") as f:
        res = json.load(call(loc, f.read(), {**auth, "Content-Type": "video/mp4"}, "PUT"))
    vid = res["id"]
    status = res.get("status", {}).get("privacyStatus")
    print(f"uploaded {tag}: https://youtu.be/{vid} (privacy: {status})")

    thumb_ok = False
    if os.path.exists(thumb):
        req = urllib.request.Request(
            f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
            open(thumb, "rb").read(), {**auth, "Content-Type": "image/png"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=120)
            thumb_ok = True
            print("thumbnail set")
        except urllib.error.HTTPError as e:
            print(f"warning: thumbnail not set (HTTP {e.code}): {e.read().decode(errors='replace')[:300]}")

    log[tag] = {"id": vid, "privacy": status, "thumbnail": thumb_ok}
    json.dump(log, open(LOG, "w"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
