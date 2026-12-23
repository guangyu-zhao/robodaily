"""访问统计：解析 Nginx 访问日志 -> data/stats.db，并生成后台统计页 data/admin/index.html。

daily 是 Nginx 直接发的静态站，没有后端，所以不在请求时记录，而是定时解析日志（日志按天轮转，
每次读 robodaily.access.log 和 .log.1，按整行哈希去重，所以重复运行、日志轮转都不会重复计数）。
只记页面打开（首页、每期页面、周刊、搜索页、关于页），不记图片等资源。口径与 RoboFig 后台一致：
  - 排除爬虫、脚本和无头浏览器（BOT_UA）；独立访客按 IP 计；按北京时间分天。
  - 来源：链接里的 ?ref=xxx 优先，其次按 Referer 的域名归类。
  - IP 地理位置：DB-IP Lite 本地数据库（与 RoboFig 共用，不把访客 IP 发给第三方）。

用法：python -m robodaily stats            （crontab 每小时一次）
后台：https://daily.leanrobo.com/admin/  （Nginx Basic Auth，账号与 RoboFig 后台相同）
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .common import DATA

DB_PATH = DATA / "stats.db"
ADMIN = DATA / "admin" / "index.html"
LOGS = [Path("/var/log/nginx/robodaily.access.log.1"), Path("/var/log/nginx/robodaily.access.log")]
GEO_PATH = Path(os.environ.get("ROBODAILY_GEOIP", "/home/ubuntu/research/robofig/data/geoip/dbip-city-lite.mmdb"))
OWN_HOST = "daily.leanrobo.com"
TZ_OFFSET = 8 * 3600
SELF_IPS = {"127.0.0.1", "::1", "129.80.0.35"}  # 本机（自测请求）不计入
BOT_UA = ("bot", "spider", "crawl", "headless", "python", "curl", "wget", "go-http", "scan", "preview")
PAGE_RE = re.compile(r"^/(index\.html|about\.html|search\.html|(\d{4}-\d\d-\d\d|weekly/\d{4}-W\d\d)/(index\.html)?)?$")
LINE_RE = re.compile(r'^(\S+) \S+ \S+ \[([^\]]+)\] "(\S+) (\S+) [^"]*" (\d{3}) \S+ "([^"]*)" "([^"]*)"')

# 来源渠道（与 RoboFig 相同）
REF_HOSTS = [("x", ("t.co", "x.com", "twitter.com")), ("xhs", ("xiaohongshu.com", "xhslink.com")),
             ("wechat", ("weixin.qq.com", "wx.qq.com")), ("zhihu", ("zhihu.com",)), ("github", ("github.com",)),
             ("reddit", ("reddit.com",)), ("hn", ("news.ycombinator.com",)), ("linkedin", ("linkedin.com", "lnkd.in")),
             ("bsky", ("bsky.app",)), ("bilibili", ("bilibili.com", "b23.tv")), ("weibo", ("weibo.com", "weibo.cn")),
             ("robofig", ("fig.leanrobo.com",)),
             ("google", ("google.",)), ("bing", ("bing.com",)), ("baidu", ("baidu.com",)), ("duckduckgo", ("duckduckgo.com",))]


def source(ref_param: str, referer: str) -> str:
    r = (ref_param or "").strip().lower()
    if re.fullmatch(r"[a-z0-9_.-]{1,30}", r):
        return r
    host = (urlsplit(referer).hostname or "").lower() if referer and referer != "-" else ""
    if not host:
        return "direct"
    if host == OWN_HOST:
        return "internal"
    for name, pats in REF_HOSTS:
        if any(host == p or host.endswith("." + p) or (p.endswith(".") and (host.startswith(p) or ("." + p) in host))
               for p in pats):
            return name
    return host[:40]


class Geo:
    def __init__(self):
        self.db, self.cache = None, {}
        if GEO_PATH.exists():
            import maxminddb
            self.db = maxminddb.open_database(str(GEO_PATH))

    def __call__(self, ip: str) -> tuple[str, str, str]:
        if ip not in self.cache:
            d = {}
            if self.db:
                try:
                    d = self.db.get(ip) or {}
                except ValueError:
                    d = {}
            nm = lambda x: ((x or {}).get("names") or {}).get("zh-CN") or ((x or {}).get("names") or {}).get("en") or ""  # noqa: E731
            self.cache[ip] = (nm(d.get("country")), nm((d.get("subdivisions") or [{}])[0]), nm(d.get("city")))
        return self.cache[ip]


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS visits(k TEXT PRIMARY KEY, ts REAL, ip TEXT, country TEXT, region TEXT, city TEXT,
                                          path TEXT, ua TEXT, src TEXT);
        CREATE INDEX IF NOT EXISTS visits_ts ON visits(ts);
    """)
    return c


def ingest(c: sqlite3.Connection) -> int:
    geo, n = Geo(), 0
    for f in LOGS:
        if not f.exists():
            continue
        with open(f, errors="replace") as fh:
            for line in fh:
                m = LINE_RE.match(line)
                if not m:
                    continue
                ip, t, method, uri, status, ref, ua = m.groups()
                if method != "GET" or status not in ("200", "304") or ip in SELF_IPS:
                    continue
                u = urlsplit(uri)
                if not PAGE_RE.match(u.path):
                    continue
                ts = datetime.strptime(t, "%d/%b/%Y:%H:%M:%S %z").timestamp()
                src = source((parse_qs(u.query).get("ref") or [""])[0], ref)
                k = hashlib.sha1(line.encode()).hexdigest()
                n += c.execute("INSERT OR IGNORE INTO visits VALUES (?,?,?,?,?,?,?,?,?)",
                               (k, ts, ip, *geo(ip), u.path[:200], ua[:300], src[:40])).rowcount
    c.commit()
    return n


def _human() -> tuple[str, list]:
    return " AND ".join("lower(coalesce(ua,'')) NOT LIKE ?" for _ in BOT_UA), [f"%{w}%" for w in BOT_UA]


def daily(c, days: int = 90) -> list[tuple]:
    """[(day, 独立访客, 新访客, 中国访客, 打开次数)]，连续日期（无访问补 0）。"""
    hw, args = _human()
    off = TZ_OFFSET
    rows = {r[0]: r for r in c.execute(f"""
        WITH h AS (SELECT ip, country, date(ts + {off}, 'unixepoch') AS d FROM visits WHERE {hw}),
             first AS (SELECT ip, MIN(d) AS d0 FROM h GROUP BY ip)
        SELECT h.d, COUNT(DISTINCT h.ip), COUNT(DISTINCT CASE WHEN first.d0 = h.d THEN h.ip END),
               COUNT(DISTINCT CASE WHEN h.country IN ('中国','China') THEN h.ip END), COUNT(*)
        FROM h JOIN first USING(ip) WHERE h.d > date('now', '{off} seconds', '-{days} days')
        GROUP BY h.d ORDER BY h.d""", args)}
    today = datetime.fromtimestamp(time.time() + off, timezone.utc).date()
    start = max(min([date.fromisoformat(d) for d in rows] + [today]), today - timedelta(days=days - 1))
    out, d = [], start
    while d <= today:
        out.append(rows.get(d.isoformat(), (d.isoformat(), 0, 0, 0, 0)))
        d += timedelta(days=1)
    return out


def sources(c, days: int = 30) -> list[tuple]:
    hw, args = _human()
    t0, t7 = time.time() - days * 86400, time.time() - 7 * 86400
    return c.execute(f"""
        WITH h AS (SELECT ts, ip, coalesce(nullif(src, ''), 'unknown') AS s FROM visits WHERE {hw}),
             first AS (SELECT ip, s FROM h WHERE ts = (SELECT MIN(ts) FROM h h2 WHERE h2.ip = h.ip))
        SELECT h.s, (SELECT COUNT(DISTINCT ip) FROM first f WHERE f.s = h.s AND f.ip IN
                       (SELECT ip FROM h WHERE ts > {t0} GROUP BY ip HAVING MIN(ts) > {t0})),
               COUNT(DISTINCT h.ip), COUNT(DISTINCT CASE WHEN h.ts > {t7} THEN h.ip END), COUNT(*)
        FROM h WHERE h.ts > {t0} AND h.s != 'internal' GROUP BY h.s ORDER BY 2 DESC, 3 DESC""", args).fetchall()


def report(c) -> str:
    e, hw, args = html.escape, *_human()
    q = lambda sql: c.execute(sql, args).fetchall()  # noqa: E731
    views, ips = q(f"SELECT COUNT(*), COUNT(DISTINCT ip) FROM visits WHERE {hw}")[0]
    bots = c.execute("SELECT COUNT(*) FROM visits").fetchone()[0] - views
    dd = daily(c)
    avg = lambda n: round(sum(r[1] for r in dd[-n:]) / max(1, min(n, len(dd))), 1)  # noqa: E731

    def ts(t):
        iso = datetime.fromtimestamp(t, timezone.utc).isoformat()
        return f'<time datetime="{iso}">{iso[:16]}Z</time>'

    loc = lambda *p: e(" · ".join(x for x in p if x) or "未知")  # noqa: E731
    rows_d = "".join(f"<tr><td>{d}</td><td>{u}</td><td>{nw}</td><td>{cn}</td><td>{pv}</td></tr>" for d, u, nw, cn, pv in reversed(dd))
    rows_src = "".join(f"<tr><td>{e(s)}</td><td>{nw}</td><td>{u}</td><td>{u7}</td><td>{pv}</td></tr>" for s, nw, u, u7, pv in sources(c))
    rows_page = "".join(f"<tr><td>{e(p)}</td><td>{u}</td><td>{pv}</td></tr>" for p, u, pv in q(
        f"SELECT CASE WHEN path IN ('/', '/index.html') THEN '首页（最新一期）' ELSE replace(path, 'index.html', '') END AS p, "
        f"COUNT(DISTINCT ip), COUNT(*) FROM visits WHERE {hw} GROUP BY p ORDER BY 2 DESC LIMIT 60"))
    rows_c = "".join(f"<tr><td>{loc(co)}</td><td>{n}</td><td>{v}</td></tr>" for co, n, v in q(
        f"SELECT country, COUNT(DISTINCT ip), COUNT(*) FROM visits WHERE {hw} GROUP BY country ORDER BY 2 DESC"))
    rows_city = "".join(f"<tr><td>{loc(co, r, ci)}</td><td>{n}</td><td>{v}</td></tr>" for co, r, ci, n, v in q(
        f"SELECT country, region, city, COUNT(DISTINCT ip), COUNT(*) FROM visits WHERE {hw} "
        f"GROUP BY country, region, city ORDER BY 4 DESC LIMIT 50"))
    rows_ip = "".join(
        f"<tr><td>{e(ip)}</td><td>{loc(co, r, ci)}</td><td>{n}</td><td>{ts(t0)}</td><td>{ts(t1)}</td><td class=ua>{e((ua or '')[:90])}</td></tr>"
        for ip, co, r, ci, n, t0, t1, ua in c.execute(
            "SELECT ip, country, region, city, COUNT(*), MIN(ts), MAX(ts), MAX(ua) FROM visits GROUP BY ip ORDER BY MAX(ts) DESC LIMIT 200"))
    now = datetime.now(timezone.utc).isoformat()
    return f"""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8"><meta name="robots" content="noindex">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>RoboDaily · 访客统计</title><style>{CSS}</style></head><body>
<h1>RoboDaily · 访客统计</h1>
<p><small>更新于 <time datetime="{now}">{now[:16]}Z</time>（每小时从 Nginx 日志更新一次）</small></p>
<div class="kpi"><div><b>{views}</b>页面打开次数</div><div><b>{ips}</b>独立 IP</div><div><b>{bots}</b>已排除的爬虫 / 脚本请求</div></div>
<h2>每日独立访客</h2>
<div class="kpi"><div><b>{dd[-1][1]}</b>今日独立访客</div><div><b>{avg(7)}</b>近 7 天日均</div>
<div><b>{avg(30)}</b>近 30 天日均</div><div><b>{max(r[1] for r in dd)}</b>单日最高</div></div>
<div class="chart" style="margin-top:12px"><div class="legend"><span><i style="background:#2f5bd3"></i>回访访客</span><span><i style="background:#9db3ec"></i>新访客（首次出现）</span></div>
<svg id="dchart" role="img" aria-label="每日独立访客柱状图"></svg><div id="tip"></div></div>
<p><small>按北京时间分天；已排除爬虫、脚本和无头浏览器；独立访客按 IP 计。最近 90 天。</small></p>
<details><summary>查看每日数据表</summary><table><tr><th>日期</th><th>独立访客</th><th>新访客</th><th>中国访客</th><th>打开次数</th></tr>{rows_d}</table></details>
<h2>来源渠道（近 30 天）</h2><table><tr><th>来源</th><th>带来的新访客</th><th>独立访客</th><th>近 7 天独立访客</th><th>打开次数</th></tr>{rows_src}</table>
<p><small>发到各平台的链接请带上 <code>?ref=渠道名</code>，例如 <code>https://daily.leanrobo.com/?ref=xhs</code>、<code>?ref=wechat</code>、<code>?ref=x</code>（微信、小红书 App 内打开通常不带来源信息）。
没带 ref 时按来源网站域名归类；direct = 直接输入网址或 App 内打开；robofig = 从 RoboFig 点过来。已排除爬虫和站内跳转。</small></p>
<h2>按页面</h2><table><tr><th>页面</th><th>独立访客</th><th>打开次数</th></tr>{rows_page}</table>
<h2>按国家 / 地区</h2><table><tr><th>国家 / 地区</th><th>独立 IP</th><th>打开次数</th></tr>{rows_c}</table>
<h2>按城市（前 50）</h2><table><tr><th>城市</th><th>独立 IP</th><th>打开次数</th></tr>{rows_city}</table>
<h2>最近访客（前 200 个 IP，含爬虫）</h2><table><tr><th>IP</th><th>位置</th><th>打开次数</th><th>首次</th><th>最近</th><th>浏览器</th></tr>{rows_ip}</table>
<p><small>时间已换算为你的本地时区。IP 地理位置来自 <a href="https://db-ip.com">IP Geolocation by DB-IP</a>（本地数据库，城市级仅供参考）。</small></p>
<script>const DAILY={json.dumps(dd)};{JS}
document.querySelectorAll('time').forEach(t=>t.textContent=new Date(t.getAttribute('datetime')).toLocaleString())</script>
</body></html>"""


def run() -> None:
    c = connect()
    n = ingest(c)
    ADMIN.parent.mkdir(parents=True, exist_ok=True)
    tmp = ADMIN.with_suffix(".tmp")
    tmp.write_text(report(c))
    tmp.replace(ADMIN)
    print(f"[stats] +{n} page views -> {ADMIN}", flush=True)


# ---- 以下样式和柱状图脚本与 RoboFig 后台相同 ----
CSS = '\nbody{font:14px/1.5 -apple-system,"PingFang SC",sans-serif;margin:24px;background:#f6f6f4;color:#1c1c1c}\ntable{border-collapse:collapse;background:#fff;margin:8px 0 24px}td,th{border:1px solid #e3e3de;padding:4px 8px;text-align:left;vertical-align:top}\nth{background:#eef1f8}.kpi{display:flex;gap:12px}.kpi div{background:#fff;border:1px solid #e3e3de;padding:8px 14px;border-radius:6px}\n.kpi b{display:block;font-size:22px}.kpi{flex-wrap:wrap}\n.chart{position:relative;background:#fff;border:1px solid #e3e3de;border-radius:6px;padding:12px 12px 4px;max-width:960px}\n.chart svg{display:block;width:100%;height:auto;overflow:visible}.chart text{font-size:11px;fill:#6b6b6b}\n.chart .grid{stroke:#eceae4}.chart .bar{fill:#2f5bd3}.chart .bar.new{fill:#9db3ec}.chart .hit{fill:transparent}\n.chart .hit:hover+.hl,.chart .hl.on{fill:rgba(47,91,211,.08)}\n#tip{position:absolute;pointer-events:none;background:#1c1c1c;color:#fff;font-size:12px;padding:6px 9px;border-radius:6px;display:none;white-space:nowrap}\n.legend{display:flex;gap:14px;font-size:12px;color:#555;margin:2px 0 6px}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}\ndetails{margin:6px 0 24px}img{width:160px}.ua{color:#777;font-size:12px;max-width:360px}small{color:#777}\n'
JS = '\n(function(){\n  const svg=document.getElementById(\'dchart\'),tip=document.getElementById(\'tip\'),N=DAILY.length;\n  const W=900,H=240,L=34,R=8,T=8,B=24,pw=W-L-R,ph=H-T-B,SLOTS=Math.max(N,30),PAD=SLOTS-N;\n  svg.setAttribute(\'viewBox\',`0 0 ${W} ${H}`);\n  const mx=Math.max(1,...DAILY.map(r=>r[1]));\n  const step=Math.max(1,Math.ceil(mx/4/Math.pow(10,Math.floor(Math.log10(mx/4||1))))*Math.pow(10,Math.floor(Math.log10(mx/4||1))));\n  const top=Math.ceil(mx/step)*step,y=v=>T+ph-v/top*ph,bw=pw/SLOTS,gap=Math.min(2,bw*.2);\n  let o=\'\';\n  for(let v=0;v<=top;v+=step)o+=`<line class="grid" x1="${L}" x2="${W-R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L-6}" y="${y(v)+4}" text-anchor="end">${v}</text>`;\n  const every=Math.ceil(N/8);\n  DAILY.forEach((r,i)=>{\n    const [d,u,nw]=r,x=L+(i+PAD)*bw,w=Math.max(1,bw-gap),old=u-nw,rr=Math.min(4,w/2);\n    o+=`<rect class="hit" data-i="${i}" x="${x}" y="${T}" width="${bw}" height="${ph}"/><rect class="hl" x="${x}" y="${T}" width="${bw}" height="${ph}" fill="transparent" pointer-events="none"/>`;\n    if(old>0)o+=`<rect class="bar" x="${x+gap/2}" y="${y(old)}" width="${w}" height="${ph-(y(old)-T)}" pointer-events="none" ${nw?\'\':`rx="${rr}"`}/>`;\n    if(nw>0){const y0=y(u),h=y(old)-y0-(old>0?2:0);o+=`<rect class="bar new" x="${x+gap/2}" y="${y0}" width="${w}" height="${Math.max(0,h)}" rx="${rr}" pointer-events="none"/>`}\n    if(i%every===0||i===N-1)o+=`<text x="${x+bw/2}" y="${H-6}" text-anchor="middle">${d.slice(5)}</text>`;\n  });\n  o+=`<line x1="${L}" x2="${W-R}" y1="${y(0)}" y2="${y(0)}" stroke="#bdbab2"/>`;\n  svg.innerHTML=o;\n  svg.addEventListener(\'mousemove\',e=>{\n    const t=e.target.closest(\'.hit\');if(!t){tip.style.display=\'none\';return}\n    const [d,u,nw,cn,pv]=DAILY[+t.dataset.i],box=svg.parentNode.getBoundingClientRect();\n    tip.innerHTML=`<b>${d}</b><br>独立访客 ${u}（新 ${nw}）<br>中国 ${cn} · 打开 ${pv} 次`;\n    tip.style.display=\'block\';\n    let lx=e.clientX-box.left+12;if(lx+tip.offsetWidth>box.width)lx-=tip.offsetWidth+24;\n    tip.style.left=lx+\'px\';tip.style.top=(e.clientY-box.top-10)+\'px\';\n  });\n  svg.addEventListener(\'mouseleave\',()=>tip.style.display=\'none\');\n})();\ndocument.querySelectorAll(\'time\').forEach(t=>t.textContent=new Date(t.getAttribute(\'datetime\')).toLocaleString())'
