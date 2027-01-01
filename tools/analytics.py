"""YouTube Analytics (sadece okuma): video başına izlenme süresi ve izleyicinin videoda kaldığı oran.
    python tools/analytics.py [VIDEO_ID ...]      # boşsa: tüm bölümler + son 8 Short
Gecikme: Analytics verisi 1-2 gün geriden gelir."""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from googleapiclient.discovery import build  # noqa: E402


def mmss(s):
    s = int(round(s)); return f'{s // 60}:{s % 60:02d}'


def main():
    hist = json.loads((Path(__file__).resolve().parent.parent / 'history.json').read_text())
    vids = {v['id']: v for v in hist['videos'] if v.get('privacy') == 'public'}
    ids = sys.argv[1:] or ([k for k, v in vids.items() if v.get('kind') == 'episode']
                           + [k for k, v in vids.items() if v.get('kind', 'short') == 'short'][-8:])
    import os
    from google.oauth2.credentials import Credentials
    creds = Credentials(None, refresh_token=os.environ['YT_REFRESH_TOKEN'], client_id=os.environ['YT_CLIENT_ID'],
                        client_secret=os.environ['YT_CLIENT_SECRET'], token_uri='https://oauth2.googleapis.com/token')
    ya = build('youtubeAnalytics', 'v2', credentials=creds, cache_discovery=False)
    end = date.today().isoformat(); start = (date.today() - timedelta(days=90)).isoformat()
    if ids == ['geo']:                                  # kanal: ülke dağılımı + yaş/cinsiyet (son 90 gün)
        r = ya.reports().query(ids='channel==MINE', startDate=start, endDate=end, dimensions='country',
                               metrics='views,estimatedMinutesWatched', sort='-views', maxResults=15).execute()
        tot = sum(row[1] for row in r.get('rows', [])) or 1
        print('ülke  izlenme   pay   izl.saat')
        for c, v, m in r.get('rows', []): print(f'{c:4} {int(v):>8}  {100 * v / tot:4.1f}%  {m / 60:8.1f}')
        r = ya.reports().query(ids='channel==MINE', startDate=start, endDate=end, dimensions='ageGroup,gender',
                               metrics='viewerPercentage', sort='-viewerPercentage').execute()
        for a, g, p in r.get('rows', [])[:8]: print(f'{a:10} {g:7} %{p:.1f}')
        return
    if ids == ['daily']:                                # kanal: günlük izlenme / izlenme süresi / abone + içerik türü
        r = ya.reports().query(ids='channel==MINE', startDate=(date.today() - timedelta(days=14)).isoformat(), endDate=end,
                               dimensions='day', metrics='views,estimatedMinutesWatched,subscribersGained', sort='day').execute()
        print('gün          izlenme   izl.saat  +abone')
        for d, v, m, sg in r.get('rows', []): print(f'{d}  {int(v):>8}  {m / 60:>8.1f}  {int(sg):>6}')
        r = ya.reports().query(ids='channel==MINE', startDate=start, endDate=end, dimensions='creatorContentType',
                               metrics='views,estimatedMinutesWatched').execute()
        for t, v, m in r.get('rows', []): print(f'tür {t}: {int(v)} izlenme, {m / 60:.1f} saat')
        return
    if ids == ['hook']:                                 # son 90 Short: kalan (engagedViews/views) + izlenen % + ilk saniyelerde elde tutma
        S = [v for v in hist['videos'] if v.get('kind', 'short') == 'short' and v.get('privacy') == 'public'][-90:]
        R = {}
        for k in range(0, len(S), 45):
            r = ya.reports().query(ids='channel==MINE', startDate=start, endDate=end, dimensions='video', maxResults=200, sort='-views',
                                   filters='video==' + ','.join(v['id'] for v in S[k:k + 45]), metrics='views,engagedViews,averageViewPercentage,averageViewDuration').execute()
            R.update({x[0]: x[1:] for x in r.get('rows', [])})
        for v in S:
            if v['id'] not in R: continue
            vw, en, pc, du = R[v['id']]; c = []
            if vw >= 300:
                try: c = ya.reports().query(ids='channel==MINE', startDate=start, endDate=end, filters=f"video=={v['id']}", dimensions='elapsedVideoTimeRatio', metrics='audienceWatchRatio').execute().get('rows') or []
                except Exception as e: print('elde tutma okunamadı', str(e)[:80])
            print('HOOK', json.dumps(dict(id=v['id'], date=v['date'], t=v['title'], f=v.get('format'), film=v.get('film'), ser=v.get('series'), ep=v.get('ep'), gags=(v.get('gags') or [])[:2], v=vw, e=en, p=pc, d=du, c=[round(x[1], 2) for x in c[::4]]), ensure_ascii=False))
        return
    print(f'{"video":<12} {"izlenme":>8} {"ort. süre":>9} {"izlenen %":>9}  saat   başlık')
    for vid in ids:
        r = ya.reports().query(ids='channel==MINE', startDate=start, endDate=end, filters=f'video=={vid}',
                               metrics='views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage').execute()
        row = (r.get('rows') or [[0, 0, 0, 0]])[0]
        v = vids.get(vid, {})
        print(f'{vid:<12} {int(row[0]):>8} {mmss(row[2]):>9} {row[3]:>8.0f}% {row[1] / 60:>6.1f}  {v.get("title", "")[:50]}')
        if v.get('kind') == 'episode':
            rr = ya.reports().query(ids='channel==MINE', startDate=start, endDate=end, filters=f'video=={vid}',
                                    dimensions='elapsedVideoTimeRatio', metrics='audienceWatchRatio').execute()
            pts = rr.get('rows') or []
            if pts:
                print('   elde tutma: ' + '  '.join(f'%{int(p[0] * 100)}→{p[1] * 100:.0f}' for p in pts[::10]))


if __name__ == '__main__':
    main()
