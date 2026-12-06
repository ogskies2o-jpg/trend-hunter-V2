import requests
import time
import os
import re
import threading
import xml.etree.ElementTree as ET
from datetime import datetime

# ===== PUT YOUR KEYS HERE =====
# If you use Railway, put these in Variables
# If you run on laptop, paste them here
TELEGRAM_TOKEN = os.getenv(
    "TELEGRAM_TOKEN",
    "PASTE_YOUR_BOTFATHER_TOKEN_HERE"
)
CHAT_ID = os.getenv(
    "CHAT_ID",
    "PASTE_YOUR_CHAT_ID_HERE"
)
# ==============================

CHECK_MINUTES = 45
MIN_SCORE = 80
DEX_DELAY = 20
seen = set()

WORDS = [
 "meme", "viral", "trump", "elon", "musk",
 "gta", "avengers", "doomsday", "cat",
 "dog", "shiba", "turtle", "funny", "crazy",
 "fight", "arrest", "dead", "died", "ai",
 "nvidia", "jensen", "bitcoin", "btc",
 "christmas", "iron man", "marvel", "kanye",
 "mrbeast", "kai cenat", "wizkid", "davido",
 "burna", "war", "bomb", "shooting",
 "crime", "police", "ufo", "alien", "nasa",
 "space", "ronaldo", "messi", "boxing",
 "lucia", "huss", "lagos", "abuja", "afcon"
]

DEATH = [
 "fake", "hoax", "debunked", "scam", "rug pull",
 "not dead", "still alive"
]

def send(msg):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print("Missing TOKEN")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        requests.post(url, json={
            "chat_id": CHAT_ID,
            "text": msg,
            "parse_mode": "Markdown",
            "disable_web_page_preview": True
        }, timeout=15)
    except Exception as e:
        print(f"Telegram error: {e}")

def clean(t):
    t = re.sub(r'[^a-zA-Z0-9 ]', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip().lower()
    return t[:80]

def score(title, heat):
    low = title.lower()
    s = 45
    for w in WORDS:
        if w in low:
            s += 12
    if any(w in low for w in
           ["breaking", "just", "now", "live"]):
        s += 10
    s += heat
    if len(title) > 120:
        s -= 10
    return min(99, max(0, int(s)))

def is_death(title):
    low = " " + title.lower() + " "
    low = low.replace(",", " ").replace(".", " ")
    for w in DEATH:
        if " " + w + " " in low:
            return True
    return False

def tickers(title):
    low = title.lower()
    # 1. If Bitcoin is in title, always suggest BTC first
    if "bitcoin" in low or "btc" in low:
        return ["BTC", "BITCOIN"]
    if "ethereum" in low or "eth" in low:
        return ["ETH", "ETHEREUM"]
    if "solana" in low or "sol" in low:
        return ["SOL", "SOLANA"]
    if "doge" in low:
        return ["DOGE"]
    # 2. Otherwise, pick from WORDS list
    found = []
    for w in WORDS:
        if w in low and len(w) > 2:
            found.append(w.upper())
        if len(found) >= 3:
            break
    if found:
        return found
    # 3. Fallback to old way
    words = re.findall(r'[A-Za-z]+', title)
    words = [w.upper() for w in words if len(w) > 2][:2]
    return words
def check_dex(ticker):
    try:
        url = "https://api.dexscreener.com/latest/dex/search?q=" + ticker
        r = requests.get(url, timeout=15)
        if r.status_code != 200:
            return None
        pairs = r.json().get("pairs", [])
        if not pairs:
            return None
        pairs = sorted(
            pairs,
            key=lambda x: float(
                x.get("liquidity", {}).get("usd", 0) or 0
            ),
            reverse=True
        )
        sol = [p for p in pairs
               if p.get("chainId") == "solana"]
        best = sol[0] if sol else pairs[0]
        mc = best.get("fdv", 0) or best.get("marketCap", 0) or 0
        liq = best.get("liquidity", {}).get("usd", 0) or 0
        chg = best.get("priceChange", {}).get("h1", 0) or 0
        return {
            "name": best.get("baseToken", {}).get("name", ticker),
            "symbol": best.get("baseToken", {}).get("symbol", ticker),
            "chain": best.get("chainId", "unknown"),
            "mc": int(float(mc)),
            "liq": int(float(liq)),
            "chg": float(chg),
            "url": best.get("url", "")
        }
    except Exception as e:
        print(f"Dex error {ticker}: {e}")
        return None

def dex_later(title):
    time.sleep(DEX_DELAY * 60)
    cands = tickers(title)
    found = None
    for t in cands:
        res = check_dex(t)
        if res and res["liq"] > 1000:
            found = res
            break
        time.sleep(1)
    if found:
        if found["mc"] < 100000 and found["liq"] > 5000:
            verdict = "🔥 EARLY + HAS MOTION - Check NOW"
        elif found["mc"] < 500000:
            verdict = "👀 HAS MOTION - Still early-ish"
        else:
            verdict = "⚠️ ALREADY PUMPED - Be careful"
        msg = "🔎 DEX CHECK - 20 mins later\n\n"
        msg += f"**Trend:** {title[:70]}\n"
        msg += f"**Coin:** {found['name']} (${found['symbol']})\n"
        msg += f"**Chain:** {found['chain']}\n"
        msg += f"**MC:** ${found['mc']:,}\n"
        msg += f"**Liquidity:** ${found['liq']:,}\n"
        msg += f"**1h Change:** {found['chg']}%\n"
        msg += f"**Verdict:** {verdict}\n"
        msg += f"**Link:** {found['url']}\n"
        msg += f"**Action:** Search Axiom: {found['symbol']}"
        send(msg)
    else:
        msg = "🔎 DEX CHECK - 20 mins later\n\n"
        msg += f"**Trend:** {title[:70]}\n"
        msg += "**Coin Found:** None yet\n"
        msg += "**Action:** No coin yet. You are STILL EARLY.\n"
        msg += f"Watch Axiom for: {', '.join(cands)}"
        send(msg)

def parse_rss(url):
    items = []
    try:
        h = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=h, timeout=15)
        root = ET.fromstring(r.content)
        for item in root.findall(".//item")[:15]:
            t = item.find("title")
            l = item.find("link")
            if t is not None and t.text:
                link = l.text.strip() if l is not None and l.text else "https://google.com"
                items.append({"title": t.text.strip(), "link": link})
    except Exception as e:
        print(f"RSS error {url}: {e}")
    return items

def get_google():
    out = []
    for geo, label in [("US", "USA"), ("NG", "Nigeria")]:
        url = f"https://trends.google.com/trends/trendingsearches/daily/rss?geo={geo}"
        for it in parse_rss(url):
            out.append({"title": it["title"], "source": f"Google {label}", "cat": "Search", "link": it["link"], "heat": 15})
    return out

def get_reddit():
    out = []
    subs = ["popular", "memes", "CryptoCurrency", "popculturechat", "news", "worldnews", "Unexpected", "Nigeria"]
    h = {"User-Agent": "TrendHunterV2/1.0"}
    for sub in subs:
        try:
            url = f"https://www.reddit.com/r/{sub}/top.json?limit=10&t=hour"
            r = requests.get(url, headers=h, timeout=15)
            if r.status_code != 200:
                continue
            for ch in r.json()["data"]["children"]:
                d = ch["data"]
                com = d.get("num_comments", 0)
                if com < 300:
                    continue
                heat = 20 if com > 2000 else 10
                out.append({"title": d.get("title", ""), "source": f"Reddit r/{sub}", "cat": "Meme / Social", "link": "https://reddit.com" + d.get("permalink", ""), "heat": heat})
        except Exception as e:
            print(f"Reddit error {sub}: {e}")
    return out

def get_news():
    out = []
    feeds = [
        ("https://feeds.bbci.co.uk/news/world/rss.xml", "BBC World"),
        ("https://www.reuters.com/rssFeed/worldNews", "Reuters World"),
        ("https://feeds.finance.yahoo.com/rss/2.0/headline?s=BTC-USD&region=US&lang=en-US", "Bitcoin"),
        ("https://feeds.finance.yahoo.com/rss/2.0/headline?s=%5EGSPC&region=US&lang=en-US", "Stocks"),
        ("https://www.youtube.com/feeds/videos.xml?chart=mostPopular&regionCode=US", "YouTube US"),
        ("https://www.youtube.com/feeds/videos.xml?chart=mostPopular&regionCode=NG", "YouTube Nigeria"),
    ]
    for url, label in feeds:
        for it in parse_rss(url):
            out.append({"title": it["title"], "source": label, "cat": "News / Video", "link": it["link"], "heat": 8})
    return out

def format_alert(t):
    if t.get("is_death"):
        return f"📉 TREND DYING\n\n**Name:** {t['title'][:80]}\n**Update:** {t['title']}\n**Source:** {t['source']}\n**Action:** DO NOT ENTER. Narrative collapsing.\n**Link:** {t['link']}"
    else:
        return f"🔥 NEW TREND - Score {t['score']}/100\n\n**Name:** {t['title'][:80]}\n**Narrative:** {t['narrative']}\n**Linked to:** {t['source']} / {t['cat']}\n**Action:** Search Axiom for: {t['sug']}\n**Dex Check:** I will auto-check Dex in 20 mins\n**Link:** {t['link']}"

def check_all():
    print(f"Checking at {datetime.now()}")
    all_t = []
    all_t += get_google()
    all_t += get_reddit()
    all_t += get_news()
    print(f"Found {len(all_t)} raw trends")
    for t in all_t:
        title = t["title"]
        key = clean(title)
        if key in seen:
            continue
        if len(title) < 10:
            continue
        s = score(title, t["heat"])
        if is_death(title):
            obj = {"title": title, "source": t["source"], "cat": t["cat"], "link": t["link"], "score": s, "is_death": True, "narrative": "Collapsing", "sug": "DO NOT BUY"}
            send(format_alert(obj))
            seen.add(key)
            continue
        if s >= MIN_SCORE:
            cands = tickers(title)
            sug = ", ".join(cands) if cands else "CHECK AXIOM"
            obj = {"title": title, "source": t["source"], "cat": t["cat"], "link": t["link"], "score": s, "is_death": False, "narrative": f"Exploding on {t['source']} right now.", "sug": sug}
            send(format_alert(obj))
            seen.add(key)
            th = threading.Thread(target=dex_later, args=(title,), daemon=True)
            th.start()
            time.sleep(1)
    if len(seen) > 500:
        seen.clear()

def main():
    send("✅ TREND HUNTER V2 FINAL ONLINE\nHigh Score Only (80+)\nSources: Google + Reddit + News + YouTube + Finance\nDex Auto-Check: ON (20 mins later)")
    while True:
        try:
            check_all()
        except Exception as e:
            print(f"Loop error: {e}")
        print(f"Sleeping {CHECK_MINUTES} mins...")
        time.sleep(CHECK_MINUTES * 60)

if __name__ == "__main__":
    main()
