#!/usr/bin/env python3
"""Clip-Werkzeug. Nur ffmpeg, Pillow und numpy noetig.

  clip.py inspect SRC OUTDIR
      sheet.jpg  1 Bild pro Sekunde (Zahl = Sekunde), caps.jpg = Untertitelzone, loud.txt = Lautstaerke
  clip.py zoom SRC OUT.jpg VON BIS
      feine Uebersicht (6 Bilder pro Sekunde) mit Zeitangabe
  clip.py build SRC OUT.mp4 --hook 43.75-46.2 [--hook 15.4-16.5] --start 4.85 [--end 64] \
      --line1 "HE OFFERED $1,000" --line2 "TO RESTART THIS MATCH" [--bleep 44.18-44.56] [--text-y 810]
      bester Moment zuerst mit Text in der Mitte, Blitz + Wusch, dann der Clip ab --start.
      Eigener Beat + Boom beim Wechsel sind immer dabei (Lautstaerke --music-vol, Standard 0.32; aus mit --no-music)
      --fx NAME@SEKUNDE (mehrfach): boing, slide (etwas faellt), fail (traurige Posaune), cash (Geld), pop, boom
          Fuer einen lustigen Clip 3 bis 5 Effekte an passende Stellen in kurzen Sprechpausen setzen.
      Alle Zeiten sind Sekunden im Original. Bricht ab, wenn das Ergebnis kuerzer als 60 s ist.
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

def build(a):
    dur = min(probe(a.src), a.end or 1e9); hooks = [rng(h) for h in a.hook]; bl = [rng(b) for b in a.bleep]
    hl = sum(y - x for x, y in hooks); total = hl + dur - a.start
    if not 1.5 <= hl <= 3.5: sys.exit(f"Hook ist {hl:.2f}s lang, erlaubt sind 1.5 bis 3.5.")
    if total < 60.05: sys.exit(f"Ergebnis waere nur {total:.2f}s lang: --start frueher setzen.")
    png = tempfile.mktemp(suffix=".png"); band(png, a.line1, a.line2, a.text_y)
    n = len(hooks); on = "+".join(f"between(t,{x},{y})" for x, y in bl) or "0"
    tmp = tempfile.mkdtemp(); enc = ["-an", "-c:v", "libx264", "-preset", "medium", "-crf", 20, "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p", "-r", 60, "-video_track_timescale", 60000]
    # Bild in zwei getrennten Laeufen (spart Speicher), Ton in einem Lauf
    ins = []
    for x, y in hooks: ins += ["-ss", x, "-t", f"{y-x:.3f}", "-i", a.src]
    fc = [f"[{i}:v]fps=60,scale=1080:1920,setsar=1[h{i}]" for i in range(n)]
    fc += ["".join(f"[h{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,scale=w='2*trunc(1080*(1+0.05*t)/2)':h='2*trunc(1920*(1+0.05*t)/2)':eval=frame,crop=1080:1920,setsar=1[z]",
           f"[{n}:v]fps=60[tx];[z][tx]overlay=0:0:shortest=1,setsar=1[v]"]
    run("ffmpeg", "-v", "error", "-y", *ins, "-loop", 1, "-t", f"{hl:.3f}", "-i", png, "-filter_complex", ";".join(fc), "-map", "[v]", *enc, f"{tmp}/h.mp4")
    run("ffmpeg", "-v", "error", "-y", "-ss", a.start, "-to", dur, "-i", a.src, "-vf", "fps=60,scale=1080:1920,setsar=1,fade=t=in:st=0:d=0.15:color=white", *enc, f"{tmp}/m.mp4")
    hl = probe(f"{tmp}/h.mp4")
    ac = [f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=0:enable='{on}'[mu]",
          f"[1:a]aformat=channel_layouts=stereo,volume=0:enable='not({on})'[be]",
          f"[mu][be]amix=inputs=2:normalize=0:duration=first,asplit={n+1}" + "".join(f"[a{i}]" for i in range(n + 1))]
    ac += [f"[a{i}]atrim={x}:{y},asetpts=PTS-STARTPTS[k{i}]" for i, (x, y) in enumerate(hooks)]
    ac += ["".join(f"[k{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1,loudnorm=I=-15:TP=-1.5,aresample=44100,apad,atrim=0:{hl:.4f}[h0]",
           f"[2:a]highpass=f=500,afade=t=in:d=0.25,afade=t=out:st=0.27:d=0.08,adelay={int((hl-.35)*1000)}:all=1,aformat=channel_layouts=stereo[wh]",
           "[h0][wh]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.9[ha]",
           f"[a{n}]atrim=start={a.start},asetpts=PTS-STARTPTS,alimiter=limit=0.9[ma]", "[ha][ma]concat=n=2:v=0:a=1[a]"]
    run("ffmpeg", "-v", "error", "-y", "-vn", "-t", dur, "-i", a.src, "-f", "lavfi", "-t", dur, "-i", "sine=f=1000:r=44100", "-f", "lavfi", "-t", 0.35, "-i", "anoisesrc=c=pink:r=44100:a=0.6",
        "-filter_complex", ";".join(ac), "-map", "[a]", f"{tmp}/a.wav")
    if a.music or a.fx:   # eigener Beat (duckt unter Stimmen) und Effekte
        run(sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sound.py"), tmp)
        T = probe(f"{tmp}/a.wav"); ins = ["-i", f"{tmp}/a.wav", "-i", f"{tmp}/beat.wav"]
        vol = a.music_vol if a.music else 0
        g = ["[0:a]asplit=2[v][k]", f"[1:a]aformat=channel_layouts=stereo,atrim=0:{T:.3f},volume={vol},afade=t=out:st={T-1:.3f}:d=1[b]",
             "[b][k]sidechaincompress=threshold=0.04:ratio=4:attack=15:release=350[bd]"]
        ev = [("boom", hl - .03)] if a.music else []
        for e in a.fx:
            nm, t = e.split("@"); ev.append((nm, hl + float(t) - a.start))
        for i, (nm, t) in enumerate(ev):
            if not 0 <= t < T: sys.exit(f"Effekt {nm} liegt ausserhalb des Clips.")
            ins += ["-i", f"{tmp}/{nm}.wav"]; g.append(f"[{i+2}:a]aformat=channel_layouts=stereo,volume=0.5,adelay={int(t*1000)}:all=1[e{i}]")
        g.append("[v][bd]" + "".join(f"[e{i}]" for i in range(len(ev))) + f"amix=inputs={len(ev)+2}:normalize=0:duration=first,alimiter=limit=0.9[a]")
        run("ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(g), "-map", "[a]", f"{tmp}/mix.wav"); os.replace(f"{tmp}/mix.wav", f"{tmp}/a.wav")
    open(f"{tmp}/l.txt", "w").write(f"file '{tmp}/h.mp4'\nfile '{tmp}/m.mp4'\n")
    run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", 0, "-i", f"{tmp}/l.txt", "-i", f"{tmp}/a.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", a.out)
    chk = os.path.splitext(a.out)[0] + "-check.jpg"
    run("ffmpeg", "-v", "error", "-y", "-t", 5, "-i", a.out, "-vf", "fps=3,scale=270:-1,tile=5x3", "-frames:v", 1, chk)
    print(f"{a.out}: {probe(a.out):.2f}s, {os.path.getsize(a.out)/1e6:.1f} MB, Kontrolle: {chk}")

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest="c", required=True)
q = s.add_parser("inspect"); q.add_argument("src"); q.add_argument("out")
q = s.add_parser("zoom"); q.add_argument("src"); q.add_argument("out"); q.add_argument("a", type=float); q.add_argument("b", type=float)
q = s.add_parser("build"); q.add_argument("src"); q.add_argument("out"); q.add_argument("--hook", action="append", required=True); q.add_argument("--start", type=float, default=0)
q.add_argument("--end", type=float); q.add_argument("--line1", required=True); q.add_argument("--line2", required=True); q.add_argument("--bleep", action="append", default=[]); q.add_argument("--music", action=argparse.BooleanOptionalAction, default=True); q.add_argument("--music-vol", type=float, default=0.32); q.add_argument("--fx", action="append", default=[]); q.add_argument("--text-y", type=int, default=812)
a = p.parse_args()
if a.c == "inspect": inspect(a.src, a.out)
elif a.c == "zoom": zoom(a.src, a.out, a.a, a.b)
else: build(a)
