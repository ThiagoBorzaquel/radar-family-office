#!/usr/bin/env python3
"""Coleta dados públicos (Yahoo Finance chart, Banco Central SGS, Google News RSS) -> data/data.json."""
import json, urllib.request, urllib.parse as up, xml.etree.ElementTree as ET, email.utils, datetime as dt
from concurrent.futures import ThreadPoolExecutor
UA = {"User-Agent": "Mozilla/5.0 (compatible; RadarFO/1.0)"}
def get(u): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20).read()

QUOTES = [("^GSPC","S&P 500","Referências"),("^BVSP","Ibovespa","Referências"),("BRL=X","Dólar (USD/BRL)","Referências"),
 ("^TNX","Treasury 10Y (%)","Referências"),("GC=F","Ouro","Referências"),("BTC-USD","Bitcoin","Referências"),
 ("ACWI","Ações globais (ACWI)","ETFs de alocação"),("AGG","Renda fixa EUA (AGG)","ETFs de alocação"),
 ("VNQ","Imobiliário EUA (VNQ)","ETFs de alocação"),("GLD","Ouro (GLD)","ETFs de alocação"),
 ("BOVA11.SA","Ibovespa (BOVA11)","ETFs de alocação"),("IVVB11.SA","S&P 500 em R$ (IVVB11)","ETFs de alocação")]
def quote(q):
    sym, name, group = q
    try:
        r = json.loads(get("https://query1.finance.yahoo.com/v8/finance/chart/"+up.quote(sym)+"?range=1d&interval=15m"))["chart"]["result"][0]
        m = r["meta"]; p = m["regularMarketPrice"]; prev = m.get("chartPreviousClose") or m.get("previousClose")
        cl = [round(c,4) for c in r["indicators"]["quote"][0]["close"] if c is not None]
        return dict(sym=sym, name=name, group=group, price=p, pct=((p/prev-1)*100) if prev else None, spark=cl[-40:])
    except Exception as e: print("erro", sym, e)

BCB = [(432,"Selic meta (% a.a.)"),(4389,"CDI (% a.a.)"),(13522,"IPCA 12 meses (%)"),(1,"Dólar PTAX venda (R$)")]
def bcb(s):
    try:
        d = json.loads(get(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{s[0]}/dados/ultimos/1?formato=json"))[0]
        return dict(name=s[1], value=float(d["valor"]), date=d["data"])
    except Exception as e: print("erro bcb", s, e)

def gn(q, lang):
    h = {"pt":("pt-BR","BR","BR:pt-419"),"en":("en-US","US","US:en")}[lang]
    return f"https://news.google.com/rss/search?q={up.quote_plus(q+' when:14d')}&hl={h[0]}&gl={h[1]}&ceid={h[2]}"
# (url, tópico, região)
FEEDS = [
 (gn('"family office" OR "multi family office" OR "family offices"',"pt"),"brasil","brasil"),
 (gn('"family office" Brasil OR gestão patrimonial OR wealth management',"pt"),"brasil","brasil"),
 (gn('holding familiar OR planejamento sucessório OR sucessão patrimonial OR herança',"pt"),"sucessao","brasil"),
 (gn('offshore OR "Lei 14.754" OR trust OR tributação de investimentos no exterior',"pt"),"offshore","brasil"),
 (gn('fundos exclusivos OR "private equity" OR "alocação" family office',"pt"),"investimentos","brasil"),
 (gn('"family office" OR "family offices"',"en"),"global","global"),
 (gn('"family office" estate planning OR succession OR governance',"en"),"sucessao","global"),
 (gn('"family office" tax OR offshore OR trust OR regulation',"en"),"offshore","global"),
 (gn('"family offices" investing OR "private equity" OR "private credit" OR allocation',"en"),"investimentos","global"),
 (gn('family office philanthropy OR "impact investing" OR "next generation"',"en"),"filantropia","global"),
]
def feed(f):
    url, topic, region = f; out = []
    try:
        for it in ET.fromstring(get(url)).iter("item"):
            t = (it.findtext("title") or "").strip(); l = (it.findtext("link") or "").strip()
            try: d = email.utils.parsedate_to_datetime(it.findtext("pubDate")).astimezone(dt.timezone.utc)
            except Exception: continue
            s = (it.findtext("source") or "Google News").strip()
            if s and t.endswith(" - "+s): t = t[:-len(s)-3]
            if t and l: out.append(dict(title=t, url=l, source=s, topic=topic, region=region, ts=d.isoformat()))
    except Exception as e:
        print("erro feed", topic, e)
        return out[:30], False
    return out[:30], True

def collect_data():
    with ThreadPoolExecutor(12) as ex:
        quotes = [q for q in ex.map(quote, QUOTES) if q]
        macro = [m for m in ex.map(bcb, BCB) if m]
        news, seen = [], {}
        feed_results = list(ex.map(feed, FEEDS))
        for lst, _ in feed_results:
            for n in lst:
                k = n["title"].lower()[:60]
                if k in seen:
                    seen[k]["tags"] = sorted(set(seen[k]["tags"]+[n["topic"]]))
                    continue
                n["tags"] = sorted({n["topic"], n["region"]})
                seen[k] = n
                news.append(n)
    news.sort(key=lambda n: n["ts"], reverse=True)
    updated = dt.datetime.now(dt.timezone.utc).isoformat()
    successful_feeds = sum(1 for _, succeeded in feed_results if succeeded)

    def source_status(items, expected):
        return "ok" if items == expected else "partial" if items else "offline"

    return dict(updated=updated, quotes=quotes, macro=macro, news=news[:200], sources={
        "yahoo_finance": {"status": source_status(len(quotes), len(QUOTES)), "items": len(quotes),
                          "expected": len(QUOTES), "updated": updated},
        "bcb_sgs": {"status": source_status(len(macro), len(BCB)), "items": len(macro),
                    "expected": len(BCB), "updated": updated},
        "google_news_rss": {"status": source_status(successful_feeds, len(FEEDS)), "items": len(news),
                            "expected": len(FEEDS), "updated": updated},
    })

def main():
    data = collect_data()
    with open("data/data.json", "w", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, separators=(",",":"))
    print(len(data["quotes"]), "cotações,", len(data["news"]), "notícias")

if __name__ == "__main__":
    main()
