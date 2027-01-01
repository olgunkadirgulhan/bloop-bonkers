"""Günlük yeni film (2026-12-30): her gün bambaşka karakterli kısa 3D hikâye. Motor + senaryolar gizli depoda
(olgunkadirgulhan/kanal-film → film/ klasörüne çekilir). Günün İLK videosu film olur; senaryo bitince eski düzen sürer."""
import json, os, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEPO = HERE / 'film'
START = '2027-12-31'   # 2027-01-01 DURDURULDU: ilk 4 gün 118, 57, 13 izlenme (%38 izlenen) ↔ aynı günlerde eski format ~1.080. Geri açmak: 2026-12-30
KANAL = 'bloop'
FOOTER = 'Make your own animated video: https://fennecvideo.com/ (our tool)'
TAGS = ['bloop bonkers', 'funny animation', 'comedy cartoon', '3d animation', 'animated short']


def due(hist, now):
    """Sıradaki film dosyası ya da None."""
    today = now.strftime('%Y-%m-%d')
    if today < START or any(v['date'].startswith(today) and v.get('film') for v in hist['videos']):
        return None
    done = {v.get('film') for v in hist['videos']}
    return next((f for f in sorted((DEPO / 'tarif' / KANAL).glob('*.json')) if f.stem not in done), None)


def metadata(f):
    T = json.loads(f.read_text(encoding='utf-8'))
    h = ' '.join('#' + e for e in ['shorts', *T['etiket'], 'animation'])
    return T['baslik'], f"{T['aciklama']}\n\nNew characters, new story every day. What should happen next? 👇\n\n{FOOTER}\n\n{h}", TAGS + T['etiket']


def render(f, out):
    import imageio_ffmpeg
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, YAZILIM='1', FFMPEG=imageio_ffmpeg.get_ffmpeg_exe())
    for k in list(env):                      # çizici YouTube anahtarlarını görmesin
        if k.startswith('YT_'): env.pop(k)
    subprocess.run(['node', 'ciz.mjs', str(f), str(out / 'ham'), '720', '24', '1'], cwd=DEPO, env=env, check=True, timeout=110 * 60)
    mp4 = out / 'video.mp4'
    subprocess.run([sys.executable, 'montaj.py', str(f), str(out / 'ham'), str(mp4)], cwd=DEPO, env=env, check=True)
    return mp4


if __name__ == '__main__':                   # iş akışı: bugün film var mı? (depo çekilmeden önce sadece tarihe bakar)
    hist = json.loads((HERE / 'history.json').read_text()); now = datetime.now(timezone.utc); today = now.strftime('%Y-%m-%d')
    go = '--zorla' in sys.argv or (today >= START and not any(v['date'].startswith(today) and v.get('film') for v in hist['videos']))
    with open(os.environ['GITHUB_OUTPUT'], 'a') as o: o.write(f'go={int(go)}\n')
