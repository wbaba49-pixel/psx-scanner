"""
PSX Technical Scanner - poore Pakistan Stock Exchange se top 3 stocks chunta hai.
Chalane ka tareeqa:
    pip install requests pandas numpy
    python psx_scanner.py
Sirf taleemi/madadgar tool hai. Profit ki guarantee nahi.
"""
import time
import requests
import pandas as pd

CAPITAL = 500000        # kul raqam (Rs)
TOP_N = 3               # kitne stocks chunne hain
RISK_PCT = 0.015        # har trade me kul raqam ka 1.5% risk
MIN_AVG_VOL = 100000    # kam volume wale stocks chhor do (liquidity)
MIN_PRICE = 10          # penny stocks chhor do
H = {"User-Agent": "Mozilla/5.0"}
BASE = "https://dps.psx.com.pk"


def send_telegram(text):
    """Telegram par alert bhejta hai (agar token set ho)."""
    import os
    token = os.environ.get("TG_TOKEN")
    chat_id = os.environ.get("TG_CHAT_ID")
    if not token or not chat_id:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat_id, "text": text}, timeout=30)
    except Exception as e:
        print("Telegram error:", e)


def write_page(rows, note=""):
    """docs/index.html banata hai - iPhone par app ki tarah khulta hai."""
    import os, datetime
    os.makedirs("docs", exist_ok=True)
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=5)
    cards = ""
    for r in rows:
        tag = "Strong signal" if r["strong"] else "Kamzor signal (sirf nazar rakhein)"
        cards += (f'<div class="c"><h2>{r["symbol"]}</h2><p class="s">{tag}</p>'
                  f'<p class="s">Score {r["score"]} | RSI {r["rsi"]:.0f} | Volume x{r["vol"]:.1f}</p>'
                  f'<table><tr><td>Entry</td><td>{r["price"]:.2f}</td></tr>'
                  f'<tr><td>Stop-loss</td><td class="r">{r["stop"]:.2f}</td></tr>'
                  f'<tr><td>Target</td><td class="g">{r["target"]:.2f}</td></tr>'
                  f'<tr><td>Shares</td><td>{r["shares"]}</td></tr>'
                  f'<tr><td>Raqam</td><td>Rs {r["amount"]:,.0f}</td></tr></table></div>')
    if not rows:
        cards = f'<div class="c"><p>{note}</p></div>'
    elif note:
        cards += f'<p class="m">{note}</p>'
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="apple-mobile-web-app-capable" content="yes">
<title>PSX Top 3</title><style>
body{{font-family:-apple-system,system-ui,sans-serif;background:#0f1318;color:#eef1f5;margin:0;padding:14px;max-width:520px;margin-inline:auto}}
h1{{font-size:20px}} .c{{background:#1a2028;border-radius:14px;padding:14px;margin:12px 0}}
h2{{margin:0;font-size:22px;color:#2fbf82}} .s,.m{{color:#98a2b3;font-size:13px}}
table{{width:100%;margin-top:8px}} td{{padding:5px 0;border-top:1px solid #2c3540}}
td+td{{text-align:right;font-weight:600}} .r{{color:#ff7a6b}} .g{{color:#2fbf82}}
</style></head><body><h1>PSX Top 3 (Technical)</h1>
<p class="m">Aakhri update: {now:%d-%m-%Y %H:%M} PKT</p>{cards}
<p class="m">Sirf technical signal hain, financial advice nahi. Nuksan ho sakta hai.</p>
</body></html>"""
    with open("docs/index.html", "w", encoding="utf-8") as f:
        f.write(page)


FALLBACK = ["OGDC", "PPL", "HUBC", "LUCK", "ENGRO", "HBL", "UBL", "MCB", "MEBL",
            "FFC", "EFERT", "PSO", "SYS", "TRG", "MARI", "POL", "DGKC", "MLCF",
            "FCCL", "CHCC", "BAHL", "NBP", "ABL", "AKBL", "FABL", "BAFL", "SNGP",
            "SSGC", "NESTLE", "PAEL", "NCPL", "ATRL", "NRL", "PIOC", "KOHC",
            "ISL", "INIL", "GATM", "LOTCHEM", "AICL", "EPCL", "DAWH", "HCAR",
            "INDU", "PSMC", "AGP", "SEARL", "GHNI", "TGL", "KEL"]


def get_symbols():
    """PSX market-watch page se saare symbols nikalta hai."""
    import re
    try:
        r = requests.get(f"{BASE}/market-watch", headers=H, timeout=30)
        r.raise_for_status()
        found = sorted(set(re.findall(r"/company/([A-Za-z0-9\-]+)", r.text)))
        if len(found) >= 50:
            return [s.upper() for s in found]
        print(f"Market-watch se sirf {len(found)} symbols mile, fallback list use ho rahi hai.")
    except Exception as e:
        print("Market-watch error:", e, "- fallback list use ho rahi hai.")
    return FALLBACK


def get_eod(sym):
    r = requests.get(f"{BASE}/timeseries/eod/{sym}", headers=H, timeout=30)
    r.raise_for_status()
    data = r.json()["data"]  # [timestamp, close, volume, open]
    df = pd.DataFrame(data, columns=["ts", "close", "volume", "open"])
    return df.sort_values("ts").reset_index(drop=True)


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def analyze(df):
    if len(df) < 60:
        return None
    c, v = df["close"], df["volume"]
    price = c.iloc[-1]
    if price < MIN_PRICE or v.tail(20).mean() < MIN_AVG_VOL:
        return None

    sma20, sma50 = c.rolling(20).mean(), c.rolling(50).mean()
    ema12, ema26 = c.ewm(span=12).mean(), c.ewm(span=26).mean()
    macd = ema12 - ema26
    sig = macd.ewm(span=9).mean()
    hist = macd - sig
    r = rsi(c).iloc[-1]
    atr = c.diff().abs().rolling(14).mean().iloc[-1]  # volatility ka andaza
    vol_ratio = v.iloc[-1] / v.tail(20).mean()

    score = 0
    score += 2 if price > sma50.iloc[-1] else 0
    score += 1 if price > sma20.iloc[-1] else 0
    score += 1 if sma20.iloc[-1] > sma50.iloc[-1] else 0
    score += 2 if macd.iloc[-1] > sig.iloc[-1] and hist.iloc[-1] > hist.iloc[-2] else 0
    score += 1 if 50 <= r <= 68 else 0
    score -= 2 if r > 75 else 0           # overbought
    score += 1 if vol_ratio > 1.5 else 0  # volume tasdeeq

    stop = price - 2 * atr
    if stop <= 0 or stop >= price:
        return None
    target = price + 2 * (price - stop)   # 1:2 risk-reward
    return dict(price=price, score=score, rsi=r, vol_ratio=vol_ratio,
                stop=stop, target=target)


def main():
    symbols = get_symbols()
    print(f"{len(symbols)} symbols scan ho rahe hain...")
    results = []
    fetched = failed = 0
    last_err = ""
    for i, s in enumerate(symbols, 1):
        try:
            res = analyze(get_eod(s))
            fetched += 1
            if res:
                res["symbol"] = s
                results.append(res)
        except Exception as e:
            failed += 1
            last_err = f"{s}: {e}"
        if i % 50 == 0:
            print(f"  {i}/{len(symbols)} done")
        time.sleep(0.15)  # server par bojh na parey

    results.sort(key=lambda x: (x["score"], x["vol_ratio"]), reverse=True)
    picks = results[:TOP_N]
    stats = (f"{len(symbols)} symbols scan hue, {fetched} ka data mila, "
             f"{len(results)} liquidity filter se guzre, {failed} me error.")
    print(stats)
    if last_err:
        print("Aakhri error:", last_err)

    if not picks:
        msg = ("Koi stock analyze nahi ho saka. " + stats +
               (" Aakhri error: " + last_err if last_err else ""))
        print(msg)
        write_page([], msg)
        send_telegram("PSX Scanner: " + msg)
        return

    per_stock = CAPITAL / len(picks)
    risk_amt = CAPITAL * RISK_PCT
    lines = [f"PSX Top {len(picks)} picks (max Rs {per_stock:,.0f} har ek)\n"]
    rows = []
    for p in picks:
        shares = int(min(risk_amt / (p["price"] - p["stop"]), per_stock / p["price"]))
        rows.append(dict(symbol=p["symbol"], score=p["score"], rsi=p["rsi"],
                         strong=p["score"] >= 5,
                         vol=p["vol_ratio"], price=p["price"], stop=p["stop"],
                         target=p["target"], shares=shares,
                         amount=shares * p["price"]))
        lines.append(f"{p['symbol']} [{'STRONG' if p['score'] >= 5 else 'kamzor'}]  score={p['score']}  RSI={p['rsi']:.0f}  "
                     f"vol x{p['vol_ratio']:.1f}\n"
                     f"Entry ~{p['price']:.2f} | Stop {p['stop']:.2f} | "
                     f"Target {p['target']:.2f}\n"
                     f"Shares {shares} (Rs {shares * p['price']:,.0f})\n")
    lines.append("Sirf technical signal hain. Khabrein bhi dekhein.")
    msg = "\n".join(lines)
    print("\n" + msg)
    write_page(rows, stats)
    send_telegram(msg)


if __name__ == "__main__":
    main()
