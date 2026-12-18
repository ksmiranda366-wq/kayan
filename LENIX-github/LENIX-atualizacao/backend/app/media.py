"""Produção visual e audiovisual com ferramentas abertas: Pillow, FFmpeg e eSpeak NG."""
import ctypes, hashlib, io, json, math, os, random, re, shutil, subprocess, tempfile, textwrap, wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

FONTS = Path(__file__).parent / "fonts"
DISPLAY, BODY = str(FONTS / "display.ttf"), str(FONTS / "body.ttf")


def font(path, size):
    return ImageFont.truetype(path, size)


def hex2(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def is_hex(c):
    return bool(re.fullmatch(r"#?[0-9a-fA-F]{6}", str(c or "")))


def lum(c):
    v = [x / 255 for x in hex2(c)]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def contrast(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def hsl(h, s, l):
    import colorsys
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


MOODS = {"tecnologia": 215, "saude": 170, "alimentacao": 18, "restaurante": 18, "beleza": 335, "moda": 290, "juridico": 222, "financas": 158,
         "educacao": 255, "pet": 32, "imobiliaria": 200, "construcao": 28, "esporte": 140, "fitness": 8, "cafe": 24, "padaria": 34}


def palette(name, segment="", base=None):
    """Paleta reprodutível: parte da cor da marca, do segmento ou do nome, e corrige até ter contraste legível."""
    import colorsys
    from .memory import norm
    if is_hex(base):
        r, g, b = (x / 255 for x in hex2(base))
        h, _, s = colorsys.rgb_to_hls(r, g, b); h *= 360; s = max(.35, min(s, .9))
    else:
        h = next((v for k, v in MOODS.items() if k in norm(segment)), None)
        seed = int(hashlib.sha256(name.encode()).hexdigest(), 16)
        h = (h + seed % 25 - 12) if h is not None else seed % 360
        s = .68
    ink, paper, l = hsl(h, .45, .11), hsl(h, .30, .97), .46
    main = hsl(h, s, l) if not is_hex(base) else "#" + base.lstrip("#").upper()
    while not is_hex(base) and contrast(main, paper) < 4.5 and l > .15:
        l -= .02; main = hsl(h, s, l)
    return [{"nome": "Principal", "hex": main, "uso": "Símbolo, botões e títulos", "contraste_no_claro": round(contrast(main, paper), 1)},
            {"nome": "Destaque", "hex": hsl(h + 165, .75, .55), "uso": "Detalhes e chamadas, em pouca quantidade", "contraste_no_claro": round(contrast(hsl(h + 165, .75, .55), paper), 1)},
            {"nome": "Tinta", "hex": ink, "uso": "Textos e fundos escuros", "contraste_no_claro": round(contrast(ink, paper), 1)},
            {"nome": "Papel", "hex": paper, "uso": "Fundos claros", "contraste_no_claro": 1.0}]


def logo_svg(name, colors, variant=0):
    """Símbolo geométrico construído a partir da inicial e do nome (reprodutível), com assinatura em curvas."""
    seed = int(hashlib.sha256(f"{name}{variant}".encode()).hexdigest(), 16)
    main, acc, ink, paper = (c["hex"] for c in colors)
    ini = (re.findall(r"\w", name) or ["L"])[0].upper()
    k = (seed + variant) % 4
    frames = [f'<rect x="8" y="8" width="104" height="104" rx="{[8, 26, 52][seed % 3]}" fill="{main}"/>',
              f'<path d="M60 6 114 60 60 114 6 60Z" fill="{main}"/>',
              f'<path d="M8 60A52 52 0 0 1 60 8H112V60A52 52 0 0 1 60 112H8Z" fill="{main}"/>',
              f'<path d="M33 10H87L114 60 87 110H33L6 60Z" fill="{main}"/>']
    from fontTools.ttLib import TTFont
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.boundsPen import BoundsPen
    f = TTFont(DISPLAY); gs, cmap, upm = f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm

    def glyph(ch, x, y, size, fill):
        g = cmap.get(ord(ch))
        if not g:
            return "", size * .3
        pen = SVGPathPen(gs); gs[g].draw(pen); s = size / upm
        return f'<path transform="translate({x:.1f} {y:.1f}) scale({s:.4f} {-s:.4f})" d="{pen.getCommands()}" fill="{fill}"/>', gs[g].width * s
    bp = BoundsPen(gs); gs[cmap.get(ord(ini), cmap[ord("L")])].draw(bp)
    x0, y0, x1, y1 = bp.bounds; s = 58 / (y1 - y0) * upm
    letter, _ = glyph(ini, 60 - (x0 + x1) / 2 * s / upm, 60 + (y0 + y1) / 2 * s / upm, s, paper)
    a = seed % 4
    dot = f'<circle cx="{[98, 98, 22, 22][a]}" cy="{[22, 98, 98, 22][a]}" r="11" fill="{acc}" stroke="{paper}" stroke-width="4"/>'
    mark = frames[k] + letter + dot
    x, out = 140, ""
    for ch in name[:26]:
        p, w = glyph(ch, x, 80, 56, ink); out += p; x += w
    full = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {x + 12:.0f} 120" role="img"><title>{_esc(name)}</title>{mark}{out}</svg>'
    return {"simbolo": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" role="img"><title>{_esc(name)}</title>{mark}</svg>', "completo": full}


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def wrap(d, text, f, width):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) <= width or not cur:
                cur = t
            else:
                lines.append(cur); cur = w
        lines.append(cur)
    return lines


def fit(d, text, path, width, height, big, small=22, lead=1.12):
    for size in range(big, small - 1, -2):
        f = font(path, size); ls = wrap(d, text, f, width)
        if len(ls) * size * lead <= height and max((d.textlength(x, font=f) for x in ls), default=0) <= width:
            return f, ls, size
    f = font(path, small); ls = wrap(d, text, f, width)
    n = max(1, int(height / (small * lead)))
    return f, ls[:n], small


def clean(t):
    """Remove marcação e símbolos sem desenho na fonte."""
    t = re.sub(r"[*_#`>]+", "", t or "")
    return "".join(c for c in t if ord(c) < 0x2190 or c in "–—“”‘’…•€").strip()


def creative(title, sub="", cta="", colors=None, brand="", size=(1080, 1080), photo: bytes | None = None, seed=0) -> bytes:
    """Peça gráfica pronta (PNG) com hierarquia real de texto e cores da marca; usa foto de IA quando houver."""
    W, H = size; main, acc, ink, paper = (colors or palette(brand or title))[:4]
    main, acc, ink, paper = main["hex"], acc["hex"], ink["hex"], paper["hex"]
    title, sub, cta, brand = map(clean, (title, sub, cta, brand))
    rnd = random.Random(f"{title}{seed}")
    if photo:
        im = ImageOps.fit(Image.open(io.BytesIO(photo)).convert("RGB"), (W, H), Image.LANCZOS)
        mask = Image.linear_gradient("L").resize((W, H)).point(lambda v: min(235, int(v * 1.15)))
        im.paste(Image.new("RGB", (W, H), hex2(ink)), (0, 0), mask)
        fg = paper
    else:
        bg = rnd.choice([main, ink, paper]); fg = ink if bg == paper else paper
        im = Image.new("RGB", (W * 2, H * 2), hex2(bg)); d = ImageDraw.Draw(im)
        shade = main if bg != main else ink
        kind = rnd.randrange(3); m = min(W, H) * 2
        if kind == 0:
            r = m * .52; d.ellipse([W * 2 - r * 1.15, -r * .55, W * 2 + r * .85, r * 1.45], fill=hex2(shade))
            r2 = m * .13; d.ellipse([W * 2 - m * .62, m * .10, W * 2 - m * .62 + r2, m * .10 + r2], fill=hex2(acc))
        elif kind == 1:
            for i in range(5):
                y = i * m * .085; d.polygon([(W * 2, y), (W * 2, y + m * .05), (W * 2 - m * (.62 - i * .09), y + m * .05), (W * 2 - m * (.58 - i * .09), y)], fill=hex2(acc if i == 2 else shade))
        else:
            c = m * .155
            for i in range(4):
                for j in range(3):
                    x, y = W * 2 - (i + 1) * c, j * c
                    if rnd.random() < .72:
                        d.pieslice([x - (c if i % 2 else 0), y - (c if j % 2 else 0), x + c + (0 if i % 2 else c), y + c + (0 if j % 2 else c)], 0, 360, fill=hex2(rnd.choice([shade, shade, acc]))) if rnd.random() < .5 else d.rectangle([x, y, x + c, y + c], fill=hex2(rnd.choice([shade, acc])))
        im = im.resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(im); M = int(W * .075)
    big = int(min(W, H) * .125)
    f, ls, s = fit(d, title, DISPLAY, W - 2 * M, H * .34, big, 30, 1.06)
    bottom = H - M - (int(W * .09) if (cta or brand) else 0)
    fs, sl, ss = fit(d, sub, BODY, (W - 2 * M) * .92, H * .17, int(W * .042), 20, 1.35) if sub else (None, [], 0)
    y = bottom - len(sl) * ss * 1.35 - (ss * 1.0 if sl else 0) - len(ls) * s * 1.06
    for l in ls:
        d.text((M, y), l, font=f, fill=hex2(fg)); y += s * 1.06
    y += ss * 1.0
    for l in sl:
        d.text((M, y), l, font=fs, fill=hex2(fg)); y += ss * 1.35
    by = H - M - int(W * .035)
    if cta:
        fc = font(DISPLAY, int(W * .032)); tw = d.textlength(cta, font=fc); p = int(W * .022)
        d.rounded_rectangle([M, by - p * 1.1, M + tw + p * 2.4, by + W * .032 + p * 1.1], int(W * .012), fill=hex2(acc))
        d.text((M + p * 1.2, by - W * .004), cta, font=fc, fill=hex2(ink if contrast(acc, ink) > contrast(acc, paper) else paper))
    if brand:
        fb = font(DISPLAY, int(W * .030)); d.text((W - M - d.textlength(brand, font=fb), by), brand, font=fb, fill=hex2(fg))
    o = io.BytesIO(); im.save(o, "PNG"); return o.getvalue()


# ---------- narração ----------
def tts_engine():
    if shutil.which("espeak-ng"):
        return "espeak-ng"
    try:
        import espeakng_loader
        return "espeak-ng (biblioteca)" if Path(espeakng_loader.get_library_path()).exists() else ""
    except Exception:
        return ""


def narrate(text, out: Path, speed=158):
    """Voz sintética em português do Brasil. Devolve a duração em segundos."""
    text = clean(text)
    if shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-v", "pt-br", "-s", str(speed), "-p", "45", "-w", str(out), "--stdin"], input=text.encode(), check=True, timeout=60, capture_output=True)
    else:
        import espeakng_loader
        code = ("import ctypes,sys,wave,espeakng_loader as L\nl=ctypes.CDLL(L.get_library_path());p=L.get_data_path()\n"
                "r=l.espeak_Initialize(2,0,p.encode(),0)\nb=bytearray()\nF=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.POINTER(ctypes.c_short),ctypes.c_int,ctypes.c_void_p)\n"
                "def cb(w,n,e):\n  if w and n>0:b.extend(ctypes.string_at(w,n*2))\n  return 0\n"
                "c=F(cb);l.espeak_SetSynthCallback(c)\nassert l.espeak_SetVoiceByName(b'pt-br')==0\nl.espeak_SetParameter(1,int(sys.argv[2]),0)\n"
                "t=sys.stdin.buffer.read()\nl.espeak_Synth(t,len(t)+1,0,1,0,1,None,None);l.espeak_Synchronize()\n"
                "w=wave.open(sys.argv[1],'wb');w.setnchannels(1);w.setsampwidth(2);w.setframerate(r);w.writeframes(bytes(b));w.close()\n")
        import sys
        subprocess.run([sys.executable, "-c", code, str(out), str(speed)], input=text.encode(), check=True, timeout=60, capture_output=True)
    with wave.open(str(out)) as w:
        return w.getnframes() / w.getframerate()


def srt_time(t):
    ms = int(round(t * 1000)); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def subtitles(scenes):
    """Divide a fala de cada cena em legendas curtas, proporcionais ao tamanho do texto."""
    n, out, t = 1, [], 0.0
    for s in scenes:
        parts = textwrap.wrap(clean(s["fala"]), 42) or []
        parts = ["\n".join(parts[i:i + 2]) for i in range(0, len(parts), 2)]
        total, cur = sum(map(len, parts)) or 1, t + .15
        for p in parts:
            d = (s["dur"] - .45) * len(p) / total
            out.append(f"{n}\n{srt_time(cur)} --> {srt_time(cur + d)}\n{p}\n"); n += 1; cur += d
        t += s["dur"]
    return "\n".join(out)


LIGHT = os.getenv("LENIX_VIDEO_LEVE", "0") == "1"       # hospedagem gratuita: 540 px e 20 quadros por segundo


def ff(cmd, timeout=1500):
    r = subprocess.run((["nice", "-n", "10"] if shutil.which("nice") else []) + ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *cmd], capture_output=True, text=True, timeout=timeout)
    if r.returncode: raise RuntimeError("FFmpeg: " + r.stderr[-600:])


def render_video(scenes, colors, brand="", size=(720, 1280), voice=True, images=None, clips=None, clip_sound=True):
    """Cenas [{titulo, fala, texto}] -> MP4 com movimento, transições, narração e legenda embutida.
    Cada cena é renderizada separadamente e depois unida sem recodificar: cabe nos 512 MB do servidor gratuito.
    Devolve (mp4, srt, informações medidas no arquivo final)."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg não está instalado neste servidor.")
    W, H = (v * 3 // 4 for v in size) if LIGHT else size; W, H, fps = W // 2 * 2, H // 2 * 2, 20 if LIGHT else 25
    images, clips = images or {}, clips or {}; voice = voice and bool(tts_engine()); ink = colors[2]["hex"]
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); au = []
        for i, s in enumerate(scenes):
            clip = None; own = False
            if i in clips:
                clip = td / f"k{i}.mp4"; clip.write_bytes(clips[i]); m = probe(clip)
                if not m["largura"] or not m["duracao"]: raise RuntimeError(f"O clipe da cena {i + 1} não pôde ser lido.")
                own = clip_sound and m["audio"]
            dur = max(2.6, len(clean(s["fala"])) / 14)
            if own:
                dur = min(m["duracao"], 30); ff(["-i", str(clip), "-vn", "-t", f"{dur:.2f}", "-ar", "44100", "-ac", "2", str(td / f"v{i}.wav")])
            elif voice and clean(s["fala"]):
                dur = max(2.6, narrate(s["fala"], td / f"v{i}.wav") + .9)
            if clip and not own: dur = max(dur, min(m["duracao"], 30))
            s["dur"], s["som"] = round(dur * fps) / fps, own
            if not clip: base = Image.new("RGB", (W, H), hex2(ink)); base.paste(Image.open(io.BytesIO(creative(s["titulo"], s.get("texto", ""), "", colors, brand, (W, int(H * .84)), images.get(i), seed=i))), (0, 0)); base.save(td / f"s{i}.png"); del base
            (td / f"l{i}.srt").write_text(subtitles([s]), encoding="utf-8")
            esc = lambda q: str(q).replace("\\", "/").replace(":", "\\:").replace("'", "")
            d, style = s["dur"], "FontName=Onest,FontSize=10,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=1,Shadow=0,MarginV=14,Alignment=2"
            col = "0x" + ink.lstrip("#"); fades = (f",fade=in:st=0:d=0.35:color={col}" if i else "") + (f",fade=out:st={d - .25:.2f}:d=0.25:color={col}" if i < len(scenes) - 1 else "")
            vf = f"scale={int(W * 1.06) // 2 * 2}:-2,crop={W}:{H}:x='(iw-ow)*{'t' if i % 2 == 0 else f'({d:.2f}-t)'}/{d:.2f}':y='(ih-oh)/2',setsar=1{fades},subtitles=filename='{esc(td / f'l{i}.srt')}':fontsdir='{esc(FONTS)}':force_style='{style}',format=yuv420p"
            src = ["-threads", "1", "-loop", "1", "-framerate", str(fps), "-t", f"{d:.3f}", "-i", str(td / f"s{i}.png")]
            if clip:        # preenche o quadro, e congela o último quadro se a narração for mais longa que o clipe
                src = ["-threads", "1", "-i", str(clip)]; vf = f"fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,tpad=stop_mode=clone:stop_duration=30,trim=0:{d:.3f}" + vf[vf.index("setsar=1") + 8:]
            ff([*src, "-an", "-t", f"{d:.3f}", "-filter_threads", "1", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-x264-params", "rc-lookahead=10:threads=1", "-crf", "25", "-r", str(fps), "-video_track_timescale", "12800", str(td / f"c{i}.mp4")])
        (td / "lista.txt").write_text("".join(f"file 'c{i}.mp4'\n" for i in range(len(scenes))))
        total, out = sum(s["dur"] for s in scenes), td / "o.mp4"; cmd = ["-f", "concat", "-safe", "0", "-i", str(td / "lista.txt")]; t, fl = 0.0, []
        for i, s in enumerate(scenes):
            if (td / f"v{i}.wav").exists():
                cmd += ["-i", str(td / f"v{i}.wav")]; au.append(f"[a{i}]"); fl.append(f"[{len(au)}:a]adelay={int((t + (0 if s['som'] else .3)) * 1000)}:all=1[a{i}]")
            t += s["dur"]
        if au:
            fl.append(f"{''.join(au)}amix=inputs={len(au)}:normalize=0,apad,atrim=0:{total:.2f},loudnorm=I=-16:TP=-1.5[aout]"); cmd += ["-filter_complex", ";".join(fl), "-map", "0:v", "-map", "[aout]", "-c:a", "aac", "-b:a", "96k", "-ar", "44100"]
        ff([*cmd, "-c:v", "copy", "-t", f"{total:.2f}", "-movflags", "+faststart", str(out)])
        return out.read_bytes(), subtitles(scenes), probe(out)


def probe(path):
    """Confere o arquivo gerado de verdade: é a prova de que o vídeo existe."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height", "-of", "json", str(path)], capture_output=True, text=True, timeout=30)
    j = json.loads(r.stdout or "{}"); v = next((s for s in j.get("streams", []) if s["codec_type"] == "video"), {})
    return {"duracao": round(float(j.get("format", {}).get("duration", 0)), 1), "bytes": int(j.get("format", {}).get("size", 0)),
            "largura": v.get("width"), "altura": v.get("height"), "audio": any(s["codec_type"] == "audio" for s in j.get("streams", []))}
