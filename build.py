#!/usr/bin/env python3
"""Generátor webu Dinohraje.cz.

Stáhne RSS kanálu Dino Hraje, doplní nová videa do data/videos.json
(RSS drží jen posledních 15 videí, proto se seznam ukládá) a vytvoří
statický web do složky site/.

Spuštění: python3 build.py   (výstup: site/, na stdout changed=true|false)
"""
import html
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
DATA = os.path.join(ROOT, "data", "videos.json")
SITE = os.path.join(ROOT, "site")
CHANNEL_ID = CONFIG["channel_id"]
FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "m": "http://search.yahoo.com/mrss/",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}
UA = {"User-Agent": "Mozilla/5.0 (dinohraje.cz site builder)", "Accept-Language": "cs"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def kind_of(video_id):
    """'short' když youtube.com/shorts/ID vrátí 200, 'video' při přesměrování."""
    opener = urllib.request.build_opener(NoRedirect)
    headers = {"User-Agent": "curl/8.7.1", "Cookie": "SOCS=CAI"}  # SOCS: přeskočí souhlas s cookies
    req = urllib.request.Request(f"https://www.youtube.com/shorts/{video_id}", headers=headers, method="HEAD")
    try:
        with opener.open(req, timeout=20) as r:
            return "short" if r.status == 200 else None
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location", "") or ""
        return "video" if e.code in (301, 302, 303, 307, 308) and "/watch" in loc else None
    except Exception:
        return None


def load_videos():
    if os.path.exists(DATA):
        return json.load(open(DATA, encoding="utf-8"))
    return []


def update_videos(videos):
    by_id = {v["id"]: v for v in videos}
    try:
        root = ET.fromstring(fetch(FEED))
    except Exception as e:  # síť nedostupná: postavit web ze stávajících dat
        print(f"RSS nedostupné: {e}", file=sys.stderr)
        return videos
    for e in root.findall("a:entry", NS):
        vid = e.find("yt:videoId", NS).text
        g = e.find("m:group", NS)
        item = by_id.get(vid, {"id": vid})
        item["title"] = e.find("a:title", NS).text or ""
        item["published"] = e.find("a:published", NS).text
        item["description"] = (g.find("m:description", NS).text or "") if g is not None else ""
        if not item.get("kind"):
            k = kind_of(vid)
            if k:
                item["kind"] = k
        by_id[vid] = item
    out = sorted(by_id.values(), key=lambda v: v["published"], reverse=True)
    return out


URL_RE = re.compile(r"(https?://[^\s<]+)")
TS_RE = re.compile(r"(?m)^(\d{1,2}(?::\d{2}){1,2})\b")


def fmt_desc(text, vid):
    t = html.escape(text.strip())
    t = URL_RE.sub(lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener">{m.group(1)}</a>', t)

    def ts(m):
        parts = [int(p) for p in m.group(1).split(":")]
        sec = 0
        for p in parts:
            sec = sec * 60 + p
        return f'<a href="https://www.youtube.com/watch?v={vid}&amp;t={sec}s" target="_blank" rel="noopener">{m.group(1)}</a>'

    t = TS_RE.sub(ts, t)
    return t.replace("\n", "<br>")


def fmt_date(iso):
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f"{d.day}. {d.month}. {d.year}"


def clean_title(t):
    return re.sub(r"\s*#\w+", "", t).strip()


def player(v, vertical=False):
    vid = v["id"]
    title = html.escape(clean_title(v["title"]))
    cls = "player vertical" if vertical else "player"
    return (
        f'<button class="{cls}" data-id="{vid}" aria-label="Přehrát: {title}">'
        + (f'<img src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg" alt="" loading="lazy">' if vertical else
           f'<img src="https://i.ytimg.com/vi/{vid}/maxresdefault.jpg" alt="" loading="lazy" '
           f'onerror="this.onerror=null;this.src=\'https://i.ytimg.com/vi/{vid}/hqdefault.jpg\'">')
        + f'<span class="play" aria-hidden="true"></span></button>'
    )


def render(videos):
    longs = [v for v in videos if v.get("kind") != "short"]
    shorts = [v for v in videos if v.get("kind") == "short"]
    yt = CONFIG["youtube_url"]
    sub = yt + "?sub_confirmation=1"

    rows = []
    for i, v in enumerate(longs):
        desc = v.get("description", "")
        rows.append(f"""
      <article class="video{' featured' if i == 0 else ''}" id="v-{v['id']}">
        <div class="media">{player(v)}</div>
        <div class="text">
          {'<span class="badge">Nejnovější video</span>' if i == 0 else ''}
          <h3>{html.escape(clean_title(v['title']))}</h3>
          <p class="date">{fmt_date(v['published'])}</p>
          {f'<div class="desc">{fmt_desc(desc, v["id"])}</div><button class="more" hidden>Zobrazit celý popis</button>' if desc.strip() else ''}
          <a class="ytlink" href="https://www.youtube.com/watch?v={v['id']}" target="_blank" rel="noopener">Pustit na YouTube ↗</a>
        </div>
      </article>""")

    cards = []
    for v in shorts:
        cards.append(f"""
        <article class="short">
          {player(v, vertical=True)}
          <h3>{html.escape(clean_title(v['title']))}</h3>
        </article>""")

    ga = CONFIG.get("ga_id", "").strip()
    ga_block = ""
    if ga:
        ga_block = f"""<script>
window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}
gtag('consent','default',{{analytics_storage:localStorage.getItem('dh_consent')==='yes'?'granted':'denied',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'}});
gtag('js',new Date());gtag('config','{ga}');
</script>
<script async src="https://www.googletagmanager.com/gtag/js?id={ga}"></script>"""

    now = datetime.now(timezone.utc)
    page = TEMPLATE
    repl = {
        "{{GA}}": ga_block,
        "{{YT}}": yt,
        "{{SUB}}": sub,
        "{{SITE_URL}}": CONFIG["site_url"],
        "{{VIDEOS}}": "".join(rows) or "<p>Videa se načítají…</p>",
        "{{SHORTS}}": "".join(cards),
        "{{SHORTS_SECTION}}": "" if shorts else "hidden",
        "{{YEAR}}": str(now.year),
        "{{COUNT}}": str(len(longs)),
    }
    for k, val in repl.items():
        page = page.replace(k, val)
    return page


TEMPLATE = open(os.path.join(ROOT, "template.html"), encoding="utf-8").read()


def main():
    old = load_videos()
    videos = update_videos(old)
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    changed = json.dumps(old, sort_keys=True) != json.dumps(videos, sort_keys=True)
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(videos, f, ensure_ascii=False, indent=1)
    if os.path.exists(SITE):
        shutil.rmtree(SITE)
    shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(SITE, "assets"))
    with open(os.path.join(SITE, "index.html"), "w", encoding="utf-8") as f:
        f.write(render(videos))
    with open(os.path.join(SITE, "CNAME"), "w") as f:
        f.write(CONFIG["domain"] + "\n")
    with open(os.path.join(SITE, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {CONFIG['site_url']}/sitemap.xml\n")
    with open(os.path.join(SITE, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                f"<url><loc>{CONFIG['site_url']}/</loc></url></urlset>\n")
    print(f"changed={'true' if changed else 'false'}")
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a") as f:
            f.write(f"changed={'true' if changed else 'false'}\n")


if __name__ == "__main__":
    main()
