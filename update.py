import json, math, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

SP = ZoneInfo("America/Sao_Paulo")
itens = {}

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def br(n, d=2):
    return f"{n:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")

def pct(n):
    return f"{n:+.2f}%".replace(".", ",")

def put(k, valor="indisponível", var="", ref=""):
    itens[k] = {"valor": valor, "variacao": var, "ref": ref}

def yahoo(sym, interval="1d", rng="5d"):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval={interval}&range={rng}"
    return get(u)["chart"]["result"][0]

def quote(k, sym, fmt):
    try:
        r = yahoo(sym)
        m = r["meta"]
        off = m.get("gmtoffset", 0)
        p = m["regularMarketPrice"]
        day = lambda t: (t + off) // 86400
        today = day(m["regularMarketTime"])
        cl = r["indicators"]["quote"][0]["close"]
        prev = [c for t, c in zip(r["timestamp"], cl) if c is not None and day(t) < today]
        var = pct((p / prev[-1] - 1) * 100) if prev else ""
        ref = datetime.fromtimestamp(m["regularMarketTime"], SP).strftime("%d/%m %H:%M")
        put(k, fmt(p), var, ref)
    except Exception as e:
        print("erro", k, e)
        put(k)

def cme():
    try:
        r = yahoo("6L=F", "1m", "5d")
        now = datetime.now(SP)
        end = now.replace(hour=8, minute=0, second=0, microsecond=0)
        if end > now:
            end -= timedelta(days=1)
        while end.weekday() >= 5:
            end -= timedelta(days=1)
        start = end - timedelta(hours=11)
        q = r["indicators"]["quote"][0]
        hs, ls = [], []
        for t, h, l in zip(r["timestamp"], q["high"], q["low"]):
            d = datetime.fromtimestamp(t, SP)
            if start <= d < end and h is not None and l is not None:
                hs.append(h); ls.append(l)
        p = r["meta"]["regularMarketPrice"]
        put("cme", f"R$ {br(1/p, 4)}", "", f"6L: US$ {br(p, 4)}")
        if hs:
            hi, lo = max(hs), min(ls)
            ref = f"{start:%d/%m 21h} a {end:%d/%m 08h}"
            put("cmemax", f"R$ {br(1/lo, 4)}", "", f"6L mín US$ {br(lo, 4)} · {ref}")
            put("cmemin", f"R$ {br(1/hi, 4)}", "", f"6L máx US$ {br(hi, 4)} · {ref}")
        else:
            put("cmemax"); put("cmemin")
    except Exception as e:
        print("erro cme", e)
        for k in ("cme", "cmemax", "cmemin"):
            put(k)

def sgs(code, n=1):
    return get(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados/ultimos/{n}?formato=json")

def serie(k, code, fmt):
    try:
        d = sgs(code)[-1]
        put(k, fmt(float(d["valor"])), "", d["data"])
    except Exception as e:
        print("erro", k, e)
        put(k)

def ipca_ano():
    try:
        d = sgs(433, 12)
        ano = d[-1]["data"][-4:]
        f = math.prod(1 + float(x["valor"]) / 100 for x in d if x["data"][-4:] == ano)
        put("ipcaa", f"{br((f - 1) * 100)}%", "", "até " + d[-1]["data"][3:])
    except Exception as e:
        print("erro ipcaa", e)
        put("ipcaa")

def focus(k, ind, ano, fmt):
    try:
        flt = f"Indicador eq '{ind}' and DataReferencia eq '{ano}' and baseCalculo eq 0"
        u = ("https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais"
             "?$top=1&$format=json&$select=Data,Mediana&$orderby=" + urllib.parse.quote("Data desc")
             + "&$filter=" + urllib.parse.quote(flt))
        d = get(u)["value"][0]
        put(k, fmt(d["Mediana"]), "", "Focus de " + d["Data"])
    except Exception as e:
        print("erro", k, e)
        put(k)

pc = lambda v: f"{br(v)}%"
for k, s, f in [("ibov", "^BVSP", lambda p: f"{br(p, 0)} pts"),
                ("usd", "USDBRL=X", lambda p: f"R$ {br(p, 4)}"),
                ("eur", "EURBRL=X", lambda p: f"R$ {br(p, 4)}"),
                ("sp500", "^GSPC", lambda p: br(p)),
                ("nasdaq", "^IXIC", lambda p: br(p)),
                ("dow", "^DJI", lambda p: br(p)),
                ("ouro", "GC=F", lambda p: f"US$ {br(p)}"),
                ("brent", "BZ=F", lambda p: f"US$ {br(p)}"),
                ("btc", "BTC-USD", lambda p: f"US$ {br(p, 0)}")]:
    quote(k, s, f)
cme()
serie("selic", 432, lambda v: f"{br(v)}% a.a.")
serie("selicef", 1178, lambda v: f"{br(v)}% a.a.")
serie("cdi", 4389, lambda v: f"{br(v)}% a.a.")
serie("cdid", 12, lambda v: f"{br(v, 4)}% ao dia")
serie("ipcam", 433, pc)
serie("ipca", 13522, pc)
ipca_ano()
a = datetime.now(SP).year
for k, ind, ano, f in [("focusipca26", "IPCA", a, pc), ("focusipca27", "IPCA", a + 1, pc),
                       ("focusselic26", "Selic", a, pc), ("focusselic27", "Selic", a + 1, pc),
                       ("focuscambio26", "Câmbio", a, lambda v: f"R$ {br(v)}"),
                       ("focuscambio27", "Câmbio", a + 1, lambda v: f"R$ {br(v)}"),
                       ("focuspib26", "PIB Total", a, pc), ("focuspib27", "PIB Total", a + 1, pc)]:
    focus(k, ind, ano, f)

with open("data.json", "w", encoding="utf-8") as fh:
    json.dump({"atualizado": datetime.now(timezone.utc).isoformat(), "itens": itens}, fh, ensure_ascii=False, indent=1)
