#!/usr/bin/env python3
"""PDF 대본 -> 슬라이드 + 내레이션(Google Cloud TTS) -> MP4.

사용: python3 build.py [--preview]   (--preview: 음성 없이 예상 길이로 무음 영상)
"""
import base64, hashlib, json, os, subprocess, sys, wave, textwrap
from PIL import Image, ImageDraw, ImageFont
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from script_data import *

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
SLIDES = os.path.join(OUT, "slides")
AUDIO = os.path.join(OUT, "audio")
for d in (OUT, SLIDES, AUDIO):
    os.makedirs(d, exist_ok=True)

PREVIEW = "--preview" in sys.argv
W, H = 1920, 1080
SR = 24000
VOICE_KO = os.environ.get("VOICE_KO", "ko-KR-Chirp3-HD-Aoede")
VOICE_EN = os.environ.get("VOICE_EN", "en-US-Chirp3-HD-Aoede")
RATE = float(os.environ.get("TTS_RATE", "1.0"))

# ---------- 디자인 ----------
BG = (247, 245, 240)
INK = (27, 42, 65)
SUB = (110, 120, 135)
ACC = (232, 96, 60)
RED = (214, 69, 69)
GREEN = (38, 140, 90)
CARD = (255, 255, 255)
LINE = (225, 221, 212)
FB = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
_fc = {}


def F(size, bold=True):
    k = (size, bold)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FB if bold else FR, size, index=1)
    return _fc[k]


def tw(d, s, f):
    b = d.textbbox((0, 0), s, font=f)
    return b[2] - b[0]


def wrap(d, s, f, maxw):
    """단어(공백) 단위, 한글은 글자 단위까지 허용하는 줄바꿈."""
    out = []
    for para in s.split("\n"):
        cur = ""
        for word in para.split(" "):
            t = (cur + " " + word).strip()
            if tw(d, t, f) <= maxw:
                cur = t
                continue
            if cur:
                out.append(cur)
            cur = word
            while tw(d, cur, f) > maxw:  # 아주 긴 단어
                i = len(cur)
                while i > 1 and tw(d, cur[:i], f) > maxw:
                    i -= 1
                out.append(cur[:i]); cur = cur[i:]
        out.append(cur)
    return out


def text_block(d, xy, s, f, fill, maxw, gap=1.35, align="left", cx=None):
    x, y = xy
    lines = wrap(d, s, f, maxw)
    lh = int(f.size * gap)
    for ln in lines:
        if align == "center":
            d.text((cx - tw(d, ln, f) // 2, y), ln, font=f, fill=fill)
        else:
            d.text((x, y), ln, font=f, fill=fill)
        y += lh
    return y


def xmark(d, x, y, sz, c, w=14):
    d.line((x, y, x + sz, y + sz), fill=c, width=w)
    d.line((x + sz, y, x, y + sz), fill=c, width=w)


def rrect(d, box, r, fill=None, outline=None, width=1):
    d.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


def base(top_label=None, idx=None):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    # 상단 띠
    d.rectangle((0, 0, W, 8), fill=ACC)
    d.text((80, 40), "영어 이메일 첫 문장", font=F(30), fill=SUB)
    if top_label:
        d.text((W - 80 - tw(d, top_label, F(30)), 40), top_label, font=F(30), fill=SUB)
    if idx is not None:  # 진행 점
        n = 10
        x0 = W // 2 - (n * 34) // 2
        for i in range(n):
            c = ACC if i == idx else (LINE if i > idx else (240, 180, 160))
            d.ellipse((x0 + i * 34, 52, x0 + i * 34 + 16, 68), fill=c)
    return im, d


CAP_TOP = 890


def caption(im, s):
    if not s:
        return im
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    f = F(44)
    lines = wrap(od, s, f, W - 360)
    lh = 62
    hgt = lh * len(lines) + 36
    y0 = H - 50 - hgt
    w = max(tw(od, l, f) for l in lines) + 80
    rrect(od, (W // 2 - w // 2, y0, W // 2 + w // 2, y0 + hgt), 18, fill=(20, 28, 42, 225))
    y = y0 + 16
    for l in lines:
        od.text((W // 2 - tw(od, l, f) // 2, y), l, font=f, fill=(255, 255, 255, 255))
        y += lh
    return Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")


# ---------- 슬라이드 ----------
def s_cover(sub=True):
    im, d = base("T01")
    d.text((W // 2 - tw(d, "BUSINESS EMAIL", F(36)) // 2, 340), "BUSINESS EMAIL", font=F(36), fill=ACC)
    y = text_block(d, (0, 410), TITLE, F(104), INK, W - 300, align="center", cx=W // 2)
    if sub:
        rrect(d, (W // 2 - 300, y + 30, W // 2 + 300, y + 130), 50, fill=INK)
        d.text((W // 2 - tw(d, SUBTITLE, F(52)) // 2, y + 48), SUBTITLE, font=F(52), fill=(255, 255, 255))
    return im


def s_expr(i, e):
    im, d = base(f"{i + 1:02d} / 10", i)
    d.text((160, 170), f"{i + 1:02d}", font=F(150), fill=ACC)
    d.text((160, 360), e["tag"], font=F(46), fill=SUB)
    y = 440
    for ln in e["head"].split("\n"):
        y = text_block(d, (160, y), ln, F(88), INK, W - 320, gap=1.25)
    y += 30
    f = F(48)
    lines = wrap(d, e["caption"], f, W - 420)
    hgt = 70 * len(lines) + 50
    rrect(d, (160, y, W - 160, y + hgt), 24, fill=CARD, outline=LINE, width=3)
    d.rectangle((160, y + 20, 172, y + hgt - 20), fill=ACC)
    yy = y + 25
    for l in lines:
        d.text((220, yy), l, font=f, fill=INK)
        yy += 70
    return im


def email_window(d, box, title):
    x0, y0, x1, y1 = box
    rrect(d, box, 22, fill=CARD, outline=LINE, width=3)
    d.rounded_rectangle((x0, y0, x1, y0 + 64), 22, fill=(236, 233, 225))
    d.rectangle((x0, y0 + 40, x1, y0 + 64), fill=(236, 233, 225))
    for k, c in enumerate([(237, 106, 94), (245, 191, 79), (98, 197, 84)]):
        d.ellipse((x0 + 28 + k * 34, y0 + 22, x0 + 48 + k * 34, y0 + 42), fill=c)
    d.text((x0 + 150, y0 + 14), title, font=F(30, False), fill=SUB)


def s_examples(i, e, hi):
    im, d = base(f"{i + 1:02d} / 10", i)
    d.text((160, 120), "예문", font=F(54), fill=ACC)
    d.text((300, 132), e["head"].replace("\n", "  /  "), font=F(38, False), fill=SUB)
    box = (160, 230, W - 160, 850)
    email_window(d, box, "새 메일 작성")
    n = len(e["examples"])
    y = 330 if n == 2 else 420
    for k, (en, ko) in enumerate(e["examples"]):
        on = k == hi
        ce = INK if on else (190, 195, 205)
        ck = SUB if on else (205, 208, 214)
        if on:
            d.rectangle((215, y + 8, 225, y + 70), fill=ACC)
        y = text_block(d, (260, y), en, F(54), ce, W - 560, gap=1.3)
        y = text_block(d, (260, y + 6), "→ " + ko, F(40, False), ck, W - 560, gap=1.35)
        y += 50
    return im


def s_mistake(i, e, show_right):
    im, d = base(f"{i + 1:02d} / 10", i)
    d.text((160, 120), "흔한 실수", font=F(54), fill=ACC)
    # 틀린 표현
    rrect(d, (160, 230, W - 160, 470), 24, fill=(253, 238, 236), outline=(240, 200, 196), width=3)
    xmark(d, 220, 300, 90, RED)
    y = 290 if "\n" not in e["wrong"] else 260
    ys = 300
    for ln in wrap(d, e["wrong"], F(56), W - 640):
        d.text((370, ys), ln, font=F(56), fill=RED)
        wdt = tw(d, ln, F(56))
        d.line((370, ys + 42, 370 + wdt, ys + 42), fill=RED, width=5)
        ys += 76
    # 바른 표현
    rrect(d, (160, 510, W - 160, 790), 24,
          fill=(232, 245, 237) if show_right else (240, 240, 238),
          outline=(180, 220, 195) if show_right else LINE, width=3)
    if show_right:
        d.ellipse((215, 600, 305, 690), outline=GREEN, width=14)
        rl = e["right"].split("\n")
        ys = 585 if len(rl) == 1 else 555
        for ln in rl:
            ys = text_block(d, (370, ys), ln, F(56), GREEN, W - 640, gap=1.3)
    else:
        d.text((W // 2 - tw(d, "?", F(110)) // 2, 570), "?", font=F(110), fill=(190, 190, 190))
    if e.get("note") and show_right:
        text_block(d, (170, 815), "참고  " + e["note"], F(34, False), SUB, W - 340)
    return im


def s_summary(hl=None):
    im, d = base("오늘 표현 요약")
    d.text((160, 110), "오늘 표현 요약", font=F(60), fill=INK)
    for k, s in enumerate(SUMMARY_LIST):
        col, row = divmod(k, 5)
        x = 160 + col * 820
        y = 240 + row * 125
        on = hl is None or k in hl
        rrect(d, (x, y, x + 780, y + 105), 18, fill=CARD if on else (240, 238, 233),
              outline=ACC if (hl and k in hl) else LINE, width=3)
        d.text((x + 30, y + 28), f"{k + 1:02d}", font=F(40), fill=ACC if on else (210, 200, 195))
        f = F(34)
        t = s
        while tw(d, t, f) > 640:
            f = F(f.size - 2)
        d.text((x + 110, y + 52 - f.size // 2 - 4), t, font=f, fill=INK if on else (190, 195, 205))
    return im


def s_dont():
    im, d = base("오늘부터 쓰지 마세요")
    d.text((W // 2 - tw(d, "오늘부터 쓰지 마세요", F(72)) // 2, 150), "오늘부터 쓰지 마세요", font=F(72), fill=INK)
    items = [("discuss about", "discuss"), ("Regarding to", "Regarding"), ("I send this email", "I'm writing to")]
    for k, (bad, good) in enumerate(items):
        y = 320 + k * 170
        rrect(d, (260, y, W - 260, y + 140), 24, fill=CARD, outline=LINE, width=3)
        xmark(d, 330, y + 45, 50, RED)
        d.text((410, y + 34), bad, font=F(58), fill=RED)
        d.line((410, y + 77, 410 + tw(d, bad, F(58)), y + 77), fill=RED, width=5)
        d.text((1080, y + 34), "→  " + good, font=F(58), fill=GREEN)
    return im


def s_next():
    im, d = base("다음 주 예고")
    d.text((W // 2 - tw(d, "NEXT WEEK  ·  T02", F(40)) // 2, 230), "NEXT WEEK  ·  T02", font=F(40), fill=ACC)
    y = text_block(d, (0, 320), "'확인 부탁드립니다'를 영어로?", F(90), INK, W - 300, align="center", cx=W // 2)
    text_block(d, (0, y + 20), "한국인이 가장 많이 틀리는 이메일 표현", F(52, False), SUB, W - 300, align="center", cx=W // 2)
    rrect(d, (W // 2 - 220, 680, W // 2 + 220, 790), 55, fill=(220, 50, 40))
    d.text((W // 2 - tw(d, "구독하기", F(52)) // 2, 702), "구독하기", font=F(52), fill=(255, 255, 255))
    return im


# ---------- 세그먼트 구성 ----------
# 각 세그먼트: slide(이미지 생성 함수), voice, text(TTS), cap(화면 아래 자막), pre/post(무음 초)
segs = []


SEC = [0]


def add(slide, voice, text, cap=None, pre=0.0, post=0.35, slide_key=None):
    segs.append(dict(slide=slide, key=slide_key, voice=voice, text=text, cap=cap, pre=pre, post=post, sec=SEC[0]))


cover = lambda: s_cover()
add(cover, None, None, pre=0, post=2.0, slide_key="cover")
for t in OPENING:
    add(cover, "ko", t, cap=t, slide_key="cover")

for i, e in enumerate(EXPRESSIONS):
    SEC[0] = i + 1
    ex = (lambda i=i, e=e: s_expr(i, e))
    first = True
    for t in e["narr"]:
        add(ex, "ko", t, cap=t, pre=0.6 if first else 0, slide_key=f"e{i}")
        first = False
    for k, (en, ko) in enumerate(e["examples"]):
        sl = (lambda i=i, e=e, k=k: s_examples(i, e, k))
        add(sl, "en", en, pre=0.6 if k == 0 else 0.3, post=0.5, slide_key=f"x{i}_{k}")
        add(sl, "ko", ko, post=0.8, slide_key=f"x{i}_{k}")
    add((lambda i=i, e=e: s_mistake(i, e, False)), None, None, post=1.6, slide_key=f"m{i}a")
    add((lambda i=i, e=e: s_mistake(i, e, True)), "en", e.get("right_tts", e["right"]),
        post=2.4 if e.get("note") else 1.6, slide_key=f"m{i}b")

SEC[0] = 11
hl_map = [None, [0, 1], [2, 3], [5, 6]]
for t, hl in zip(CLOSING_SUMMARY, hl_map):
    add((lambda hl=hl: s_summary(hl)), "ko", t, cap=t, pre=0.6 if hl is None else 0, slide_key=f"sum{hl}")
for t in CLOSING_DONT:
    add(s_dont, "ko", t, cap=t, pre=0.4, post=1.0, slide_key="dont")
for t in CLOSING_NEXT:
    add(s_next, "ko", t, cap=t, slide_key="next")
segs[-1]["post"] = 3.0


# ---------- TTS ----------
def tts(text, voice):
    lang = voice[:5]
    key = hashlib.sha1(f"{voice}|{RATE}|{text}".encode()).hexdigest()[:16]
    path = os.path.join(AUDIO, f"{key}.wav")
    if os.path.exists(path):
        return path
    body = {"input": {"text": text},
            "voice": {"languageCode": lang, "name": voice},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": SR, "speakingRate": RATE}}
    req = urllib.request.Request("https://texttospeech.googleapis.com/v1/text:synthesize",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = base64.b64decode(json.load(r)["audioContent"])
    with open(path, "wb") as f:
        f.write(data)
    return path


def read_pcm(path):
    with wave.open(path) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1
        return w.readframes(w.getnframes())


def est(text, voice):
    return len(text) / (7.0 if voice == "ko" else 14.0)


# ---------- 외부 음성 파일 ----------
# --audio-dir DIR : DIR/00.* ~ 11.* (장별 음성 파일 12개)를 문장 사이 쉼으로 잘라 세그먼트에 맞춤
SECTION_NAMES = ["오프닝"] + [f"표현 {i:02d}" for i in range(1, 11)] + ["마무리"]
AUDIO_DIR = sys.argv[sys.argv.index("--audio-dir") + 1] if "--audio-dir" in sys.argv else None


def write_script_txt(path):
    with open(path, "w") as f:
        f.write(f"{TITLE} - 내레이션 대본 (장별 음성 파일 12개)\n")
        f.write("파일 이름: 00.mp3(오프닝), 01.mp3~10.mp3(표현), 11.mp3(마무리)\n")
        f.write("한 줄 = 한 문장입니다. 문장 사이에 0.5초 이상 쉼을 넣어 주세요.\n")
        f.write("[EN] 줄은 영어 예문입니다(영어 목소리로 읽으면 더 좋습니다).\n")
        for k, name in enumerate(SECTION_NAMES):
            f.write(f"\n===== {k:02d}.mp3 ({name}) =====\n")
            for sg in segs:
                if sg["sec"] == k and sg["voice"]:
                    f.write(("[EN] " if sg["voice"] == "en" else "") + sg["text"] + "\n")


def load_pcm(path):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return raw


def split_section(raw, n, texts):
    """가장 긴 쉼 n-1곳에서 잘라 n개 조각으로 나눈다."""
    import array
    a = array.array("h", raw)
    win = int(SR * 0.02)
    lv = [max(abs(x) for x in a[i:i + win]) if a[i:i + win] else 0 for i in range(0, len(a), win)]
    peak = max(lv) or 1
    th = peak * 0.04
    voiced = [v > th for v in lv]
    first = voiced.index(True); last = len(voiced) - 1 - voiced[::-1].index(True)
    gaps, i = [], first
    while i <= last:
        if not voiced[i]:
            j = i
            while j <= last and not voiced[j]:
                j += 1
            gaps.append((j - i, i, j))
            i = j
        else:
            i += 1
    if len(gaps) < n - 1:
        raise SystemExit(f"쉼이 {len(gaps)}곳뿐이라 {n}문장으로 나눌 수 없습니다. 문장 사이 쉼을 늘려 주세요.")
    cuts = sorted(gaps, key=lambda g: -g[0])[:n - 1]
    cuts.sort(key=lambda g: g[1])
    bounds = [first] + [x for g in cuts for x in (g[1], g[2])] + [last + 1]
    pieces = []
    for k in range(n):
        s0 = max(0, bounds[2 * k] - 2) * win; s1 = min(len(lv), bounds[2 * k + 1] + 3) * win
        pieces.append(raw[s0 * 2:s1 * 2])
    # 길이 비율 점검(글자 수와 크게 어긋나면 경고)
    tot_t = sum(len(t) for t in texts); tot_a = sum(len(p) for p in pieces)
    for t, p in zip(texts, pieces):
        r = (len(p) / tot_a) / (len(t) / tot_t)
        if r < 0.4 or r > 2.5:
            print(f"  경고: 길이가 어긋나 보입니다 → {t[:30]}")
    return pieces


external = {}
ASR_DIR = os.environ.get("ASR_MODEL_DIR")  # SenseVoice 모델 폴더가 있으면 음성 인식으로 정렬
if AUDIO_DIR:
    import glob
    for k, name in enumerate(SECTION_NAMES):
        fs = sorted(glob.glob(os.path.join(AUDIO_DIR, f"{k:02d}.*")))
        if not fs:
            raise SystemExit(f"{AUDIO_DIR}/{k:02d}.* ({name}) 파일이 없습니다.")
        idx = [j for j, sg in enumerate(segs) if sg["sec"] == k and sg["voice"]]
        print(f"{k:02d} {name}: {len(idx)}문장")
        texts = [segs[j]["text"] for j in idx]
        raw = load_pcm(fs[0])
        if ASR_DIR:
            import align
            pieces, rep = align.split(raw, SR, texts, [est(t, segs[j]["voice"]) for t, j in zip(texts, idx)], ASR_DIR)
            for sim, t, h in rep:
                if sim < 0.6:
                    print(f"  확인 필요({sim:.2f}): {t[:28]}  ←  인식: {h[:40]}")
        else:
            pieces = split_section(raw, len(idx), texts)
        for j, p in zip(idx, pieces):
            external[j] = p

if "--script-only" in sys.argv:
    write_script_txt(os.path.join(HERE, "narration_script.txt"))
    raise SystemExit("narration_script.txt 작성 완료")

# ---------- 조립 ----------
pcm = bytearray()
concat = []
srt = []
t = 0.0
FPS = 30


def silence(sec):
    return b"\x00\x00" * int(SR * sec)


def tc(s):
    h, r = divmod(s, 3600); m, r = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(r):02d},{int((r % 1) * 1000):03d}"


rendered = {}
for n, sg in enumerate(segs):
    if sg["voice"]:
        if n in external:
            clip = external[n]
        elif PREVIEW:
            clip = silence(est(sg["text"], sg["voice"]))
        else:
            v = VOICE_KO if sg["voice"] == "ko" else VOICE_EN
            clip = read_pcm(tts(sg["text"], v))
    else:
        clip = b""
    chunk = silence(sg["pre"]) + clip + silence(sg["post"])
    dur = len(chunk) / 2 / SR
    # 프레임 경계에 맞춰 누적 오차 제거
    start_f = round(t * FPS)
    end_f = round((t + dur) * FPS)
    pcm += chunk
    ck = (sg["key"], sg["cap"])
    if ck not in rendered:
        img = caption(sg["slide"](), sg["cap"])
        p = os.path.join(SLIDES, f"{len(rendered):03d}.png")
        img.save(p)
        rendered[ck] = p
    concat.append((rendered[ck], (end_f - start_f) / FPS))
    if sg["cap"] or sg["voice"]:
        srt.append((t + sg["pre"], t + sg["pre"] + len(clip) / 2 / SR, sg["text"]))
    t += dur

wav_path = os.path.join(OUT, "narration.wav")
with wave.open(wav_path, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(bytes(pcm))

lst = os.path.join(OUT, "slides.txt")
with open(lst, "w") as f:
    for p, dsec in concat:
        f.write(f"file '{p}'\nduration {dsec:.4f}\n")
    f.write(f"file '{concat[-1][0]}'\n")

with open(os.path.join(OUT, "subtitles.srt"), "w") as f:
    for k, (a, b, s) in enumerate(srt, 1):
        f.write(f"{k}\n{tc(a)} --> {tc(b)}\n{s}\n\n")

# 썸네일
th = Image.new("RGB", (1280, 720), INK)
d = ImageDraw.Draw(th)
d.rectangle((0, 0, 1280, 14), fill=ACC)
d.text((80, 90), "영어 이메일", font=F(70), fill=(255, 255, 255))
d.text((80, 190), "첫 줄이 반이다", font=F(130), fill=(255, 214, 102))
rrect(d, (80, 400, 760, 500), 20, fill=ACC)
d.text((110, 412), "이메일 첫 문장 10개", font=F(60), fill=(255, 255, 255))
d.text((80, 560), "× I send this email", font=F(52), fill=(255, 140, 130))
d.text((80, 630), "○ I'm writing to ~", font=F(52), fill=(140, 225, 170))
th.save(os.path.join(OUT, "thumbnail.png"))

name = "preview_silent.mp4" if PREVIEW else "T01_영어이메일_첫문장.mp4"
mp4 = os.path.join(OUT, name)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                "-i", wav_path, "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264",
                "-preset", "medium", "-crf", "20", "-tune", "stillimage",
                "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest",
                "-movflags", "+faststart", mp4], check=True)
print(f"segments={len(segs)} slides={len(rendered)} duration={t:.1f}s -> {mp4}")
