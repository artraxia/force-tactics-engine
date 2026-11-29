"""Cantos da bardo (voz feminina sintetizada, sabor celta antigo). Mesmo motor dos efeitos (tools/sfx16.py).

    python tools/chant16.py              # gera em assets/sfx/<nome>_<k>.ogg
    python tools/chant16.py --preview    # gera em previews/cantos/<nome>.wav para ouvir antes

Voz: pulso glotal com vibrato e 4 formantes de soprano (vogais a, e, i, o, u), legato entre as notas e
consoantes suaves (r batido, l, n, m). Silabas inventadas com sonoridade celta ("o-ro, a-lu-in"): soam como
um canto antigo, sem formar palavras. Melodias no modo dorico; harpa (corda dedilhada), bordao de gaita e
eco de salao de pedra.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from music16 import SR, TWO_PI  # noqa: E402
from sfx16 import env_exp, noise, secs, svf, thump  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets/sfx"
VARIANTS = (1.0, 0.97, 1.03)

# formantes de voz feminina cantada (Hz) e larguras relativas
VOWELS = {"a": (850, 1220, 2810, 3800), "e": (560, 2000, 2800, 3900), "i": (330, 2700, 3300, 4100),
          "o": (520, 920, 2700, 3700), "u": (380, 870, 2600, 3600), "m": (260, 1200, 2500, 3400)}
GAINS = (1.0, 0.55, 0.28, 0.12)

# notas (modo dorico de re)
N = {"A3": 220.0, "C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.0, "A4": 440.0,
     "B4": 493.88, "C5": 523.25, "D5": 587.33, "E5": 659.25, "F5": 698.46}


def _sing(notes, p: float, seed: int, breath: float = 0.12, vib: float = 0.016) -> np.ndarray:
    """notes = [(silaba, nota, duracao)]; silaba = consoante opcional + vogal (ex.: "ro", "a", "lin")."""
    total = sum(d for _, _, d in notes)
    n = secs(total + 0.05)
    f0 = np.zeros(n)
    form = np.zeros((4, n))
    amp = np.zeros(n)
    i = 0
    prev_f, prev_v = None, None
    for syl, note, dur in notes:
        m = secs(dur)
        f = N[note] * p
        vowel = next((c for c in reversed(syl) if c in "aeiou"), "a")
        tail_n = syl.endswith("n") or syl.endswith("m")
        k = np.linspace(0, 1, m)
        glide = np.clip(k / 0.12, 0, 1) if prev_f else np.ones(m)          # portamento da nota anterior
        start_f = prev_f if prev_f else f
        f0[i:i + m] = start_f + (f - start_f) * (glide * glide * (3 - 2 * glide))
        target = np.array(VOWELS[vowel], dtype=float)
        if f > target[0] * 0.9:                                            # soprano: F1 acompanha a nota
            target[0] = f * 1.1
        src = np.array(VOWELS[prev_v], dtype=float) if prev_v else target
        if syl[0] in "lrnm":                                               # consoante: parte de um "l/n" fechado
            src = np.array(VOWELS["m"] if syl[0] in "nm" else (320, 1300, 2600, 3500), dtype=float)
        mv = np.clip(k / 0.18, 0, 1)
        for j in range(4):
            form[j, i:i + m] = src[j] + (target[j] - src[j]) * mv
        if tail_n:                                                          # fecha em "n/m" no fim da silaba
            close = np.clip((k - 0.7) / 0.3, 0, 1)
            for j in range(4):
                form[j, i:i + m] += (VOWELS["m"][j] - form[j, i:i + m]) * close
        a = np.ones(m)
        if syl[0] == "r":                                                   # r batido: queda rapida de volume
            a *= 1 - 0.7 * np.exp(-((k * dur) / 0.02) ** 2)
        ramp = np.clip(k * dur / 0.04, 0, 1)                                # rearticulacao suave (sem estalo):
        a *= (0.45 if prev_f else 0.0) + (0.55 if prev_f else 1.0) * (0.5 - 0.5 * np.cos(np.pi * ramp))
        amp[i:i + m] = a
        prev_f, prev_v = f, vowel
        i += m
    amp[i:] = 0
    amp = svf(amp, 60, 0.7, "lp")                                           # envelope sem degraus
    end = secs(0.25)
    amp[max(0, i - end):i] *= np.linspace(1, 0.0, min(end, i))           # ultima nota se desfaz
    rng = np.random.default_rng(seed)
    t = np.arange(n) / SR
    vib_amt = vib * np.clip(t / 0.35, 0, 1)                                 # vibrato entra devagar
    jitter = 1 + svf(rng.normal(0, 1, n), 20, 0.7, "lp") * 0.004
    ph = TWO_PI * np.cumsum(f0 * (1 + vib_amt * np.sin(TWO_PI * 5.4 * t)) * jitter) / SR
    glot = np.zeros(n)
    for h in range(1, 30):                                                  # pulso glotal suave (voz limpa)
        glot += np.sin(h * ph) / h ** 1.35
    out = np.zeros(n)
    for j in range(4):                                                      # formantes deslizando no tempo
        out += svf(glot, form[j], 7 + 2 * j, "bp") * GAINS[j]
    out /= 1.5
    air = svf(noise(n, seed + 3), 5000, 0.8, "bp") * breath                # sopro / ar da voz
    return (out + air * (0.3 + 0.7 * amp)) * amp


def _harp(note: str, p: float, dur: float = 1.2, seed: int = 0) -> np.ndarray:
    """Corda dedilhada (Karplus-Strong)."""
    f = N[note] * p / 2
    period = max(2, int(SR / f))
    rng = np.random.default_rng(seed)
    buf = rng.uniform(-1, 1, period)
    n = secs(dur)
    out = np.zeros(n)
    for i in range(n):
        v = buf[i % period]
        out[i] = v
        buf[i % period] = 0.5 * (v + buf[(i + 1) % period]) * 0.996
    return svf(out, 2500, 0.7, "lp") * env_exp(n, dur * 0.45, 0.002)


def _drone(notes, p: float, dur: float) -> np.ndarray:
    """Bordao de gaita: dente de serra filtrado na tonica e na quinta, com leve batimento."""
    n = secs(dur)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for note, g in notes:
        f = N[note] * p / 2
        for det in (1.0, 1.003):
            out += g * (2 * ((f * det * t) % 1) - 1)
    env = np.clip(t / 0.25, 0, 1) * np.clip((dur - t) / 0.4, 0, 1)
    return svf(out, 900, 0.9, "lp") * env * 0.35


def _hall(x: np.ndarray, wet: float = 0.35, tail: float = 0.9) -> np.ndarray:
    """Salao de pedra: reflexoes iniciais + cauda difusa (pentes com realimentacao)."""
    out = np.concatenate([x, np.zeros(secs(tail))])
    dry = out.copy()
    for d, g in ((0.023, 0.45), (0.041, 0.35), (0.067, 0.28), (0.097, 0.2)):
        k = secs(d)
        out[k:] += dry[:-k] * g * wet
    for d, fb in ((0.0297, 0.72), (0.0371, 0.70), (0.0411, 0.68), (0.0437, 0.66)):
        k = secs(d)
        comb = dry.copy()
        for i in range(k, len(comb), k):
            comb[i:i + k] += comb[i - k:i][:len(comb[i:i + k])] * fb
        out += svf(comb, 3500, 0.7, "lp") * wet * 0.12
    return out


def _place(dst: np.ndarray, src: np.ndarray, at_s: float) -> None:
    k = secs(at_s)
    m = min(len(src), len(dst) - k)
    if m > 0:
        dst[k:k + m] += src[:m]


def song(p, s):             # Rosc Catha: canto de batalha que sobe e se firma na tonica alta (voz + harpa)
    voice = _sing([("o", "A4", 0.22), ("ro", "G4", 0.16), ("a", "A4", 0.2), ("lu", "C5", 0.2), ("in", "D5", 0.62)],
                  p, s)
    mix = np.zeros(len(voice) + secs(1.2))       # folga: a harpa soa ate o fim, sem corte
    _place(mix, voice, 0.0)
    for j, (note, t0) in enumerate((("D4", 0.0), ("A4", 0.12), ("D5", 0.24), ("F5", 0.8), ("A4", 0.95))):
        _place(mix, _harp(note, p, 1.0, s + j) * 0.5, t0)
    return _hall(mix, 0.32)


def bard_dance(p, s):       # Danca do Bardo: ritmo saltitante (6/8) com bodhran e harpa
    beat = 0.14
    voice = _sing([("la", "D5", beat * 2), ("li", "C5", beat), ("la", "A4", beat * 2), ("lo", "C5", beat),
                   ("e", "D5", beat * 2), ("la", "E5", beat), ("i", "D5", beat * 3)], p, s, breath=0.08, vib=0.01)
    mix = np.zeros(len(voice) + secs(0.8))
    _place(mix, voice, 0.0)
    for j in range(5):                                                      # bodhran: tum . . tum . tum
        _place(mix, thump(140 * p, 70 * p, 0.12, 0.05) * 0.55, j * beat * 3)
        _place(mix, thump(220 * p, 120 * p, 0.06, 0.02) * 0.3, j * beat * 3 + beat * 2)
    for j, note in enumerate(("D4", "F4", "A4", "D5", "A4", "F4")):
        _place(mix, _harp(note, p, 0.6, s + j) * 0.35, j * beat * 1.5)
    return _hall(mix, 0.25, 0.6)


def healing_chant(p, s):    # canto de cura: lento e suave, duas vozes em tercas sobre o bordao
    low = [("a", "F4", 0.5), ("e", "G4", 0.45), ("o", "A4", 0.55), ("mm", "F4", 0.6)]
    high = [("a", "A4", 0.5), ("e", "B4", 0.45), ("o", "C5", 0.55), ("mm", "A4", 0.6)]
    v1 = _sing(low, p, s, breath=0.16, vib=0.012)
    v2 = _sing(high, p, s + 9, breath=0.16, vib=0.014)
    n = max(len(v1), len(v2)) + secs(0.4)
    mix = np.zeros(n)
    _place(mix, v1 * 0.8, 0.0)
    _place(mix, v2 * 0.6, 0.03)
    _place(mix, _drone((("D4", 0.6), ("A4", 0.4)), p, len(mix) / SR), 0.0)
    for j, (note, t0) in enumerate((("D4", 0.0), ("A4", 0.5), ("F4", 1.0), ("D5", 1.5))):
        _place(mix, _harp(note, p, 1.4, s + j) * 0.3, t0)
    return _hall(mix, 0.4, 1.2)


EFFECTS = {f.__name__: f for f in (song, bard_dance, healing_chant)}


def render(fn, k: int) -> np.ndarray:
    x = fn(VARIANTS[k], 21 + 5 * k)
    x = x / (np.abs(x).max() or 1) * 0.85
    fade = min(len(x), secs(0.05))
    x[-fade:] *= np.linspace(1, 0, fade)
    return x


def main() -> None:
    import soundfile as sf
    preview = "--preview" in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    for name, fn in EFFECTS.items():
        if only and name not in only:
            continue
        if preview:
            out = ROOT / "previews/cantos"
            out.mkdir(parents=True, exist_ok=True)
            sf.write(str(out / f"{name}.wav"), render(fn, 0), SR)
            continue
        for k in range(len(VARIANTS)):
            sf.write(str(OUT / f"{name}_{k}.ogg"), render(fn, k), SR, format="OGG", subtype="VORBIS")
    print("ok:", ", ".join(EFFECTS if not only else only), "->", "previews/cantos" if preview else "assets/sfx")


if __name__ == "__main__":
    main()
