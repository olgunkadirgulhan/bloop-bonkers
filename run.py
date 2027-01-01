"""Bir Short üret ve yükle: plan seç (format/karakter/gag tekrar etmez) -> render -> YouTube -> history.json.

  python run.py --no-upload        # sadece output/<id>/video.mp4
"""
import json
import os
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bloop  # noqa: E402
import films  # noqa: E402
import series  # noqa: E402

HISTORY = HERE / 'history.json'
PLAYLISTS = HERE / 'playlists.json'

TITLES = {
    # 2026-12-12: '{c}: Normal vs Psycho' (isim önde) son 30g medyan ~2K, isimsiz 4.2-5.6K → çıkarıldı
    'psycho': ['Normal vs Psychopath 😂 {g}', 'NORMAL vs PSYCHO: {g} Edition 🤪', 'Normal People vs Psychopaths ({g}) 💀'],
    # 2026-10-12 YouTube arama önerileri: "normal vs psychopath food / eating" (yemek durumlarında kullanılır)
    'psycho_food': ['Normal vs Psychopath: Food Edition 🍕 {g}', 'Normal vs Psychopath Eating {g} 😂',
                    'How Psychopaths Eat {g} 💀 Normal vs Psychopath'],
    'level': ['Level 1 vs Level 100: {g} 🔥', '{g}: Level 1 vs Level 100 😂', 'Level 1 vs Level 100 ({g}) 💀',
              '{c}: Level 1 vs Level 100 ({g}) 🔥', 'LEVEL 1 vs LEVEL 100: {g} Edition 💀'],
    'expect': ['Expectation vs Reality: {g} 😭', '{g}: Expectation vs Reality 💀', 'Expectation vs Reality ({g}) 😂'],
    'boss': ['Boss Watching vs Boss NOT Watching 😂 {g}', 'When the Boss Isn\'t Watching... ({g}) 💀', 'Boss Watching vs Not Watching: {g} 👀'],
    'public': ['In Public vs At Home 😂 {g}', 'Me in Public vs Me at Home ({g}) 🤪', 'In Public vs At Home: {g} 💀'],
    'clock': ['Me at 8 AM vs Me at 3 AM 😂 {g}', '8 AM Me vs 3 AM Me ({g}) 💀', 'Me at 8 AM vs 3 AM: {g} 🌙'],
}
# 2026-11-30 yeni formatlar
TITLES['payday'] = ['Before Payday vs After Payday 💸 {g}', 'Me Before vs After Payday ({g}) 😂', '{c}: Before vs After Payday 💸 ({g})']
TITLES['monday'] = ['Monday Me vs Friday Me 😂 {g}', 'Me on Monday vs Me on Friday ({g}) 💀', '{c}: Monday vs Friday 😂 ({g})']
TITLES['diet'] = ['Day 1 of My Diet vs Day 3 😂 {g}', 'Diet Day 1 vs Diet Day 3 ({g}) 💀', '{c} Tries a Diet: Day 1 vs Day 3 🍩 ({g})']
TITLES['sleepy'] = ['8 Hours of Sleep vs 2 Hours of Sleep 😴 {g}', 'Me After 8 Hours vs 2 Hours of Sleep ({g}) 💀',
                    '{c}: Well Rested vs No Sleep 😂 ({g})']
FOOD = {'cookie', 'icecream', 'ketchup', 'cake', 'soda', 'coffee', 'popcorn', 'sandwich', 'pizza', 'chips', 'lemon', 'donut',
        'spaghetti', 'hotsauce', 'pancake', 'cereal', 'egg', 'watermelon', 'banana', 'toast', 'hotdog', 'boba', 'candybowl'}
# tek ekran "bir günü" formatı (bloop.render_day): son 3 Short'ta yoksa seçilir → ~4 videoda 1
TITLES['see'] = ['What They See vs What I See 😂 {g}', 'What Others See vs What I See ({g}) 💀',
                 '{c}: What They See vs What I See 🤪 ({g})', 'What They See vs Reality 😂 {g}']
TITLES['day'] = ["{c}'s Worst Day Ever 😂 ({g})", 'A Totally Normal Day for {c}... 💀 ({g})', '{c} vs Everyday Life 😂 {g}',
                 'POV: You Are {c} for a Day 🤪 ({g})', "{c}'s Chaotic Day: {g} 💀"]
TAGS = {'payday': 'payday', 'monday': 'mondayvsfriday', 'diet': 'diet', 'sleepy': 'nosleep', 'day': 'dayinthelife', 'see': 'whattheyseevswhatisee', 'psycho': 'normalvspsycho', 'level': 'level1vslevel100', 'expect': 'expectationvsreality',
        'boss': 'bosswatching', 'public': 'inpublicvsathome', 'clock': '3am'}


def load():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else {'videos': []}


# Kanal verisi yokken başlangıç ağırlıkları: 'psycho' ilk gün viral oldu (31 bin izlenme)
PRIOR = {'psycho': 9.0, 'see': 4.0, 'clock': 4.0}   # 2026-11-14: clock (8 AM vs 3 AM) 3.1K → çeşitlilik slotunda öne   # 2026-10-10: psycho 18K-100K, diğer formatlar 1.7-5K izlenme


_VIEWS, _GCOUNT = {}, {}   # 2026-11-30: son 200 Short'un izlenmesi + durum başına video sayısı


def performance(hist):
    """Kendi videolarımızın izlenmeleri (en az 20 saatlik olanlar) → format ve gag başına ortalama.
    YouTube'a erişilemezse boş döner; seçim o zaman PRIOR ile yapılır."""
    try:
        import upload
        if not upload.configured():
            return {}, {}
        now = datetime.now(timezone.utc)
        old = [v for v in hist['videos'][-200:] if v.get('kind', 'short') == 'short' and v.get('format')
               and (now - datetime.strptime(v['date'], '%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)).total_seconds() > 20 * 3600]
        if not old:
            return {}, {}
        views = {}
        for i in range(0, len(old), 50):
            for it in upload.client().videos().list(part='statistics', id=','.join(v['id'] for v in old[i:i + 50])).execute()['items']:
                views[it['id']] = int(it['statistics'].get('viewCount', 0))
        _VIEWS.update(views)
    except Exception as e:
        print('performans okunamadı:', str(e)[:150]); return {}, {}
    fmt, gag = {}, {}
    for v in old:
        if v['id'] in views:
            fmt.setdefault(v['format'], []).append(views[v['id']])
            for g in v['gags']:
                gag.setdefault(g, []).append(views[v['id']])
                _GCOUNT[g] = _GCOUNT.get(g, 0) + 1
    avg = lambda d: {k: sum(x) / len(x) for k, x in d.items()}
    return avg(fmt), avg(gag)


def weights(keys, perf, prior=None):
    """Keşif + sömürü: denenmemiş/az izlenen seçenek de şans bulur (taban 1), iyi gidenin ağırlığı en fazla 6."""
    prior = prior or {}
    top = max(perf.values(), default=0)
    return [max(prior.get(k, 1.0), 1.0 + 5.0 * perf[k] / top) if top and k in perf else prior.get(k, 1.0) for k in keys]


_TREND = None


def trend_gags(pool):
    """YouTube arama önerilerinde adı geçen durumlar (2026-10-12: trendlere göre video). Hata/erişim yoksa boş."""
    global _TREND
    if _TREND is None:
        _TREND = ''
        try:
            import requests
            for q in ('normal vs psychopath', 'normal vs psycho', 'psychopath vs normal'):
                r = requests.get('https://suggestqueries.google.com/complete/search',
                                 params={'client': 'firefox', 'ds': 'yt', 'hl': 'en', 'q': q}, timeout=6)
                _TREND += ' ' + ' '.join(r.json()[1]).lower()
        except Exception:
            pass
    hits = [k for k in pool if any(w in _TREND for w in bloop.GAGS[k]['name'].lower().split() if len(w) > 3)]
    if hits:
        print('trend durumları:', hits, flush=True)
    return hits


RETIRED = {'expect', 'see', 'boss', 'public'}   # 2026-11-12: 'In Public vs At Home' 175 izlenme (Level 4K, Psycho 2.7K) → 2026-10-14: 'Expectation vs Reality' Dex'in formatı (kanallar birbirine benzemesin)
# 2026-11-02: 'see' (medyan 1.7K, n7) ve 'boss' (1.1K, n4) psycho'nun (14.7K, n29) çok altında → emekli


def pick_plan(hist, rnd, perf=({}, {})):
    fperf, gperf = perf
    past = [v for v in hist['videos'] if v.get('kind', 'short') == 'short' and v.get('format')][-12:]  # derlemeler hariç
    last = [v['format'] for v in past[-5:]]
    # 2026-11-07: 'normal vs psycho' YouTube genelinde soğudu (arama medyanı 15K; kanalda video başı 7K → 3K),
    # 'level 1 vs level 100' 543K (33 kanal) ve şakalara birebir uyar (üst sakin, alt aşırı) → iki ana format sırayla:
    # psycho ve level, aynısı 2 kez üst üste olmaz; her 5 videoda bir diğer formatlardan biri (çeşitlilik).
    # 2026-11-30 (tüm videolar): psycho ortanca 6.6K, clock (8 AM vs 3 AM) 3.7K, level 1.1K → psycho 6 : clock 3 : level 1;
    # aynı format 3. kez üst üste gelmez.
    # 2026-12-12 (son 30g): psycho 4.2-5.6K, clock 1.2K, level 687, day 296 → psycho daha da öne
    opts = {'psycho': 8.0, 'clock': 1.5, 'day': 0.5,   # 2026-12-16: level (son 30g medyan 663, n16) ve payday (347) çıkarıldı
            # 2026-11-30 yeni formatlar: keşif payı 1; ≥3 videodan sonra kendi izlenmesine göre 0.3-4
            'monday': 1.0, 'diet': 1.0, 'sleepy': 1.0}
    if fperf:
        top = fperf.get('psycho') or max(fperf.values())
        for k in ('day', 'monday', 'diet', 'sleepy'):
            if sum(1 for v in hist['videos'] if v.get('format') == k) >= 3 and k in fperf:
                opts[k] = max(0.3, min(4.0, 6.0 * fperf[k] / top))
    if 'diet' in opts and len(last) and last[-1] == 'diet': opts.pop('diet')
    if len(last) >= 2 and last[-1] == last[-2]:
        opts.pop(last[-1], None)
    fmt = rnd.choices(list(opts), weights=list(opts.values()))[0]
    last_cast = past[-1]['cast'] if past else None
    casts = [c for c in bloop.CAST if c != last_cast]
    cast = rnd.choices(casts, weights=[3 if c == 'bloop' else 2 for c in casts])[0]
    month = datetime.now(timezone.utc).month
    # bölüm özel durumlar: önce uzun bölümde çıkar; bölüm herkese açık olunca ya da 'debut' tarihi gelince Shorts'a girer
    shown = {g for v in hist['videos'] if v.get('kind') == 'episode' and v.get('privacy') == 'public'
             for g, *_ in v.get('items', [])}
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    pool = [k for k, g in bloop.GAGS.items() if month in g.get('months', range(1, 13))
            and (not g.get('debut') or k in shown or today > g['debut'])]
    gw = dict(zip(pool, weights(pool, gperf)))
    if len(gperf) >= 20:   # 2026-11-30: ≥2 videoda ortalaması genel ortancanın %40'ının altında kalan durum seçilmez
        import statistics
        med = statistics.median(gperf.values())
        weak = [k for k in pool if _GCOUNT.get(k, 0) >= 2 and gperf.get(k, med) < 0.4 * med]
        if len(pool) - len(weak) >= 20:
            for k in weak: gw[k] = 0.0
            print(f'emekli durum: {len(weak)}', flush=True)
    for k in trend_gags(pool):                          # günün aramalarında geçen durum (ör. "normal vs psychopath pizza") 3x
        gw[k] *= 3.0
    if fmt == 'diet':   # 2026-11-30: diyet formatı yiyecek durumlarıyla
        for k in pool:
            if not (k in FOOD or bloop.GAGS[k].get('N') is bloop.FSFX_N[True]): gw[k] = 0.0
    # tekrar cezası: son 6 videoda her kullanım ağırlığı 4'te birine indirir, son videodakiler hiç seçilmez;
    # hiç kullanılmamış gag 2 kat öne çıkar (viral gag'ler her videoya girip içeriği tekrarlamasın)
    recent = [g for v in past[-6:] for g in v.get('gags', [])]
    used_ever = {g for v in hist['videos'] for g in v.get('gags', [])}
    last_gags = set(past[-1]['gags']) if past else set()
    for k in pool:
        gw[k] *= 0.25 ** recent.count(k) * (2.0 if k not in used_ever else 1.0)
        if k in last_gags and len(pool) - len(last_gags) >= 4:
            gw[k] = 0.0
    gw = {k: (w if w > 0 else 1e-9) for k, w in gw.items()}
    seen_sets = {tuple(sorted(v['gags'])) for v in past}
    last_first = past[-1]['gags'][0] if past else None
    for _ in range(200):
        # rakip analizi (2026-10-12): viral Shorts 8-20 sn, bizimkiler 30-37 sn → daha çok 2 durumluk (~20 sn) video
        n = rnd.choices([2, 3, 4], weights=[4, 4, 2])[0]
        if fmt == 'day': n = max(n, 3)
        left, gags = list(pool), []
        while len(gags) < n:                         # ağırlıklı, tekrarsız seçim
            g = rnd.choices(left, weights=[gw[k] for k in left])[0]
            gags.append(g); left.remove(g)
        if 'pumpkin' in pool and 'pumpkin' not in gags and 'pumpkin' not in last_gags and rnd.random() < 0.25:
            gags[-1] = 'pumpkin'
        if tuple(sorted(gags)) not in seen_sets and gags[0] != last_first:
            break
    last_room = past[-1].get('room') if past else None
    room = rnd.choice([r for r in bloop.ROOMS if r != last_room])
    now = datetime.now(timezone.utc)
    if now.month == 10 and now.day >= 15 and last_room != 'spooky' and rnd.random() < 0.6:   # Cadılar Bayramı dönemi
        room = 'spooky'
    if now.month == 12 and now.day <= 26 and last_room != 'xmas' and rnd.random() < 0.5:   # Noel dönemi (2026-11-16)
        room = 'xmas'
    # 2026-10-20: başlık ilk iki durumdan yazılır; hitler tanıdık eşyalarla açıldı (telefon, kurabiye, kahve…) → fabrika durumu öndeyse
    # klasik (el yapımı) bir durumu başa al
    if bloop.GAGS[gags[0]].get('factory'):
        classic = [g for g in gags if not bloop.GAGS[g].get('factory')]
        if classic: gags.remove(classic[0]); gags.insert(0, classic[0])
    return dict(format=fmt, cast=cast, gags=gags, room=room, seed=rnd.randrange(10 ** 6))


def metadata(plan, hist, rnd):
    names = [bloop.GAGS[k]['name'] for k in plan['gags']]
    g = f'{names[0]} & {names[1]}'
    c = bloop.CAST[plan['cast']]['name']
    used = {v['title'] for v in hist['videos']}
    opts = [t.format(g=g, c=c) for t in TITLES[plan['format']]]
    if plan['format'] == 'psycho' and all(k in FOOD for k in plan['gags'][:2]):   # başlıktaki ilk iki durum yemekse
        opts = [t.format(g=g, c=c) for t in TITLES['psycho_food']] + opts[:1]
    if plan['format'] != 'day' and (plan.get('room') == 'spooky' or any(bloop.GAGS[k].get('months') == (10,) for k in plan['gags'])):
        A_, B_ = (' '.join(w if w in ('AM', 'PM', 'NOT') else w.capitalize() for w in x.split()) for x in bloop.FORMATS[plan['format']][:2])
        opts = [f'{A_} vs {B_}: Halloween Edition 🎃 ({g})', f'Halloween: {A_} vs {B_} 👻 {g}',
                f'{c} on Halloween 🎃 {A_} vs {B_} ({g})']
    # 2026-12-12: Christmas başlıkları medyan 402 (kanal ~2K) → yılbaşı odası görselde kalır, başlığa girmez
    if False and plan['format'] != 'day' and plan.get('room') == 'xmas':
        A_, B_ = (' '.join(w if w in ('AM', 'PM', 'NOT') else w.capitalize() for w in x.split()) for x in bloop.FORMATS[plan['format']][:2])
        opts = [f'{A_} vs {B_}: Christmas Edition 🎄 ({g})', f'Christmas: {A_} vs {B_} 🎅 {g}',
                f'{c} at Christmas 🎄 {A_} vs {B_} ({g})']
    rnd.shuffle(opts)
    title = next((t for t in opts if t not in used), opts[0] + f' #{len(hist["videos"]) + 1}')
    A, B, _ = bloop.FORMATS.get(plan['format'], ('', '', ''))
    ep = next((v for v in reversed(hist['videos']) if v.get('kind') == 'episode' and v.get('privacy') == 'public'), None)  # Shorts → uzun bölüm
    intro = (f"Rate {c}'s day from 1 to 10! 👇\n\n{c}'s totally normal day: "
             + ' → '.join(f'{tm.lower()} {n.lower()}' for tm, n in zip(bloop.DAY_TIMES.get(len(names), bloop.DAY_TIMES[4]), names))
             + '. What could go wrong?\n\n') if plan['format'] == 'day' else (
        f'Which one are YOU? Comment 1 or 2! 👇\n\n'
        f'{c} tries {", ".join(n.lower() for n in names[:-1])} and {names[-1].lower()}: '
        f'{A.lower()} vs {B.lower()}.\n\n')
    desc = (intro
            + (f'🎬 Full episode ({ep["title"].split("|")[0].strip()}): https://youtu.be/{ep["id"]}\n\n' if ep else '') +
            f'New Bloop Bonkers Shorts every day. Subscribe for more chaos! 🟣\n\n'
            f'🎮 Play Bloop\'s own game on iPhone, Bloop Up: Jelly Climb (free): https://apps.apple.com/app/id6835898817\n\n'
            f'Make your own animated video from one idea, 3 free videos: https://fennecvideo.com (our tool)\n\n'
            f'#shorts #animation #funny #cartoon #{TAGS[plan["format"]]} #bloopbonkers')
    tags = ['bloop bonkers', f'{A.lower()} vs {B.lower()}' if A else 'day in the life', 'funny animation', '3d animation', 'cartoon',
            'funny shorts', 'relatable', c.lower()] + [n.lower() for n in names]
    return title, desc, tags


def part2(hist, rnd, plan):
    """2027-01-01: %60 (20 Kas-30 Ara: 10 devam, aynı haftanın videolarının 3,6 katı). 2026-11-30: %15 olasılıkla son 200 videonun hitlerinden (≥3× ortanca) birinin devamı: aynı format + ilk iki durum,
    yeni karakter/oda/son. Her hit en fazla bir kez devam alır."""
    import statistics
    if rnd.random() > 0.6 or len(_VIEWS) < 30:
        return None
    med = statistics.median(_VIEWS.values())
    done = {v.get('part2_of') for v in hist['videos']}
    hits = sorted((v for v in hist['videos'] if v.get('id') in _VIEWS and _VIEWS[v['id']] >= 3 * med and v['id'] not in done
                   and v.get('format') not in ('level', 'payday')
                   and v.get('kind', 'short') == 'short' and len(v.get('gags', [])) >= 2 and 'Part 2' not in v.get('title', '')
                   and all(g in bloop.GAGS for g in v['gags'][:2])), key=lambda v: -_VIEWS[v['id']])
    if not hits:
        return None
    h = hits[0]
    rest = [g for g in plan['gags'] if g not in h['gags'][:2]]
    plan.update(format=h['format'], gags=h['gags'][:2] + rest[:max(0, len(plan['gags']) - 2)], part2_of=h['id'])
    print(f"Part 2 of {h['title']} ({_VIEWS[h['id']]} views)", flush=True)
    return ('Part 2: ' + h['title'])[:100]


def film_yayinla(hist, no_upload):
    """Günün yeni filmi (films.py). True → bitti; False → eski düzenle devam (film yok ya da çizilemedi)."""
    now = datetime.now(timezone.utc)
    if '--film' in sys.argv:   # örnek: --film 01 (yükleme yapmaz)
        f = films.DEPO / 'tarif' / films.KANAL / (sys.argv[sys.argv.index('--film') + 1] + '.json'); no_upload = True
    else:
        f = films.due(hist, now) if not ('--series' in sys.argv) else None
    if not f:
        return False
    title, desc, tags = films.metadata(f)
    out = HERE / 'output' / now.strftime('%Y%m%d-%H%M%S')
    print(f'film: {f.stem} {title}', flush=True)
    try:
        mp4 = films.render(f, out)
    except Exception as e:
        if no_upload: raise
        print('::warning::film çizilemedi, eski düzene dönüldü:', str(e)[:300]); return False
    (out / 'meta.json').write_text(json.dumps(dict(film=f.stem, title=title, description=desc, tags=tags), indent=2))
    if no_upload:
        print('film ok (yükleme yok):', mp4); return True
    import upload
    if not upload.configured():
        sys.exit('YouTube secrets yok')
    print('kanal:', upload.check_channel())
    privacy = os.environ.get('YT_PRIVACY') or 'private'
    vid = upload.upload(str(mp4), title, desc, tags, privacy, category='23')
    print(f'yüklendi: https://youtube.com/shorts/{vid} ({privacy})')
    hist['videos'].append(dict(id=vid, date=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M'), kind='short',
                               title=title, privacy=privacy, film=f.stem))
    HISTORY.write_text(json.dumps(hist, indent=2, ensure_ascii=False) + '\n')
    import shutil
    soc = HERE / 'social'; soc.mkdir(exist_ok=True); shutil.copy(mp4, soc / 'video.mp4')
    et = ' '.join('#' + t for t in [*json.loads(f.read_text(encoding='utf-8'))['etiket'], 'animation', 'funny'])   # Instagram: en fazla 5
    (soc / 'post.json').write_text(json.dumps({'channel': 'Bloop Bonkers', 'title': title, 'url': f'https://youtube.com/shorts/{vid}',
                                               'tiktok': f'{title}\n\n{et}', 'instagram': f'{title}\n\nWhat should happen next? 👇\n\n{et}'},
                                              ensure_ascii=False, indent=1), encoding='utf-8')
    return True


def main():
    no_upload = '--no-upload' in sys.argv
    hist = load(); rnd = random.Random()
    if film_yayinla(hist, no_upload):
        return
    perf = performance(hist)
    if perf[0]:
        print('format ortalama izlenme:', {k: round(v) for k, v in perf[0].items()}, flush=True)
    # 2026-12-16 dizi testi: yarısı dizi bölümü, yarısı eski format (series.py)
    nxt = series.due(hist, datetime.now(timezone.utc))
    if '--series' in sys.argv:   # örnek: --series onebed:1 (yalnız --no-upload ile)
        sid, ep = sys.argv[sys.argv.index('--series') + 1].split(':'); nxt = (series.get(sid), int(ep)); no_upload = True
    if nxt:
        plan, p2 = series.make_plan(*nxt, rnd), None
        title, desc, tags = series.metadata(plan, hist)
    else:
        plan = pick_plan(hist, rnd, perf)
        p2 = part2(hist, rnd, plan)
        title, desc, tags = metadata(plan, hist, rnd)
    if p2:
        title = p2
    if not nxt: plan['cold'] = 1   # 2027-01-01: açılışta vurucu an (ölçüm için kayda geçer)
    vid_key = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    print(f'plan: {plan}\ntitle: {title}', flush=True)
    out = HERE / 'output' / vid_key
    mp4 = bloop.render_video(plan, str(out))
    (out / 'meta.json').write_text(json.dumps(dict(plan=plan, title=title, description=desc, tags=tags), indent=2))
    if no_upload:
        print('render ok (yükleme yok):', mp4); return
    import upload
    if not upload.configured():
        sys.exit('YouTube secrets yok')
    print('kanal:', upload.check_channel())
    privacy = os.environ.get('YT_PRIVACY') or 'private'
    vid = upload.upload(mp4, title, desc, tags, privacy, category='23')
    print(f'yüklendi: https://youtube.com/shorts/{vid} ({privacy})')
    pl = json.loads(PLAYLISTS.read_text()) if PLAYLISTS.exists() else {}
    if nxt:
        try:
            upload.add_to_playlist(series.playlist(nxt[0], pl, upload), vid)
        except Exception as e: print('dizi playlist:', e)
        PLAYLISTS.write_text(json.dumps(pl, indent=2, ensure_ascii=False) + '\n')
    elif plan['format'] in pl:
        try: upload.add_to_playlist(pl[plan['format']], vid)
        except Exception as e: print('playlist:', e)
    hist['videos'].append(dict(id=vid, date=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M'), kind='short',
                               title=title, privacy=privacy, **plan))
    HISTORY.write_text(json.dumps(hist, indent=2, ensure_ascii=False) + '\n')
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    if sum(v['date'].startswith(today) and v.get('kind', 'short') == 'short' for v in hist['videos']) == 1:
        social(mp4, title, f'https://youtube.com/shorts/{vid}', plan)


def social(mp4, title, url, plan):
    """Günün ilk videosu → social/ (artifact 'social-<run>'): fenek-shorts telegram-relay bunu TikTok/Instagram
    açıklamalarıyla Fenek botundan gönderir."""
    import shutil
    A, B, _ = bloop.FORMATS.get(plan['format'], ('normal', 'chaos', ''))
    tag = TAGS[plan['format']]
    tiktok = f"{title}\nWhich one are YOU? 1 or 2? 👇\n\n#{tag} #animation #funny #relatable #cartoon #fyp"
    insta = (f"{title}\n\nWhich one are you, {A.lower()} or {B.lower()}? Comment 1 or 2 👇\n"
             f"Follow for daily Bloop Bonkers chaos 🟣\n\n#{tag} #animation #funny #cartoon #comedy")  # Instagram: en fazla 5
    soc = HERE / 'social'
    soc.mkdir(exist_ok=True)
    shutil.copy(mp4, soc / 'video.mp4')
    (soc / 'post.json').write_text(json.dumps({'channel': 'Bloop Bonkers', 'title': title, 'url': url, 'tiktok': tiktok,
                                               'instagram': insta}, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
