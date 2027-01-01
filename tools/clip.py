#!/usr/bin/env python3
"""Clip-Werkzeug. Nur ffmpeg, Pillow und numpy noetig.

  clip.py inspect SRC OUTDIR
      sheet.jpg  1 Bild pro Sekunde (Zahl = Sekunde), caps.jpg = Untertitelzone, loud.txt = Lautstaerke
  clip.py zoom SRC OUT.jpg VON BIS
      feine Uebersicht (6 Bilder pro Sekunde) mit Zeitangabe
  clip.py build SRC OUT.mp4 --hook 43.75-46.2 [--hook 15.4-16.5] --start 4.85 [--end 64] \
      --line1 "HE OFFERED $1,000" --line2 "TO RESTART THIS MATCH" [--bleep 44.18-44.56] [--text-y 810] \
      [--pitch 30.2-32.0:hi] [--pitch 51.4-53.0:lo]
      Ohne --hook (und ohne --line1/--line2) startet der Clip direkt bei --start, ohne Vorspann und Text.
      Mit --hook: bester Moment zuerst mit Text in der Mitte, Blitz, dann der Clip ab --start.
      Eigener Beat ist immer dabei (Lautstaerke --music-vol, Standard 0.32; aus mit --no-music)
      --pitch VON-BIS:hi|lo (mehrfach): Stimme hoch (Chipmunk) oder tief (Monster), Tempo bleibt gleich, Bild zoomt dabei.
          2 bis 3 Stellen pro Clip, je 1 bis 3 s, genau auf der Pointe. Liegt die Stelle im Hook, ist sie dort auch verstellt.
      Keine erzeugten Soundeffekte (Wunsch des Nutzers).
      Alle Zeiten sind Sekunden im Original. Ziel sind 20 bis 35 s. Bricht ab, wenn das Ergebnis kuerzer als --min (Standard 18) oder laenger als --max (Standard 36) ist.
      --cut VON-BIS (mehrfach): Leerlauf im Hauptteil herausschneiden, Zeiten ebenfalls im Original.
"""
import argparse, glob, json, os, subprocess, sys, tempfile

def run(*c):
    subprocess.run([str(x) for x in c], check=True)

def probe(src):
    o = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", src]))
    return float(o["format"]["duration"])

LABEL = "drawtext=text='%{pts\\:flt}':fontsize=18:fontcolor=yellow:box=1:boxcolor=black"

def inspect(src, out):
    import numpy as np
    os.makedirs(out, exist_ok=True)
    n = int(probe(src)) + 1
    run("ffmpeg", "-v", "error", "-y", "-i", src, "-vf", f"fps=1,scale=180:-1,{LABEL},tile=11x{n//11+1}", "-frames:v", 1, f"{out}/sheet.jpg")
    run("ffmpeg", "-v", "error", "-y", "-i", src, "-vf", f"fps=2,crop=iw:ih*0.4:0:ih*0.4,scale=200:-1,{LABEL},tile=9x{n*2//9+1}", "-frames:v", 1, f"{out}/caps.jpg")
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", src, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"])
    x = np.frombuffer(raw, np.int16).astype(float)
    with open(f"{out}/loud.txt", "w") as f:
        for i in range(0, len(x) - 2000, 2000):
            r = np.sqrt((x[i:i+2000] ** 2).mean())
            f.write(f"{i/8000:6.2f} {'#' * int(r/250)}\n")

def zoom(src, out, a, b):
    n = int((b - a) * 6) + 1
    run("ffmpeg", "-v", "error", "-y", "-i", src, "-vf", f"trim={a}:{b},fps=6,scale=220:-1,{LABEL},tile=8x{n//8+1}", "-frames:v", 1, out)

def band(path, l1, l2, y):
    from PIL import Image, ImageDraw, ImageFont
    fonts = glob.glob("/usr/share/fonts/**/Anton-Regular.ttf", recursive=True) or glob.glob("/usr/share/fonts/**/Poppins-Bold.ttf", recursive=True) or glob.glob("/usr/share/fonts/**/DejaVuSans-Bold.ttf", recursive=True)
    emo = glob.glob("/usr/share/fonts/**/NotoColorEmoji.ttf", recursive=True)
    size = 112
    while True:
        f = ImageFont.truetype(fonts[0], size)
        if f.getlength(l1) <= 960 and f.getlength(l2) <= 830: break
        size -= 2
    if size < 70: sys.exit("Text zu lang: bitte kuerzer formulieren.")
    im = Image.new("RGBA", (1080, 1920)); d = ImageDraw.Draw(im)
    st = dict(font=f, fill="white", anchor="mm", stroke_width=9, stroke_fill="black")
    gap = int(size * 1.2); x2 = 480 if emo else 540
    d.text((540, y - gap // 2), l1, **st); d.text((x2, y + gap // 2), l2, **st)
    if emo:
        g = Image.new("RGBA", (140, 140))
        ImageDraw.Draw(g).text((0, 0), "\U0001F480", font=ImageFont.truetype(emo[0], 109), embedded_color=True)
        g = g.crop(g.getbbox()).resize((110, 110))
        im.alpha_composite(g, (int(x2 + f.getlength(l2) / 2 + 20), y + gap // 2 - 55))
    im.save(path)

def rng(s):
    a, b = map(float, s.split("-")); assert b > a; return a, b

PITCH = {"hi": 1.55, "lo": 0.68}

def pitched(src, dur, ps, tmp):
    """Ton des Originals als WAV, an den Stellen ps hoeher oder tiefer."""
    import numpy as np
    def pcm(f=None):
        c = ["ffmpeg", "-v", "error", "-i", src, "-t", str(dur)] + (["-af", f] if f else []) + ["-ac", "2", "-ar", "44100", "-f", "f32le", "-"]
        return np.frombuffer(subprocess.check_output(c), np.float32).reshape(-1, 2)
    x = pcm().copy(); t = np.arange(len(x)) / 44100
    for k in sorted({k for *_, k in ps}):
        y = pcm(f"rubberband=pitch={PITCH[k]}:transients=smooth")
        y = np.pad(y[:len(x)], ((0, max(0, len(x) - len(y))), (0, 0)))
        for b, e, kk in ps:
            if kk == k:
                w = (np.clip((t - b) / .02, 0, 1) * np.clip((e - t) / .02, 0, 1))[:, None]
                x = x * (1 - w) + y * w * 1.2
    x.astype(np.float32).tofile(f"{tmp}/p.f32")
    run("ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", 44100, "-ac", 2, "-i", f"{tmp}/p.f32", f"{tmp}/p.wav")
    return f"{tmp}/p.wav"

def drop(a):
    """Leerlauf (--cut) aus dem Original entfernen und alle Zeiten umrechnen."""
    cs = sorted(rng(c) for c in a.cut)
    gone = lambda t: sum(max(0, min(t, e) - b) for b, e in cs)
    f = lambda t: t - gone(t)
    for z in a.hook + a.bleep + [q.rsplit(":", 1)[0] for q in a.pitch]:
        b, e = rng(z)
        if any(b < y and e > x for x, y in cs): sys.exit(f"--cut ueberschneidet sich mit {z}.")
    g = lambda z: "{:.3f}-{:.3f}".format(*map(f, rng(z)))
    keep = "not(" + "+".join(f"between(t,{b},{e})" for b, e in cs) + ")"
    out = tempfile.mktemp(suffix=".mp4")
    run("ffmpeg", "-v", "error", "-y", "-i", a.src, "-vf", f"fps=60,select='{keep}',setpts=N/60/TB",
        "-af", f"aresample=44100,asetnsamples=64,aselect='{keep}',asetpts=N/SR/TB", "-c:v", "libx264", "-preset", "fast", "-crf", 14, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", out)
    a.src, a.start, a.end = out, f(a.start), f(a.end) if a.end else None
    a.hook = [g(z) for z in a.hook]; a.bleep = [g(z) for z in a.bleep]
    a.pitch = [g(q.rsplit(":", 1)[0]) + ":" + q.rsplit(":", 1)[1] for q in a.pitch]

def build(a):
    if a.cut: drop(a)
    dur = min(probe(a.src), a.end or 1e9); hooks = [rng(h) for h in a.hook]; bl = [rng(b) for b in a.bleep]
    hl = sum(y - x for x, y in hooks); total = hl + dur - a.start
    if hooks and not (a.line1 and a.line2): sys.exit("Mit --hook sind --line1 und --line2 noetig.")
    if hooks and not 1.5 <= hl <= 3.5: sys.exit(f"Hook ist {hl:.2f}s lang, erlaubt sind 1.5 bis 3.5.")
    if total < a.min: sys.exit(f"Ergebnis waere nur {total:.2f}s lang: --start frueher setzen.")
    if total > a.max: sys.exit(f"Ergebnis waere {total:.2f}s lang: mit --start, --end oder --cut kuerzen.")
    ps = []
    for q in a.pitch:
        z, k = q.rsplit(":", 1); b, e = rng(z)
        if k not in PITCH: sys.exit("--pitch: nur hi oder lo.")
        if e - b > 4: sys.exit(f"--pitch {q}: hoechstens 4 s.")
        ps.append((b, e, k))
    png = tempfile.mktemp(suffix=".png")
    if hooks: band(png, a.line1, a.line2, a.text_y)
    n = len(hooks); on = "+".join(f"between(t,{x},{y})" for x, y in bl) or "0"
    tmp = tempfile.mkdtemp(); enc = ["-an", "-c:v", "libx264", "-preset", "medium", "-crf", 20, "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p", "-r", 60, "-video_track_timescale", 60000]
    # Bild in zwei getrennten Laeufen (spart Speicher), Ton in einem Lauf
    ins = []
    for x, y in hooks: ins += ["-ss", x, "-t", f"{y-x:.3f}", "-i", a.src]
    fc = [f"[{i}:v]fps=60,scale=1080:1920,setsar=1[h{i}]" for i in range(n)]
    fc += ["".join(f"[h{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,scale=w='2*trunc(1080*(1+0.05*t)/2)':h='2*trunc(1920*(1+0.05*t)/2)':eval=frame,crop=1080:1920,setsar=1[z]",
           f"[{n}:v]fps=60[tx];[z][tx]overlay=0:0:shortest=1,setsar=1[v]"]
    if hooks: run("ffmpeg", "-v", "error", "-y", *ins, "-loop", 1, "-t", f"{hl:.3f}", "-i", png, "-filter_complex", ";".join(fc), "-map", "[v]", *enc, f"{tmp}/h.mp4")
    zo = "+".join(f"between(t,{b-a.start:.3f},{e-a.start:.3f})*min(1,(t-{b-a.start:.3f})/0.12)" for b, e, _ in ps)
    zz = f"scale=w='2*trunc(540*(1+0.18*({zo})))':h='2*trunc(960*(1+0.18*({zo})))':eval=frame,crop=1080:1920," if ps else ""
    vf = f"fps=60,scale=1080:1920,{zz}setsar=1" + (",fade=t=in:st=0:d=0.15:color=white" if hooks else "")
    aud = pitched(a.src, dur, ps, tmp) if ps else a.src
    run("ffmpeg", "-v", "error", "-y", "-ss", a.start, "-to", dur, "-i", a.src, "-vf", vf, *enc, f"{tmp}/m.mp4")
    hl = probe(f"{tmp}/h.mp4") if hooks else 0
    ac = [f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=0:enable='{on}'[mu]",
          f"[1:a]aformat=channel_layouts=stereo,volume=0:enable='not({on})'[be]",
          f"[mu][be]amix=inputs=2:normalize=0:duration=first,asplit={n+1}" + "".join(f"[a{i}]" for i in range(n + 1))]
    ac += [f"[a{i}]atrim={x}:{y},asetpts=PTS-STARTPTS[k{i}]" for i, (x, y) in enumerate(hooks)]
    if hooks: ac += ["".join(f"[k{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1,loudnorm=I=-15:TP=-1.5,aresample=44100,apad,atrim=0:{hl:.4f},alimiter=limit=0.9[ha]",
           f"[a{n}]atrim=start={a.start},asetpts=PTS-STARTPTS,alimiter=limit=0.9[ma]", "[ha][ma]concat=n=2:v=0:a=1[a]"]
    else: ac += [f"[a0]atrim=start={a.start},asetpts=PTS-STARTPTS,loudnorm=I=-15:TP=-1.5,aresample=44100,afade=t=in:d=0.02,afade=t=out:st={dur-a.start-0.08:.3f}:d=0.08,alimiter=limit=0.9[a]"]
    run("ffmpeg", "-v", "error", "-y", "-vn", "-t", dur, "-i", aud, "-f", "lavfi", "-t", dur, "-i", "sine=f=1000:r=44100",
        "-filter_complex", ";".join(ac), "-map", "[a]", f"{tmp}/a.wav")
    if a.music:   # eigener Beat (duckt unter Stimmen)
        run(sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sound.py"), tmp)
        T = probe(f"{tmp}/a.wav"); ins = ["-i", f"{tmp}/a.wav", "-i", f"{tmp}/beat.wav"]
        vol = a.music_vol
        g = ["[0:a]asplit=2[v][k]", f"[1:a]aformat=channel_layouts=stereo,atrim=0:{T:.3f},volume={vol},afade=t=out:st={T-1:.3f}:d=1[b]",
             "[b][k]sidechaincompress=threshold=0.04:ratio=4:attack=15:release=350[bd]"]
        g.append("[v][bd]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.9[a]")
        run("ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(g), "-map", "[a]", f"{tmp}/mix.wav"); os.replace(f"{tmp}/mix.wav", f"{tmp}/a.wav")
    open(f"{tmp}/l.txt", "w").write((f"file '{tmp}/h.mp4'\n" if hooks else "") + f"file '{tmp}/m.mp4'\n")
    run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", 0, "-i", f"{tmp}/l.txt", "-i", f"{tmp}/a.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", a.out)
    chk = os.path.splitext(a.out)[0] + "-check.jpg"
    run("ffmpeg", "-v", "error", "-y", "-t", 5, "-i", a.out, "-vf", "fps=3,scale=270:-1,tile=5x3", "-frames:v", 1, chk)
    print(f"{a.out}: {probe(a.out):.2f}s, {os.path.getsize(a.out)/1e6:.1f} MB, Kontrolle: {chk}")

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest="c", required=True)
q = s.add_parser("inspect"); q.add_argument("src"); q.add_argument("out")
q = s.add_parser("zoom"); q.add_argument("src"); q.add_argument("out"); q.add_argument("a", type=float); q.add_argument("b", type=float)
q = s.add_parser("build"); q.add_argument("src"); q.add_argument("out"); q.add_argument("--hook", action="append", default=[]); q.add_argument("--start", type=float, default=0)
q.add_argument("--end", type=float); q.add_argument("--line1", default=""); q.add_argument("--line2", default=""); q.add_argument("--bleep", action="append", default=[]); q.add_argument("--music", action=argparse.BooleanOptionalAction, default=True); q.add_argument("--music-vol", type=float, default=0.32); q.add_argument("--pitch", action="append", default=[]); q.add_argument("--cut", action="append", default=[]); q.add_argument("--min", type=float, default=18); q.add_argument("--max", type=float, default=36); q.add_argument("--text-y", type=int, default=812)
a = p.parse_args()
if a.c == "inspect": inspect(a.src, a.out)
elif a.c == "zoom": zoom(a.src, a.out, a.a, a.b)
else: build(a)
