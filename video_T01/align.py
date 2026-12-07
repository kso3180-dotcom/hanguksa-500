"""음성 인식(SenseVoice, sherpa-onnx)으로 장별 음성을 대본 문장 단위로 나누기.

쉼(무음)으로 작은 조각을 만든 뒤, 각 조각을 받아 적고,
대본 문장과 글자가 가장 잘 맞게 연속된 조각들을 묶는다(동적 계획법).
"""
import array, difflib, math, os, re
import numpy as np

_rec = None


def recognizer(model_dir):
    global _rec
    if _rec is None:
        import sherpa_onnx
        _rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=os.path.join(model_dir, "model.int8.onnx"),
            tokens=os.path.join(model_dir, "tokens.txt"),
            num_threads=8, use_itn=True, language="auto")
    return _rec


def norm(s):
    return re.sub(r"[^0-9a-z가-힣]", "", s.lower())


def units(raw, sr, min_gap=0.12):
    a = array.array("h", raw)
    win = int(sr * 0.02)
    lv = [max(map(abs, a[i:i + win])) for i in range(0, len(a) - win, win)]
    th = max(lv) * 0.04
    v = [x > th for x in lv]
    first = v.index(True); last = len(v) - 1 - v[::-1].index(True)
    cuts, i = [], first
    while i <= last:
        if not v[i]:
            j = i
            while j <= last and not v[j]:
                j += 1
            if (j - i) * 0.02 >= min_gap:
                cuts.append((i, j))
            i = j
        else:
            i += 1
    bounds = [first] + [x for c in cuts for x in c] + [last + 1]
    return [(bounds[2 * k] * win, bounds[2 * k + 1] * win) for k in range(len(bounds) // 2)]


def split(raw, sr, texts, est, model_dir):
    """raw: s16le mono, texts: 대본 문장 n개, est: 문장별 예상 길이(초). 조각 n개(bytes) 반환."""
    rec = recognizer(model_dir)
    us = units(raw, sr)
    n, m = len(texts), len(us)
    if m < n:
        raise SystemExit(f"쉼으로 나눈 조각이 {m}개뿐이라 {n}문장으로 나눌 수 없습니다.")
    hyp = []
    for s0, s1 in us:
        pad = int(sr * 0.1)
        x = np.frombuffer(raw[max(0, s0 - pad) * 2:(s1 + pad) * 2], dtype="<i2").astype(np.float32) / 32768
        st = rec.create_stream(); st.accept_waveform(sr, x); rec.decode_stream(st)
        hyp.append(norm(st.result.text))
    dur = [(s1 - s0) / sr for s0, s1 in us]
    gap = [(us[k + 1][0] - us[k][1]) / sr for k in range(m - 1)]  # 조각 k 뒤의 쉼
    scale = sum(dur) / sum(est)
    ref = [norm(t) for t in texts]

    def cost(j, a, b):  # 문장 j <- 조각 a..b-1
        h = "".join(hyp[a:b])
        sim = difflib.SequenceMatcher(None, h, ref[j], autojunk=False).ratio()
        d = sum(dur[a:b]) + 0.2 * (b - a - 1)
        c = (1 - sim) + 0.15 * abs(math.log(max(d, 0.1) / (est[j] * scale)))
        if b < m:  # 문장 끝을 긴 쉼에 둘수록 유리
            c -= 0.4 * min(gap[b - 1], 1.2)
        return c

    INF = float("inf")
    dp = [[INF] * (n + 1) for _ in range(m + 1)]
    bk = [[0] * (n + 1) for _ in range(m + 1)]
    dp[0][0] = 0
    for j in range(1, n + 1):
        for i in range(j, m - (n - j) + 1):
            for a in range(j - 1, i):
                if dp[a][j - 1] < INF:
                    c = dp[a][j - 1] + cost(j - 1, a, i)
                    if c < dp[i][j]:
                        dp[i][j], bk[i][j] = c, a
    groups, i = [], m
    for j in range(n, 0, -1):
        a = bk[i][j]; groups.append((a, i)); i = a
    groups.reverse()
    pieces, report = [], []
    for j, (a, b) in enumerate(groups):
        s0 = max(0, us[a][0] - int(sr * 0.04)); s1 = min(len(raw) // 2, us[b - 1][1] + int(sr * 0.06))
        pieces.append(raw[s0 * 2:s1 * 2])
        sim = difflib.SequenceMatcher(None, "".join(hyp[a:b]), ref[j], autojunk=False).ratio()
        report.append((sim, texts[j], "".join(hyp[a:b])))
    return pieces, report
