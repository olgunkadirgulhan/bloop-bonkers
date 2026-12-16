"""Dizi testi sonucu (2026-12-16..30): dizi bölümleri ↔ aynı günlerin eski format Short'ları.
72 saatini doldurmuş videolar; medyan izlenme + (Analytics izni varsa) video başına abone ve izlenme oranı.
Karar kuralı: dizi medyanı ≥1,5x → tamamen diziye geç; değilse yeni format dene."""
import json, os, statistics as st, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import series, upload  # noqa: E402

now = datetime.now(timezone.utc)
at = lambda v: datetime.strptime(v['date'], '%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
vids = json.loads((ROOT / 'history.json').read_text())['videos']
t0 = min((at(v) for v in vids if v.get('series')), default=None)
if not t0: sys.exit('henüz dizi bölümü yok')
end = datetime.strptime(series.END, '%Y-%m-%d').replace(tzinfo=timezone.utc) + timedelta(days=1)
vs = [v for v in vids if v.get('kind', 'short') == 'short' and t0.date() <= at(v).date() and at(v) < end and now - at(v) >= timedelta(hours=72)]
if not vs: sys.exit('72 saatini dolduran video yok')
views, extra = {}, {}
for i in range(0, len(vs), 50):
    for it in upload.client().videos().list(part='statistics', id=','.join(v['id'] for v in vs[i:i + 50])).execute()['items']:
        views[it['id']] = int(it['statistics'].get('viewCount', 0))
try:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    c = Credentials(None, refresh_token=os.environ['YT_REFRESH_TOKEN'], client_id=os.environ['YT_CLIENT_ID'],
                    client_secret=os.environ['YT_CLIENT_SECRET'], token_uri='https://oauth2.googleapis.com/token')
    r = build('youtubeAnalytics', 'v2', credentials=c, cache_discovery=False).reports().query(
        ids='channel==MINE', startDate=t0.strftime('%Y-%m-%d'), endDate=now.strftime('%Y-%m-%d'), dimensions='video',
        filters='video==' + ','.join(v['id'] for v in vs), metrics='views,subscribersGained,averageViewPercentage',
        sort='-views', maxResults=200).execute()
    extra = {x[0]: x[1:] for x in r.get('rows', [])}
except Exception as e:
    print('Analytics okunamadı (abone/izlenme oranı yok):', str(e)[:160])
med = {}
for name, g in (('dizi', [v for v in vs if v.get('series')]), ('eski', [v for v in vs if not v.get('series')])):
    g = [v for v in g if v['id'] in views]
    if not g: print(name, 'video yok'); continue
    med[name] = st.median(views[v['id']] for v in g); tot = sum(views[v['id']] for v in g)
    line = f"{name}: {len(g)} video | medyan {med[name]:.0f} | toplam {tot}"
    x = [extra[v['id']] for v in g if v['id'] in extra]
    if x: line += f" | abone {sum(a[1] for a in x):.0f} ({1000 * sum(a[1] for a in x) / max(1, sum(a[0] for a in x)):.2f}/1000 izl.) | izlenme oranı medyan %{st.median(a[2] for a in x):.0f}"
    print(line)
if len(med) == 2: print(f"ORAN dizi/eski: {med['dizi'] / max(1, med['eski']):.2f}x (hedef ≥1.5x)")
for v in vs:
    if v.get('series'): print(f"  {v['date']} {v['series']} ep{v['ep']}: {views.get(v['id'], 'yok')}  {v['title']}")
