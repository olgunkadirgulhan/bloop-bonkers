"""2026-12-16 dizi testi: aynı karakterler, süren hikâye, merakta biten bölümler. Eski formatla yarı yarıya, 14 gün.
Amaç: her Short bağımsız "aynı durum" kalıbı olmasın; izleyicinin geri gelme/abone olma sebebi olsun."""
from datetime import datetime

FOOTER = "🎮 Play Bloop's own game on iPhone, Bloop Up: Jelly Climb (free): https://apps.apple.com/app/id6835898817\n\nMake your own animated video from one idea, 3 free videos: https://fennecvideo.com (our tool)\n\n#shorts #animation #funny #cartoon #bloopbonkers"
TAGS = ['bloop bonkers', 'normal vs psycho', 'funny animation', '3d animation', 'cartoon', 'animated series', 'evil twin']

# gags: motordaki gerçek sahneler; beats: sahne başına (üst panel, alt panel) başlığı; hook: açılış; cliff: kapanış merakı
SERIES = [
    dict(id='twin', name='My Evil Twin', format='psycho', cast={'cast': 'bloop'}, room='living', labels=('BLOOP', 'EVIL TWIN'),
         about="Bloop's evil twin moved in and will not leave. One story, 7 short episodes.",
         eps=[
             dict(title='My Evil Twin Moved In 😈', gags=['doorbell', 'gift'],
                  hook=('SOMEONE IS', 'AT THE DOOR'), beats=[('BLOOP OPENS THE DOOR', 'SOMEONE IS ALREADY INSIDE'), ('A WELCOME GIFT', 'HIS GIFT IS... ONE CANDY')],
                  cliff=('HE LOOKS LIKE ME', 'AND HE IS STAYING')),
             dict(title='First Morning With My Evil Twin ⏰', gags=['alarm', 'coffee'],
                  hook=('OUR FIRST', 'MORNING'), beats=[('BLOOP WAKES UP', 'THE TWIN ENDS THE ALARM'), ('ONE CUP FOR BLOOP', 'THE WHOLE JAR FOR HIM')],
                  cliff=('THE COFFEE IS GONE', 'WHAT ELSE IS MISSING?')),
             dict(title='My Evil Twin Ate Everything 🥪', gags=['fridge', 'sandwich'],
                  hook=('WHERE IS', 'MY FOOD?'), beats=[('BLOOP CHECKS THE FRIDGE', 'THE TWIN CHECKS IT AGAIN'), ('A SMALL LUNCH', 'THE REST OF THE KITCHEN')],
                  cliff=('NO FOOD LEFT', 'TIME FOR HOUSE RULES')),
             dict(title='House Rules for My Evil Twin 📋', gags=['dishes', 'laundry'],
                  hook=('TWO SIMPLE', 'RULES'), beats=[('RULE 1: WASH THE DISHES', 'HE FOUND A FASTER WAY'), ('RULE 2: FOLD THE CLOTHES', 'HE WEARS ALL OF THEM')],
                  cliff=('RULES DO NOT WORK', 'ONE GAME DECIDES')),
             dict(title='Loser Moves Out ♟️', gags=['chess', 'tape'],
                  hook=('LOSER', 'MOVES OUT'), beats=[('BLOOP PLAYS FAIR', 'THE TWIN DOES NOT'), ('BLOOP PACKS HIS BOX', 'HE TAPED HIMSELF IN')],
                  cliff=('HE WILL NOT LEAVE', 'THEN THE PHONE RANG')),
             dict(title='He Hung Up on the Landlord 📞', gags=['phonecall', 'karaoke'],
                  hook=('THE LANDLORD', 'IS CALLING'), beats=[('BLOOP ANSWERS', 'THE TWIN ENDS THE CALL'), ('BLOOP SINGS TO RELAX', 'THE WHOLE STREET HEARD')],
                  cliff=('THE LANDLORD HEARD IT', 'HE IS COMING OVER')),
             dict(title='The Landlord Is Here 🎂', gags=['candle', 'cake'],
                  hook=('MAKE IT', 'LOOK NICE'), beats=[('ONE CANDLE', 'A LITTLE TOO COZY'), ('A CAKE FOR THE LANDLORD', 'THE CAKE IS GONE')],
                  cliff=('"THERE ARE TWO OF YOU?"', 'NEW STORY NEXT')),
         ]),
    dict(id='clone', name='Mimi vs Her Clone', format='psycho', cast={'cast': 'mimi'}, room='office', labels=('MIMI', 'THE CLONE'),
         about='Mimi and her chaotic clone want the same job. Only one can get it. One story, 7 short episodes.',
         eps=[
             dict(title='My Clone Wants My Job 💼', gags=['phone', 'selfie'],
                  hook=('ONE JOB.', 'TWO MIMIS.'), beats=[('MIMI WAITS FOR THE CALL', 'THE CLONE WAITS HARDER'), ('ONE PROFILE PHOTO', '28 PROFILE PHOTOS')],
                  cliff=('BOTH GOT INVITED', 'ONLY ONE GETS IT')),
             dict(title='The Night Before the Interview 😴', gags=['nap', 'alarm'],
                  hook=('BIG DAY', 'TOMORROW'), beats=[('MIMI SLEEPS EARLY', 'THE CLONE NEVER SLEEPS'), ('MIMI GETS UP', 'THE CLONE BREAKS THE CLOCK')],
                  cliff=('NO MORE ALARM', 'NOW SHE IS LATE')),
             dict(title='My Clone Left Before Me ☕', gags=['toothpaste', 'coffee'],
                  hook=('LATE FOR', 'THE INTERVIEW'), beats=[('MIMI GETS READY FAST', 'THE CLONE USES IT ALL'), ('ONE QUICK COFFEE', 'THE CLONE IS TOO FAST')],
                  cliff=('THE CLONE LEFT FIRST', 'CAN MIMI CATCH UP?')),
             dict(title='The Worst Interview Ever 🤧', gags=['doorbell', 'sneeze'],
                  hook=('WHO GETS', 'IN FIRST?'), beats=[('MIMI IS SO POLITE', 'THE CLONE HID INSIDE'), ('A TINY SNEEZE', 'THE BOSS FELT THAT ONE')],
                  cliff=('TEST 1 IS OVER', 'TEST 2 IS WORSE')),
             dict(title='The Boss Likes My Clone? 🌱', gags=['plant', 'microwave'],
                  hook=('TEST 2:', 'THE OFFICE'), beats=[('MIMI WATERS THE PLANT', 'THE CLONE GROWS A JUNGLE'), ('LUNCH BREAK', 'THE CLONE VS THE MICROWAVE')],
                  cliff=('THE BOSS LOVES JUNGLES', 'IS MIMI LOSING?')),
             dict(title='Lunch With the Boss 🍕', gags=['pizza', 'mosquito'],
                  hook=('THE FINAL', 'TEST'), beats=[('ONE SLICE, VERY POLITE', 'THE WHOLE PIZZA, ONE BITE'), ('MIMI SOLVES A PROBLEM', 'THE PROBLEM BEATS THE CLONE')],
                  cliff=('THE BOSS DECIDED', 'WHO GOT THE JOB?')),
             dict(title='Who Got the Job? 📞', gags=['phonecall', 'gift'],
                  hook=('THE PHONE', 'IS RINGING'), beats=[('MIMI ANSWERS', 'THE CLONE HANGS UP'), ('A GIFT FOR THE NEW JOB', 'THE CLONE GETS ONE CANDY')],
                  cliff=('MIMI GOT THE JOB!', 'NEW STORY NEXT')),
         ]),
]

START = '2026-12-16'      # test günü 0
SON = '2027-01-02'        # yarım kalan dizinin son bölümleri bu tarihe kadar çıkar (12-30'dan sonra film + dizi)
END = '2026-12-30'        # bu günden sonra yeni dizi bölümü çıkmaz (sonuca göre karar: tools/series_report.py)


def get(sid):
    return next(s for s in SERIES if s['id'] == sid)


def episode(plan):
    """plan → (dizi, bölüm) ya da None"""
    if not plan.get('series'):
        return None
    s = get(plan['series'])
    return s, s['eps'][plan['ep'] - 1]


def due(hist, now):
    """Sıradaki dizi bölümü ya da None (None → eski format, kontrol grubu).
    Dizi/kontrol sırayla; gün değişince sıra da değişir → iki grup saatlere eşit dağılır."""
    today = now.strftime('%Y-%m-%d')
    if not START <= today <= SON:
        return None
    n = sum(1 for v in hist['videos'] if v.get('kind', 'short') == 'short' and v['date'].startswith(today))
    day = (now.date() - datetime.strptime(START, '%Y-%m-%d').date()).days
    if today < '2026-12-30' and (n + day) % 2:
        return None
    for s in SERIES:
        done = {v.get('ep') for v in hist['videos'] if v.get('series') == s['id']}
        for k in range(1, len(s['eps']) + 1):
            if k not in done:
                return s, k
    return None


def make_plan(s, k, rnd):
    e = s['eps'][k - 1]
    return dict(s['cast'], format=s['format'], gags=list(e['gags']), room=s['room'], seed=rnd.randrange(10 ** 6),
                series=s['id'], ep=k)


def metadata(plan, hist):
    s, e = episode(plan)
    k, n = plan['ep'], len(s['eps'])
    title = f"{e['title']} | {s['name']} Ep {k}"
    prev = next((v for v in reversed(hist['videos']) if v.get('series') == s['id'] and v.get('ep') == k - 1), None)
    first = next((v for v in hist['videos'] if v.get('series') == s['id'] and v.get('ep') == 1), None)
    links = ''
    if prev: links += f"◀ Ep {k - 1}: https://youtube.com/shorts/{prev['id']}\n"
    if first and k > 2: links += f"▶ Start from Ep 1: https://youtube.com/shorts/{first['id']}\n"
    nxt = f'Subscribe for Ep {k + 1}!' if k < n else 'That was the finale. Subscribe, a new story starts next!'
    desc = (f"{s['about']}\n\nEpisode {k} of {n}: {e['title']}\n\n{links}\n{nxt} What do you think happens next? 👇\n\n{FOOTER}")
    return title[:100], desc, TAGS + [s['name'].lower()]


def playlist(s, pl, upload):
    """Dizinin oynatma listesi (yoksa oluşturur)."""
    key = 'series:' + s['id']
    if key not in pl:
        r = upload.client().playlists().insert(part='snippet,status', body={
            'snippet': {'title': f"{s['name']} (full story)", 'description': s['about']},
            'status': {'privacyStatus': 'public'}}).execute()
        pl[key] = r['id']
    return pl[key]
