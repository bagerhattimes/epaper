import os, re, json, html, base64, pathlib, urllib.request, requests
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

FEED = "https://www.bagerhattimes.com/feeds/posts/default?alt=json&max-results=10"
HERE = pathlib.Path(__file__).parent
STATE = HERE / "posted.json"

def latest():
    with urllib.request.urlopen(FEED, timeout=60) as r:
        entries = json.load(r)["feed"].get("entry", [])
    for e in reversed(entries):
        body = (e.get("content") or e.get("summary") or {}).get("$t", "")
        m = re.search(r'<img[^>]+src="([^"]+)"', body)
        img = re.sub(r"/(s\d+[^/]*|w\d+-h\d+[^/]*)/", "/s1600/", m.group(1)) if m else ""
        link = next(l["href"] for l in e["link"] if l["rel"] == "alternate")
        yield {"id": e["id"]["$t"], "title": e["title"]["$t"], "img": img, "link": link}

SENSITIVE = ("ধর্ষণ", "যৌন", "শ্লীলতাহানি", "আত্মহত্যা")

def uri(src):
    if isinstance(src, pathlib.Path):
        return "data:image/jpeg;base64," + base64.b64encode(src.read_bytes()).decode()
    return html.escape(src)

def card(title, img, out):
    d = datetime.now(timezone(timedelta(hours=6)))
    months = "জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর".split()
    date = f"{d.day} {months[d.month-1]} {d.year}".translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))
    sensitive = any(w in title for w in SENSITIVE)
    if sensitive:                       # সংবেদনশীল খবরে ছবি ও বিজ্ঞাপন যাবে না
        img = ""
    w = title.split()
    cut = next((i + 1 for i, x in enumerate(w) if x[-1] in ",:ঃ"), len(w) // 2)
    head = f"<em>{html.escape(' '.join(w[:cut]))}</em> {html.escape(' '.join(w[cut:]))}"
    ad = HERE / "ad.jpg"
    adh = f'<img class="ad" src="{uri(ad)}">' if ad.exists() and not sensitive else ""
    photo = f'<div class="ph" style="background-image:url(\'{uri(img)}\')"></div>' if img else ""
    page_html = f"""<meta charset="utf-8"><style>
*{{box-sizing:border-box}}
body{{margin:0;width:1080px;height:1350px;display:flex;flex-direction:column;font-family:'Noto Sans Bengali',sans-serif;background:linear-gradient(160deg,#06493e,#011c18)}}
.head{{height:330px;flex:none;padding:0 40px;display:flex;align-items:center;justify-content:center;text-align:center;color:#fff}}
h1{{margin:0;font-size:76px;font-weight:900;line-height:1.35;color:#fff;-webkit-text-stroke:1.2px currentColor;word-spacing:6px;text-wrap:balance;text-shadow:0 5px 8px #000c}} em{{font-style:normal;color:#ffee00}}
.box{{flex:1;min-height:0;position:relative;margin:0 34px;border:7px solid #fff;border-radius:22px;background:#0b4a40;box-shadow:0 14px 34px #0009}}
.ph{{position:absolute;inset:0;border-radius:15px;background-size:cover;background-position:center 25%}}
.date{{position:absolute;left:28px;top:-28px;z-index:1;background:#d60f0f;color:#fff;font-size:32px;font-weight:700;padding:6px 28px;border-radius:40px;border:4px solid #fff}}
.more{{position:absolute;right:28px;bottom:-30px;background:#ffdc4a;color:#10211e;font-size:32px;font-weight:800;padding:8px 30px;border-radius:40px;border:4px solid #fff}}
.foot{{height:190px;flex:none;margin-top:46px;background:#fff;display:flex;align-items:center;justify-content:space-between;padding:0 34px;border-top:8px solid #d60f0f}}
.foot img{{height:170px}} .url{{font:800 36px sans-serif;color:#111}}
.ad{{width:100%;display:block;flex:none}}
</style><div class="head"><h1>{head}</h1></div>
<div class="box">{photo}<div class="date">{date}</div><div class="more">বিস্তারিত কমেন্টে ▼</div></div>
<div class="foot"><span class="url">www.bagerhattimes.com</span><img src="{uri(HERE / 'logo.jpg')}"></div>{adh}"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=1.5)
        pg.set_content(page_html, wait_until="networkidle")
        pg.evaluate("""()=>{const h=document.querySelector('h1');let s=76;
          while(h.offsetHeight>240&&s>30)h.style.fontSize=(--s)+'px'}""")
        pg.screenshot(path=str(out))
        b.close()

def main():
    page, token = os.environ["FB_PAGE_ID"], os.environ["FB_TOKEN"]
    posts = list(latest())
    if not STATE.exists():      # প্রথমবার পুরনো খবর পোস্ট হবে না
        STATE.write_text(json.dumps([a["id"] for a in posts]))
        return
    done = json.loads(STATE.read_text())
    for a in [a for a in posts if a["id"] not in done][:3]:
        out = HERE / "card.png"
        card(a["title"], a["img"], out)
        with out.open("rb") as f:
            r = requests.post(f"https://graph.facebook.com/{page}/photos",
                data={"caption": a["title"], "access_token": token}, files={"source": f}, timeout=120)
        if not r.ok:
            raise SystemExit(r.text)
        done.append(a["id"])
        STATE.write_text(json.dumps(done[-200:]))
        c = requests.post(f"https://graph.facebook.com/{r.json()['post_id']}/comments",
            data={"message": "বিস্তারিত: " + a["link"], "access_token": token}, timeout=60)
        if not c.ok:
            print("কমেন্ট হয়নি:", c.text)

if __name__ == "__main__":
    main()
