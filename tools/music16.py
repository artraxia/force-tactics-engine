"""Trilha 16 bits: sintese FM de 4 operadores (estilo YM2612 / Mega Drive) com sabor medieval-celta.

    python tools/music16.py      -> assets/music/<musica>_16.ogg (e .wav se o OGG nao estiver disponivel)

Instrumentos (todos FM, sem amostras de terceiros):
  fiddle    rabeca/violino celta: indice moderado, vibrato atrasado, arco suave
  whistle   tin whistle / flauta: FM quase senoidal + sopro (ruido)
  harp      harpa celta: ataque de corda, indice que decai, ressonancia longa
  horn      trompa de fanfarra: indice que CRESCE no ataque (metal)
  bagpipe   bordao de gaita de foles: tonica + quinta sustentadas, timbre de palheta
  bass      baixo FM "slap" do Mega Drive
  bodhran   tambor de moldura celta (grave com queda de afinacao) + batidas de aro; caixa militar
Ornamentos celtas: notas longas da melodia ganham um "cut" (nota de graca um tom acima, 35 ms).
Mixagem estereo com pan por instrumento e eco ping-pong curto. O rabo das notas que passa do fim
e somado no comeco, para o loop nao ter emenda.
"""
from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chiptune import freq  # noqa: E402  (parser de notas "C#4")

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
TWO_PI = 2 * np.pi


# ============================ nucleo FM ============================
def _phase(f: float, n: int, vib: float = 0.0, rate: float = 5.5, delay: float = 0.15) -> np.ndarray:
    t = np.arange(n) / SR
    if vib:
        ramp = np.clip((t - delay) / 0.25, 0, 1)
        inst = f * (1 + vib * ramp * np.sin(TWO_PI * rate * t))
        return TWO_PI * np.cumsum(inst) / SR
    return TWO_PI * f * t


def fm(f: float, n: int, mods, vib: float = 0.0, rate: float = 5.5, delay: float = 0.15) -> np.ndarray:
    """Operadores em serie: mods = [(razao, indice_inicial, indice_final, tau), ...] do mais proximo
    da portadora para o mais distante (algoritmo 0 do YM2612)."""
    t = np.arange(n) / SR
    ph = _phase(f, n, vib, rate, delay)
    m = np.zeros(n)
    for ratio, i0, i1, tau in reversed(mods):
        idx = i1 + (i0 - i1) * np.exp(-t / tau)
        m = idx * np.sin(ratio * ph + m)
    return np.sin(ph + m)


def adsr(n: int, a: float, d: float, s: float, r: float, gate: int) -> np.ndarray:
    """Envelope com nota segurada por `gate` amostras e soltura de `r` segundos depois."""
    env = np.zeros(n)
    a_n, d_n = int(SR * a), int(SR * d)
    g = min(gate, n)
    seg = np.full(g, s)
    if a_n:
        seg[: min(a_n, g)] = np.linspace(0, 1, a_n, endpoint=False)[: min(a_n, g)]
    if d_n and a_n < g:
        k = min(d_n, g - a_n)
        seg[a_n:a_n + k] = np.linspace(1, s, d_n)[:k]
    env[:g] = seg
    r_n = n - g
    if r_n > 0:
        env[g:] = seg[-1] * np.linspace(1, 0, r_n)
    return env


def lowpass(x: np.ndarray, k: int) -> np.ndarray:
    return np.convolve(x, np.ones(k) / k, mode="same")


# ============================ instrumentos ============================
def fiddle(f, dur):
    tail = 0.12
    n, gate = int(SR * (dur + tail)), int(SR * dur)
    w = fm(f, n, [(1, 1.9, 1.3, 0.25), (3, 0.5, 0.25, 0.2)], vib=0.007, rate=5.8, delay=0.12)
    bow = lowpass(np.random.default_rng(int(f)).uniform(-1, 1, n), 6) * 0.05
    return (w + bow) * adsr(n, 0.035, 0.12, 0.82, tail, gate)


def whistle(f, dur):
    tail = 0.06
    n, gate = int(SR * (dur + tail)), int(SR * dur)
    w = fm(f, n, [(1, 0.55, 0.3, 0.15)], vib=0.006, rate=6.0, delay=0.18)
    noise = np.random.default_rng(int(f * 3)).uniform(-1, 1, n)
    breath = (noise - lowpass(noise, 4)) * 0.07                       # sopro agudo
    return (w + breath) * adsr(n, 0.018, 0.05, 0.85, tail, gate)


def harp(f, dur):
    tail = 1.1
    n = int(SR * (dur + tail))
    t = np.arange(n) / SR
    w = fm(f, n, [(1, 2.6, 0.25, 0.07), (4, 0.7, 0.0, 0.02)])
    tau = 0.55 * (220 / f) ** 0.35
    env = np.exp(-t / tau) * np.clip(t / 0.003, 0, 1)
    return w * env


def horn(f, dur):
    tail = 0.1
    n, gate = int(SR * (dur + tail)), int(SR * dur)
    w = fm(f, n, [(1, 0.3, 2.1, 0.07), (1, 0.4, 0.4, 1.0)], vib=0.004, rate=5.0, delay=0.25)
    return w * adsr(n, 0.03, 0.15, 0.88, tail, gate)


def bagpipe(f, dur):
    tail = 0.2
    n, gate = int(SR * (dur + tail)), int(SR * dur)
    a = fm(f, n, [(2, 2.3, 2.3, 1.0), (1, 0.7, 0.7, 1.0)])
    b = fm(f * 1.003, n, [(2, 2.3, 2.3, 1.0), (1, 0.7, 0.7, 1.0)])      # leve coro (duas palhetas)
    return (a + b) * 0.5 * adsr(n, 0.08, 0.1, 1.0, tail, gate)


def bass(f, dur):
    tail = 0.08
    n = int(SR * (dur + tail))
    t = np.arange(n) / SR
    w = fm(f, n, [(1, 5.0, 1.0, 0.04), (2, 1.2, 0.2, 0.05)])
    env = np.exp(-t / 0.4) * np.clip(t / 0.002, 0, 1)
    gate = int(SR * dur)
    if n > gate:
        env[gate:] *= np.linspace(1, 0, n - gate)
    return w * env


def bodhran_low(seed=0):
    n = int(SR * 0.35)
    t = np.arange(n) / SR
    f = 55 + 70 * np.exp(-t / 0.03)
    tone = np.sin(TWO_PI * np.cumsum(f) / SR)
    skin = lowpass(np.random.default_rng(seed).uniform(-1, 1, n), 30) * 2.0
    return (tone * 0.9 + skin * 0.4) * np.exp(-t / 0.11)


def bodhran_tap(seed=0):
    n = int(SR * 0.08)
    t = np.arange(n) / SR
    x = np.random.default_rng(seed).uniform(-1, 1, n)
    return lowpass(x, 3) * np.exp(-t / 0.02) * 0.5 + np.sin(TWO_PI * 330 * t) * np.exp(-t / 0.015) * 0.2


def snare(seed=0):
    n = int(SR * 0.2)
    t = np.arange(n) / SR
    x = np.random.default_rng(seed).uniform(-1, 1, n)
    return x * np.exp(-t / 0.07) * 0.6 + np.sin(TWO_PI * 190 * t) * np.exp(-t / 0.03) * 0.4


# ============================ mixagem ============================
class Mix:
    def __init__(self, seconds: float, pad: float = 2.0):
        self.total = int(SR * seconds)
        self.buf = np.zeros((self.total + int(SR * pad), 2))

    def place(self, t: float, sig: np.ndarray, gain: float, pan: float = 0.0) -> None:
        i = int(t * SR)
        if i >= len(self.buf):
            return
        seg = sig[: len(self.buf) - i] * gain
        ang = (pan + 1) * np.pi / 4
        self.buf[i:i + len(seg), 0] += seg * np.cos(ang)
        self.buf[i:i + len(seg), 1] += seg * np.sin(ang)

    def line(self, start: float, score, step: float, inst, gain: float, pan: float = 0.0,
             octave: int = 0, ornaments: bool = False) -> float:
        """Toca uma linha (lista de (nota|'.', passos)) a partir de `start`; devolve o tempo final."""
        t = start
        for note, d in score:
            dur = d * step
            if note != ".":
                f = freq(note) * 2 ** octave
                if ornaments and d >= 3 and dur > 0.15:
                    g = 0.035                                  # "cut" celta: graca um tom acima
                    self.place(t, inst(f * 2 ** (2 / 12), g), gain * 0.8, pan)
                    self.place(t + g, inst(f, dur - g), gain, pan)
                else:
                    self.place(t, inst(f, dur), gain, pan)
            t += dur
        return t

    def finish(self, echo: float = 0.22, delay: float = 0.21, loop: bool = True) -> np.ndarray:
        buf = self.buf
        d = int(SR * delay)
        if loop:
            # loop sem emenda: o que passou do fim volta para o comeco
            over = buf[self.total:]
            buf = buf[: self.total].copy()
            buf[: len(over)] += over[: self.total]
        else:
            buf = np.vstack([buf, np.zeros((3 * d, 2))])         # espaco para o eco morrer
        # eco ping-pong (3 repeticoes, alternando os lados)
        out = buf.copy()
        for k in (1, 2, 3):
            if loop:
                shifted = np.roll(buf, k * d, axis=0)           # roll = eco tambem "dá a volta" no loop
            else:
                shifted = np.vstack([np.zeros((k * d, 2)), buf[:-k * d]])
            if k % 2:
                shifted = shifted[:, ::-1]
            out += shifted * (echo * 0.55 ** (k - 1))
        if not loop:                                           # corta o silencio do fim e suaviza a cauda
            alive = np.where(np.abs(out).max(axis=1) > 1e-3)[0]
            out = out[: (alive[-1] + 1) if len(alive) else len(out)]
            fade = min(len(out), int(SR * 0.4))
            out[-fade:] *= np.linspace(1, 0, fade)[:, None]
        peak = np.abs(out).max() or 1
        return out / peak * 0.92


def save(name: str, audio: np.ndarray) -> Path:
    out_dir = ROOT / "assets/music"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        import soundfile as sf
        path = out_dir / f"{name}.ogg"
        with sf.SoundFile(str(path), "w", SR, audio.shape[1], format="OGG", subtype="VORBIS") as f:
            for i in range(0, len(audio), SR):          # em blocos: libsndfile quebra com buffers longos
                f.write(audio[i:i + SR])
        return path
    except Exception:  # noqa: BLE001 - sem libsndfile/vorbis: cai para WAV
        path = out_dir / f"{name}.wav"
        data = (audio * 32767).astype("<i2")
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(data.tobytes())
        return path


def arp(chord, count, steps_each, pattern=(0, 1, 2, 1)):
    return [(chord[pattern[i % len(pattern)]], steps_each) for i in range(count)]


def low(note: str, octaves: int = 1) -> str:
    return note[:-1] + str(int(note[-1]) - octaves)


# ============================ musicas ============================
C, G, Am, F = ["C4", "E4", "G4"], ["G3", "B3", "D4"], ["A3", "C4", "E4"], ["F3", "A3", "C4"]
Eb, Bb, Cm, Ab = ["Eb4", "G4", "Bb4"], ["Bb3", "D4", "F4"], ["C4", "Eb4", "G4"], ["Ab3", "C4", "Eb4"]


def battle_march() -> np.ndarray:
    """Marcha da Forca (mesma partitura da versao 8 bits) arranjada para banda de guerra celta:
    trompa na fanfarra, rabeca no tema, flauta dobrando uma oitava acima no climax, harpa nos arpejos,
    gaita de foles no bordao, bodhran + caixa militar."""
    step = 60 / 150 / 4
    intro = [("C5", 2), ("C5", 2), ("G5", 4), ("E5", 2), ("C5", 2), ("D5", 4),
             ("E5", 2), ("F5", 2), ("G5", 6), (".", 2), ("A5", 2), ("G5", 2), ("E5", 4), ("C5", 4)]
    A = [("C5", 3), ("D5", 1), ("E5", 4), ("G5", 3), ("E5", 1), ("D5", 4),
         ("C5", 3), ("D5", 1), ("E5", 2), ("G5", 2), ("A5", 4), ("G5", 4),
         ("F5", 3), ("E5", 1), ("D5", 4), ("E5", 3), ("D5", 1), ("C5", 4),
         ("B4", 2), ("C5", 2), ("D5", 4), ("E5", 6), (".", 2)]
    A2 = A[:-5] + [("B4", 2), ("C5", 2), ("D5", 2), ("E5", 2), ("G5", 6), ("A5", 2)]
    B = [("Bb5", 3), ("Ab5", 1), ("G5", 4), ("Eb5", 3), ("F5", 1), ("G5", 4),
         ("Bb5", 3), ("C6", 1), ("Bb5", 2), ("Ab5", 2), ("G5", 4), ("Eb5", 4),
         ("F5", 3), ("Eb5", 1), ("D5", 4), ("Eb5", 2), ("F5", 2), ("G5", 4),
         ("Ab5", 2), ("G5", 2), ("F5", 2), ("Eb5", 2), ("D5", 6), ("B4", 2)]
    A3 = [("C5", 3), ("D5", 1), ("E5", 4), ("G5", 3), ("E5", 1), ("D5", 4),
          ("C5", 2), ("E5", 2), ("G5", 2), ("C6", 2), ("B5", 4), ("A5", 4),
          ("G5", 3), ("F5", 1), ("E5", 4), ("D5", 3), ("E5", 1), ("F5", 4),
          ("E5", 2), ("D5", 2), ("C5", 2), ("D5", 2), ("C5", 8)]
    bridge = [("G4", 2), ("A4", 2), ("B4", 2), ("C5", 2), ("D5", 2), ("E5", 2), ("F#5", 2), ("G5", 2),
              ("G5", 8), ("F5", 4), ("D5", 4)]
    sections = [  # (melodia, acordes, bordao, instrumento)
        (intro, [C, C, G, G], "C3", "horn"),
        (A, [C, G, Am, F, F, G, C, G], "C3", "fiddle"),
        (A2, [C, G, Am, F, F, G, C, G], "C3", "fiddle"),
        (B, [Eb, Bb, Cm, Ab, Ab, Bb, Eb, G], "Eb3", "fiddle"),
        (A3, [C, G, Am, F, F, G, C, C], "C3", "fiddle+whistle"),
        (bridge, [G, G, G, G], "G2", "fiddle+whistle"),
    ]
    bar = 16 * step
    n_bars = sum(len(s[1]) for s in sections)
    mx = Mix(n_bars * bar)
    t = 0.0
    for melody, chords, drone, inst in sections:
        sec_len = len(chords) * bar
        if inst == "horn":
            mx.line(t, melody, step, horn, 0.42, pan=0.0)
            mx.line(t, melody, step, horn, 0.18, pan=0.3, octave=-1)
        else:
            mx.line(t, melody, step, fiddle, 0.40, pan=-0.15, ornaments=True)
            if "whistle" in inst:
                mx.line(t, melody, step, whistle, 0.22, pan=0.25, octave=1, ornaments=True)
        # harpa em colcheias, bordao de gaita, baixo FM
        acc = []
        for c in chords:
            acc += arp(c, 8, 2)
        mx.line(t, acc, step, harp, 0.20, pan=0.45)
        for k, note in ((0, drone), (1, freq_fifth(drone))):
            mx.place(t, bagpipe(freq(note), sec_len), 0.075 if k == 0 else 0.055, pan=-0.35)
        bl = []
        for c in chords:
            bl += [(low(c[0]), 2), (c[0], 2)] * 4
        mx.line(t, bl, step, bass, 0.30, pan=0.0)
        # percussao
        for b in range(len(chords)):
            tb = t + b * bar
            roll = inst == "horn" and b == len(chords) - 1
            pattern = "S.SSS.SSSSSSSSSS" if roll else "K.h.S.h.K.hhS.hh"
            for i, ch in enumerate(pattern):
                ti = tb + i * step
                if ch == "K":
                    mx.place(ti, bodhran_low(i), 0.55)
                elif ch == "S":
                    mx.place(ti, snare(i + b), 0.20 if roll else 0.28, pan=0.1)
                elif ch == "h":
                    mx.place(ti, bodhran_tap(i + b), 0.30, pan=-0.1)
        t += sec_len
    return mx.finish()


def freq_fifth(note: str) -> str:
    """Quinta justa acima (para o bordao): C3->G3, Eb3->Bb3, G2->D3."""
    names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    base = note[:-1]
    i = names.index(base)
    j = i + 7
    return names[j % 12] + str(int(note[-1]) + j // 12)


def title_theme() -> np.ndarray:
    """Tema de titulo: flauta com ornamentos sobre harpa e bordao — clima de saga."""
    step = 60 / 84 / 4
    melody = [("C5", 6), ("D5", 2), ("E5", 8), ("G5", 6), ("E5", 2), ("D5", 8),
              ("C5", 6), ("D5", 2), ("E5", 4), ("G5", 4), ("A5", 8), ("G5", 8),
              ("F5", 6), ("E5", 2), ("D5", 8), ("E5", 6), ("D5", 2), ("C5", 8),
              ("B4", 4), ("C5", 4), ("D5", 8), ("C5", 16)]
    chords = [C, G, Am, F, F, G, C, C]
    bar = 16 * step
    mx = Mix(len(chords) * bar)
    mx.line(0, melody, step, whistle, 0.42, pan=0.1, ornaments=True)
    acc = []
    for c in chords:
        acc += arp([low(c[0]), c[1], c[2], c[0]], 8, 2, pattern=(0, 2, 1, 3, 2, 1, 3, 2))
    mx.line(0, acc, step, harp, 0.26, pan=-0.3)
    mx.place(0, bagpipe(freq("C3"), len(chords) * bar), 0.06, pan=0.4)
    mx.place(0, bagpipe(freq("G3"), len(chords) * bar), 0.04, pan=0.4)
    cello = [(low(c[0]), 16) for c in chords]
    mx.line(0, cello, step, fiddle, 0.16, pan=-0.1, octave=-1)
    for b in range(len(chords)):
        mx.place(b * bar, bodhran_low(b), 0.30)
        mx.place(b * bar + 8 * step, bodhran_tap(b), 0.18)
    return mx.finish(echo=0.3, delay=0.32)


def town_jig() -> np.ndarray:
    """Jiga de cidade em 6/8, Re dorico (Dm com Si natural): flauta + rabeca, harpa, gaita, bodhran."""
    step = 60 / 110 / 3                                        # colcheia; 6 por compasso
    A = [("A4", 1), ("D5", 1), ("D5", 1), ("F5", 1), ("D5", 1), ("F5", 1),
         ("E5", 1), ("C5", 1), ("C5", 1), ("E5", 1), ("C5", 1), ("E5", 1),
         ("D5", 1), ("E5", 1), ("F5", 1), ("G5", 1), ("A5", 1), ("G5", 1),
         ("F5", 2), ("E5", 1), ("D5", 3),
         ("A4", 1), ("D5", 1), ("D5", 1), ("F5", 1), ("D5", 1), ("F5", 1),
         ("E5", 1), ("C5", 1), ("C5", 1), ("E5", 1), ("G5", 1), ("E5", 1),
         ("F5", 1), ("G5", 1), ("A5", 1), ("G5", 1), ("F5", 1), ("E5", 1),
         ("D5", 3), ("D5", 2), (".", 1)]
    B = [("A5", 2), ("G5", 1), ("A5", 1), ("B5", 1), ("A5", 1),
         ("G5", 2), ("E5", 1), ("C5", 1), ("D5", 1), ("E5", 1),
         ("F5", 2), ("D5", 1), ("A5", 2), ("D5", 1),
         ("E5", 2), ("C5", 1), ("E5", 1), ("G5", 1), ("E5", 1),
         ("A5", 2), ("G5", 1), ("A5", 1), ("B5", 1), ("C6", 1),
         ("B5", 1), ("A5", 1), ("G5", 1), ("A5", 2), ("E5", 1),
         ("F5", 1), ("E5", 1), ("D5", 1), ("E5", 1), ("C5", 1), ("A4", 1),
         ("D5", 3), ("D5", 2), (".", 1)]
    Dm, Cc, Ff, Gg = ["D3", "A3", "D4", "F4"], ["C3", "G3", "C4", "E4"], ["F3", "C4", "F4", "A4"], ["G3", "D4", "G4", "B4"]
    chords_A = [Dm, Cc, Dm, Dm, Dm, Cc, Ff, Dm]
    chords_B = [Ff, Cc, Dm, Cc, Ff, Gg, Dm, Dm]
    form = [(A, chords_A, "whistle"), (A, chords_A, "fiddle"), (B, chords_B, "whistle"), (B, chords_B, "both")]
    bar = 6 * step
    n_bars = sum(len(f[1]) for f in form)
    mx = Mix(n_bars * bar)
    t = 0.0
    for melody, chords, who in form:
        if who in ("whistle", "both"):
            mx.line(t, melody, step, whistle, 0.40, pan=0.15, ornaments=True)
        if who in ("fiddle", "both"):
            mx.line(t, melody, step, fiddle, 0.36 if who == "fiddle" else 0.22, pan=-0.2,
                    octave=0 if who == "fiddle" else -1, ornaments=True)
        acc = []
        for c in chords:
            acc += [(c[0], 1), (c[1], 1), (c[2], 1), (c[0], 1), (c[3], 1), (c[2], 1)]
        mx.line(t, acc, step, harp, 0.22, pan=-0.45)
        for b in range(len(chords)):
            tb = t + b * bar
            mx.place(tb, bodhran_low(b), 0.5)
            mx.place(tb + 1 * step, bodhran_tap(b), 0.22, pan=-0.1)
            mx.place(tb + 2 * step, bodhran_tap(b + 1), 0.18, pan=-0.1)
            mx.place(tb + 3 * step, bodhran_low(b + 7), 0.32)
            mx.place(tb + 4 * step, bodhran_tap(b + 2), 0.22, pan=-0.1)
            mx.place(tb + 5 * step, bodhran_tap(b + 3), 0.18, pan=-0.1)
        t += len(chords) * bar
    mx.place(0, bagpipe(freq("D3"), n_bars * bar), 0.07, pan=0.4)
    mx.place(0, bagpipe(freq("A3"), n_bars * bar), 0.05, pan=0.4)
    return mx.finish(echo=0.18, delay=0.19)


def victory() -> np.ndarray:
    """Fanfarra de vitoria (toca uma vez, ~8 s): subida de trompas, rabeca e flauta no climax,
    rufar de bodhran, glissando de harpa e acorde final de Do maior com o bordao da gaita."""
    step = 60 / 132 / 4
    bar = 16 * step
    melody = [("G4", 1), ("C5", 1), ("E5", 1), ("G5", 5), ("E5", 2), ("G5", 2), ("A5", 4),      # chamado
              ("G5", 3), ("F5", 1), ("E5", 4), ("D5", 4), ("E5", 4),                           # resposta
              ("F5", 2), ("G5", 2), ("A5", 4), ("B5", 2), ("C6", 2), ("D6", 4),                # subida
              ("C6", 16)]                                                                      # final
    mx = Mix(5 * bar)
    # trompas: melodia + dobra uma oitava abaixo; flauta e rabeca entram na subida
    mx.line(0, melody, step, horn, 0.40, pan=0.0)
    mx.line(0, melody[:12], step, horn, 0.16, pan=0.3, octave=-1)
    climb = melody[12:]
    t_climb = 2 * bar
    mx.line(t_climb, climb, step, whistle, 0.24, pan=0.3, octave=0, ornaments=True)
    mx.line(t_climb, climb, step, fiddle, 0.30, pan=-0.25, octave=-1, ornaments=True)
    # acorde final sustentado nas trompas (C E G) + baixo
    t_end = 3 * bar
    for note, g, p in (("C5", 0.26, -0.2), ("E5", 0.22, 0.2), ("G4", 0.22, 0.0)):
        mx.place(t_end, horn(freq(note), 1.6 * bar), g, pan=p)
    # harpa: arpejos nos 3 primeiros compassos (o 3o divide F | G), glissando no final
    acc = arp(C, 8, 2) + arp(G, 8, 2) + arp(F, 4, 2) + arp(G, 4, 2)
    mx.line(0, acc, step, harp, 0.18, pan=-0.45)
    gliss = ["C4", "E4", "G4", "C5", "E5", "G5", "C6", "E6"]
    for i, note in enumerate(gliss):
        mx.place(t_end + i * step / 2, harp(freq(note), 1.2 * bar), 0.20, pan=-0.45 + i * 0.1)
    # baixo FM
    bl = [(low("C4"), 2), ("C4", 2)] * 4 + [(low("G3"), 2), ("G3", 2)] * 4 + \
         [(low("F3"), 2), ("F3", 2)] * 2 + [(low("G3"), 2), ("G3", 2)] * 2
    mx.line(0, bl, step, bass, 0.30)
    mx.place(t_end, bass(freq("C2"), 1.2 * bar), 0.38)
    # bordao que cresce ao longo da fanfarra
    drone_len = 4.6 * bar
    for note, g in (("C3", 0.07), ("G3", 0.05)):
        sig = bagpipe(freq(note), drone_len)
        sig = sig * np.linspace(0.4, 1.0, len(sig))
        mx.place(0, sig, g, pan=0.4)
    # percussao: marcha nos 2 primeiros compassos, rufar no 3o, golpe no final
    for b in range(2):
        for i, ch in enumerate("K.h.S.h.K.hhS.hh"):
            ti = b * bar + i * step
            if ch == "K":
                mx.place(ti, bodhran_low(i), 0.5)
            elif ch == "S":
                mx.place(ti, snare(i + b), 0.26, pan=0.1)
            elif ch == "h":
                mx.place(ti, bodhran_tap(i + b), 0.28, pan=-0.1)
    for i in range(16):                                        # rufar crescente
        mx.place(2 * bar + i * step, snare(i + 40), 0.10 + 0.012 * i, pan=0.1)
    mx.place(t_end, bodhran_low(99), 0.75)
    mx.place(t_end, snare(99), 0.30, pan=0.1)
    return mx.finish(echo=0.28, delay=0.24, loop=False)


def hero_theme() -> np.ndarray:
    """Tema do Heroi — variacao livre de uma frase em Do maior enviada pelo usuario
    (E D C B | C D E G | F E D C | D): mantem o arco (desce ate abaixo da tonica e salta acima do
    ponto de partida), troca o B4 pelo A4 (cor pentatonica/celta), leva o pico ao A5, usa ritmo
    pontuado e responde a frase "pergunta" com uma cadencia em Do. Secao B modula para La menor
    (harmonica, com Sol#) e volta por F -> G.
    Forma: A (pergunta) A' (resposta) B (La menor) A A' — 12 compassos em 4/4, 108 BPM."""
    step = 60 / 108 / 4
    bar = 16 * step
    A_q = [("E5", 3), ("D5", 1), ("C5", 2), ("A4", 2), ("C5", 2), ("E5", 2), ("G5", 2), ("A5", 2),
           ("G5", 3), ("F5", 1), ("E5", 2), ("D5", 2), ("E5", 8)]
    A_r = [("E5", 3), ("D5", 1), ("C5", 2), ("A4", 2), ("C5", 2), ("D5", 2), ("E5", 2), ("G5", 2),
           ("F5", 3), ("E5", 1), ("D5", 2), ("B4", 2), ("C5", 8)]
    B = [("A5", 3), ("G5", 1), ("E5", 2), ("D5", 2), ("C5", 4), ("E5", 4),
         ("D5", 3), ("E5", 1), ("F5", 2), ("E5", 2), ("D5", 4), ("B4", 4),
         ("C5", 3), ("D5", 1), ("E5", 2), ("A5", 2), ("G#5", 4), ("A5", 4),
         ("B5", 3), ("A5", 1), ("G5", 2), ("F5", 2), ("E5", 4), ("G5", 4)]
    E_ = ["E3", "G#3", "B3"]
    Dm = ["D4", "F4", "A4"]
    ch_q = [(C, 8), (Am, 8), (F, 8), (Am, 8)]
    ch_r = [(C, 8), (Am, 8), (F, 4), (G, 4), (C, 8)]
    ch_B = [(Am, 16), (Dm, 8), (E_, 8), (Am, 8), (E_, 4), (Am, 4), (F, 8), (G, 8)]
    form = [(A_q, ch_q, "C3", "fiddle"), (A_r, ch_r, "C3", "fiddle"), (B, ch_B, "A2", "both"),
            (A_q, ch_q, "C3", "whistle"), (A_r, ch_r, "C3", "both")]
    total_steps = sum(sum(d for _, d in f[1]) for f in form)
    mx = Mix(total_steps * step)
    t = 0.0
    for melody, chords, drone, who in form:
        if who in ("fiddle", "both"):
            mx.line(t, melody, step, fiddle, 0.38, pan=-0.15, ornaments=True)
        if who in ("whistle", "both"):
            mx.line(t, melody, step, whistle, 0.24 if who == "both" else 0.40, pan=0.25,
                    octave=1 if who == "both" else 0, ornaments=True)
        acc, bl = [], []
        for c, steps in chords:
            acc += arp(c, steps // 2, 2)
            bl += [(low(c[0]), 2), (c[0], 2)] * (steps // 4)
        mx.line(t, acc, step, harp, 0.20, pan=-0.45)
        mx.line(t, bl, step, bass, 0.26)
        sec = sum(d for _, d in chords) * step
        mx.place(t, bagpipe(freq(drone), sec), 0.065, pan=0.4)
        mx.place(t, bagpipe(freq(freq_fifth(drone)), sec), 0.045, pan=0.4)
        for b in range(int(round(sec / bar))):
            tb = t + b * bar
            mx.place(tb, bodhran_low(b), 0.45)
            mx.place(tb + 6 * step, bodhran_tap(b), 0.22, pan=-0.1)
            mx.place(tb + 8 * step, bodhran_low(b + 5), 0.30)
            mx.place(tb + 12 * step, bodhran_tap(b + 1), 0.22, pan=-0.1)
            mx.place(tb + 14 * step, bodhran_tap(b + 2), 0.16, pan=-0.1)
        t += sec
    return mx.finish(echo=0.24, delay=0.28)


def third_below(note: str) -> str:
    """Terca diatonica abaixo em Do maior (so notas naturais)."""
    letters = "CDEFGAB"
    i, octv = letters.index(note[0]), int(note[-1])
    j = i - 2
    if j < 0:
        j, octv = j + 7, octv - 1
    return letters[j] + str(octv)


def ballad() -> np.ndarray:
    """Balada da Fogueira — no espirito da progressao enviada pelo usuario
    (C G/B Am Em | F C/E Dm7 G7 | C G/B Am Em | F G C C), a escada descendente do baixo
    no estilo "Canon". 1a passagem: harmonia original, flauta sozinha sobre harpa.
    2a passagem (variacao): Em vira C/G (baixo desce em escada completa C-B-A-G-F-E-D),
    Am -> Am7, F -> Fmaj7, e o final vira Ab - Bb - C (bVI-bVII-I, cadencia "heroica" de RPG);
    rabeca na melodia, flauta em tercas abaixo, bodhran de batida de coracao. 80 BPM, 32 compassos."""
    step = 60 / 80 / 4
    bar = 16 * step
    V = {  # nome: (baixo, voicing da harpa)
        "C": ("C3", ["C4", "E4", "G4", "C5"]), "G/B": ("B2", ["B3", "D4", "G4", "B4"]),
        "Am": ("A2", ["A3", "C4", "E4", "A4"]), "Em": ("E2", ["G3", "B3", "E4", "G4"]),
        "F": ("F2", ["F3", "A3", "C4", "F4"]), "C/E": ("E2", ["E3", "G3", "C4", "E4"]),
        "Dm7": ("D3", ["D4", "F4", "A4", "C5"]), "G7": ("G2", ["G3", "B3", "D4", "F4"]),
        "G": ("G2", ["G3", "B3", "D4", "G4"]), "Am7": ("A2", ["A3", "C4", "E4", "G4"]),
        "C/G": ("G2", ["G3", "C4", "E4", "G4"]), "Fmaj7": ("F2", ["F3", "A3", "C4", "E4"]),
        "Ab": ("Ab2", ["Ab3", "C4", "Eb4", "Ab4"]), "Bb": ("Bb2", ["Bb3", "D4", "F4", "Bb4"]),
    }
    prog1 = [["C"], ["G/B"], ["Am"], ["Em"], ["F"], ["C/E"], ["Dm7"], ["G7"],
             ["C"], ["G/B"], ["Am"], ["Em"], ["F"], ["G"], ["C"], ["C"]]
    prog2 = [["C"], ["G/B"], ["Am7"], ["C/G"], ["Fmaj7"], ["C/E"], ["Dm7"], ["G7"],
             ["C"], ["G/B"], ["Am7"], ["C/G"], ["F"], ["G"], ["Ab", "Bb"], ["C"]]
    mel = [  # um compasso por linha (16 semicolcheias)
        [("E5", 6), ("D5", 2), ("C5", 4), ("E5", 4)],
        [("D5", 6), ("C5", 2), ("B4", 4), ("D5", 4)],
        [("C5", 6), ("B4", 2), ("A4", 4), ("C5", 4)],
        [("B4", 4), ("G4", 4), ("E5", 8)],
        [("A5", 6), ("G5", 2), ("F5", 4), ("A5", 4)],
        [("G5", 6), ("F5", 2), ("E5", 4), ("G5", 4)],
        [("F5", 4), ("E5", 2), ("D5", 2), ("C5", 4), ("A4", 4)],
        [("B4", 4), ("D5", 4), ("G5", 4), ("F5", 4)],
        [("G5", 2), ("E5", 2), ("C5", 2), ("E5", 2), ("G5", 4), ("C6", 4)],
        [("B5", 4), ("G5", 2), ("D5", 2), ("B4", 4), ("D5", 4)],
        [("C6", 4), ("A5", 2), ("E5", 2), ("A5", 4), ("G5", 4)],
        [("G5", 4), ("E5", 2), ("C5", 2), ("E5", 8)],
        [("F5", 4), ("A5", 4), ("C6", 4), ("A5", 4)],
        [("G5", 4), ("B4", 2), ("D5", 2), ("G5", 4), ("F5", 4)],
        [("E5", 8), ("D5", 4), ("B4", 4)],
        [("C5", 16)],
    ]
    mel2 = [list(b) for b in mel]
    mel2[14] = [("Eb5", 8), ("D5", 8)]                 # sobre Ab e Bb
    harm2 = [[(third_below(n), d) for n, d in b] for b in mel2[:14]]
    harm2 += [[("C5", 8), ("Bb4", 8)], [("G4", 16)]]
    flat = lambda bars: [x for b in bars for x in b]

    mx = Mix(32 * bar)
    for p, (prog, start) in enumerate(((prog1, 0.0), (prog2, 16 * bar))):
        acc, bl = [], []
        for chords in prog:
            each = 16 // len(chords)
            for name in chords:
                b, v = V[name]
                acc += arp(v, each // 2, 2, pattern=(0, 1, 2, 3, 2, 1, 2, 3))
                bl += [(b, each - 4), (low(v[0], 0) if each >= 8 else b, 4)]
        mx.line(start, acc, step, harp, 0.22 if p == 0 else 0.18, pan=-0.35)
        mx.line(start, bl, step, bass, 0.20 if p == 0 else 0.26)
        if p == 0:
            mx.line(start, flat(mel), step, whistle, 0.40, pan=0.2, ornaments=True)
        else:
            mx.line(start, flat(mel2), step, fiddle, 0.36, pan=-0.1, ornaments=True)
            mx.line(start, flat(harm2), step, whistle, 0.20, pan=0.35)
            mx.place(start, bagpipe(freq("C3"), 12 * bar), 0.04, pan=0.4)
            for k in range(16):
                tb = start + k * bar
                mx.place(tb, bodhran_low(k), 0.34)
                mx.place(tb + 3 * step, bodhran_low(k + 3), 0.18)
                mx.place(tb + 8 * step, bodhran_tap(k), 0.14, pan=-0.1)
    return mx.finish(echo=0.26, delay=0.375)


def world_map() -> np.ndarray:
    """Tema do Mapa-Mundi — original, inspirado na *forma* do overworld de SF2 (analisado do MIDI):
    fanfarra com acordes emprestados (bVII, bVI), tema que volta ao I por bVI-bVII, ponte em
    compasso irregular 7/8 (2+2+3) e uma subida em sequencia (G-A-Bb-C -> D) que religa o loop.
    Tom de Re maior (o original e Si bemol), 132 BPM, instrumentacao celta 16-bit."""
    step = 60 / 132 / 4
    CH = {"D": ["D4", "F#4", "A4"], "Bm": ["B3", "D4", "F#4"], "G": ["G3", "B3", "D4"],
          "A": ["A3", "C#4", "E4"], "Bb": ["Bb3", "D4", "F4"], "C": ["C4", "E4", "G4"],
          "Em": ["E4", "G4", "B4"], "F#": ["F#3", "A#3", "C#4"]}
    # ---- secoes: (acordes [(nome, passos)], melodias [(score, inst, ganho, pan, oitava)], bordao)
    fan_hi = [("A4", 2), ("A4", 2), ("D5", 4), ("F#5", 6), ("E5", 2),
              ("G5", 4), ("E5", 4), ("C5", 4), ("E5", 4),
              ("F5", 4), ("D5", 2), ("F5", 2), ("Bb5", 8),
              ("G5", 6), ("F5", 2), ("E5", 8)]
    fan_lo = [("F#4", 2), ("F#4", 2), ("A4", 4), ("D5", 6), ("C#5", 2),
              ("E5", 4), ("C5", 4), ("G4", 4), ("C5", 4),
              ("D5", 4), ("Bb4", 2), ("D5", 2), ("F5", 8),
              ("E5", 6), ("D5", 2), ("C#5", 8)]
    fan_ch = [("D", 16), ("C", 16), ("Bb", 16), ("C", 8), ("A", 8)]
    theme = [("F#5", 6), ("E5", 2), ("D5", 4), ("A4", 4),
             ("B4", 4), ("D5", 2), ("F#5", 2), ("B5", 8),
             ("A5", 4), ("G5", 2), ("F#5", 2), ("E5", 4), ("D5", 4),
             ("E5", 6), ("C#5", 2), ("A4", 8),
             ("F#5", 6), ("E5", 2), ("D5", 4), ("F#5", 4),
             ("F5", 4), ("D5", 2), ("F5", 2), ("Bb5", 8),
             ("G5", 4), ("E5", 2), ("G5", 2), ("C6", 8),
             ("A5", 6), ("F#5", 2), ("D5", 8)]
    theme_ch = [("D", 16), ("Bm", 16), ("G", 16), ("A", 16), ("D", 16), ("Bb", 16), ("C", 16), ("D", 16)]
    bridge = [("B4", 4), ("D5", 4), ("F#5", 6), ("G5", 4), ("F#5", 4), ("D5", 6),
              ("E5", 4), ("G5", 4), ("B5", 6), ("A#4", 4), ("C#5", 4), ("F#5", 6),
              ("B5", 4), ("A5", 4), ("F#5", 6), ("G5", 4), ("A5", 4), ("B5", 6),
              ("E5", 4), ("F#5", 4), ("G5", 6), ("F#5", 4), ("E5", 4), ("C#5", 6)]
    bridge_ch = [("Bm", 14), ("G", 14), ("Em", 14), ("F#", 14)] * 2
    rise = [("D4", 4), ("G4", 4), ("B4", 8), ("E4", 4), ("A4", 4), ("C#5", 8),
            ("F4", 4), ("Bb4", 4), ("D5", 8), ("G4", 4), ("C5", 4), ("E5", 8)]
    rise_ch = [("G", 16), ("A", 16), ("Bb", 16), ("C", 16)]
    form = [
        ("fan", fan_ch, [(fan_hi, horn, 0.30, 0.15, 0), (fan_lo, horn, 0.24, -0.15, 0)], None),
        ("A", theme_ch, [(theme, fiddle, 0.36, -0.1, 0)], "D3"),
        ("A", theme_ch, [(theme, whistle, 0.36, 0.2, 0), (theme, fiddle, 0.16, -0.2, -1)], "D3"),
        ("ponte", bridge_ch, [(bridge, fiddle, 0.34, -0.1, 0), (bridge, whistle, 0.14, 0.3, 0)], "B2"),
        ("subida", rise_ch, [(rise, fiddle, 0.36, -0.1, 0), (rise, horn, 0.18, 0.2, 0)], None),
    ]
    total = sum(sum(d for _, d in sec[1]) for sec in form) * step
    mx = Mix(total)
    t = 0.0
    for kind, chords, melodies, drone in form:
        for score, inst, gain, pan, octv in melodies:
            mx.line(t, score, step, inst, gain, pan=pan, octave=octv, ornaments=inst is not horn)
        acc, bl = [], []
        for name, steps in chords:
            c = CH[name]
            acc += arp(c + [low(c[0], -1)], steps // 2, 2, pattern=(0, 1, 2, 3, 2, 1))
            bl += [(low(c[0]), 2), (c[0], 2)] * (steps // 4) + ([(low(c[0]), 2)] if steps % 4 else [])
        mx.line(t, acc, step, harp, 0.17, pan=-0.45)
        mx.line(t, bl, step, bass, 0.27)
        sec = sum(d for _, d in chords) * step
        if drone:
            mx.place(t, bagpipe(freq(drone), sec), 0.055, pan=0.4)
            mx.place(t, bagpipe(freq(freq_fifth(drone)), sec), 0.04, pan=0.4)
        tb = t
        for i, (name, steps) in enumerate(chords):
            if steps == 14:                                  # 7/8 agrupado 2+2+3
                hits = [(0, "low", 0.45), (4, "tap", 0.22), (8, "low", 0.32), (11, "tap", 0.18)]
            elif kind == "fan":                              # fanfarra: tambor em cada tempo, rufo no fim
                hits = [(k, "low", 0.38) for k in (0, 4, 8, 12)]
                if i == len(chords) - 1:
                    hits += [(k, "snare", 0.12 + 0.02 * (k - 8)) for k in range(8, 16)]
            else:
                hits = [(0, "low", 0.45), (6, "tap", 0.2), (8, "low", 0.3), (12, "tap", 0.2), (14, "tap", 0.14)]
                if kind == "subida":
                    hits += [(4, "snare", 0.16), (12, "snare", 0.16)]
            for k, drum, g in hits:
                fn = {"low": bodhran_low, "tap": bodhran_tap, "snare": snare}[drum]
                mx.place(tb + k * step, fn(i + k), g, pan=-0.1 if drum == "tap" else 0.0)
            tb += steps * step
        t += sec
    return mx.finish(echo=0.2, delay=0.34)


def clash() -> np.ndarray:
    """Tema de Confronto (tela lateral de ataque): Re menor harmonico, 172 bpm, curto e em loop.
    Comeca ja no impacto (golpes de trompa com a 2a menor Eb), baixo FM em semicolcheias sem parar,
    tambores de guerra + caixa, rabeca tensa com a sensivel C#; parte B com trompas no agudo; A' com flauta."""
    step = 60 / 172 / 4
    Dm, Bbc, Gm, Fc = ["D4", "F4", "A4"], ["Bb3", "D4", "F4"], ["G3", "Bb3", "D4"], ["F3", "A3", "C4"]
    Ac, Cc = ["A3", "C#4", "E4"], ["C4", "E4", "G4"]
    hit = [("D5", 2), (".", 2), ("D5", 2), (".", 2), ("D5", 2), ("F5", 2), ("Eb5", 4),
           ("D5", 2), (".", 2), ("A4", 2), (".", 2), ("C#5", 4), ("E5", 4)]
    A = [("D5", 3), ("E5", 1), ("F5", 4), ("A5", 3), ("G5", 1), ("F5", 2), ("E5", 2),
         ("D5", 2), ("C#5", 2), ("D5", 4), ("A4", 8),
         ("Bb4", 3), ("C5", 1), ("D5", 4), ("F5", 3), ("E5", 1), ("D5", 2), ("C5", 2),
         ("Bb4", 2), ("A4", 2), ("G4", 4), ("A4", 8),
         ("D5", 3), ("E5", 1), ("F5", 4), ("A5", 3), ("Bb5", 1), ("A5", 2), ("G5", 2),
         ("F5", 2), ("E5", 2), ("F5", 2), ("G5", 2), ("A5", 8),
         ("Bb5", 3), ("A5", 1), ("G5", 4), ("E5", 3), ("F5", 1), ("G5", 2), ("E5", 2),
         ("C#5", 2), ("D5", 2), ("E5", 2), ("C#5", 2), ("A4", 8)]
    B = [("A5", 4), ("A5", 2), ("Bb5", 2), ("A5", 4), ("G5", 4),
         ("F5", 2), ("G5", 2), ("A5", 4), ("D5", 8),
         ("G5", 4), ("G5", 2), ("A5", 2), ("G5", 4), ("F5", 4),
         ("E5", 2), ("F5", 2), ("G5", 4), ("C#5", 8),
         ("D6", 4), ("C6", 2), ("Bb5", 2), ("A5", 4), ("G5", 4),
         ("F5", 2), ("E5", 2), ("F5", 2), ("G5", 2), ("A5", 8),
         ("Bb5", 2), ("A5", 2), ("G5", 2), ("F5", 2), ("E5", 2), ("D5", 2), ("C#5", 2), ("E5", 2),
         ("D5", 4), ("A4", 4), ("D5", 8)]
    sections = [  # (melodia, acordes, instrumento)
        (hit, [Dm, Ac], "horn"),
        (A, [Dm, Dm, Bbc, Gm, Dm, Fc, Gm, Ac], "fiddle"),
        (B, [Dm, Dm, Cc, Ac, Bbc, Fc, Gm, Ac], "horn+fiddle"),
        (A, [Dm, Dm, Bbc, Gm, Dm, Fc, Gm, Ac], "fiddle+whistle"),
    ]
    bar = 16 * step
    mx = Mix(sum(len(c) for _, c, _ in sections) * bar)
    t = 0.0
    for melody, chords, inst in sections:
        sec_len = len(chords) * bar
        if "horn" in inst:
            mx.line(t, melody, step, horn, 0.40 if inst == "horn" else 0.30, pan=0.1)
            mx.line(t, melody, step, horn, 0.20, pan=-0.2, octave=-1)
        if "fiddle" in inst:
            mx.line(t, melody, step, fiddle, 0.36 if "horn" not in inst else 0.22, pan=-0.15, ornaments=True,
                    octave=-1 if "horn" in inst else 0)
        if "whistle" in inst:
            mx.line(t, melody, step, whistle, 0.20, pan=0.3, octave=1, ornaments=True)
        # baixo em semicolcheias (galope): grave, grave, oitava, grave
        bl = []
        for c in chords:
            bl += [(low(c[0], 2), 1), (low(c[0], 2), 1), (low(c[0]), 1), (low(c[0], 2), 1)] * 4
        mx.line(t, bl, step, bass, 0.34)
        # harpa nervosa em semicolcheias (arpejo subindo)
        acc = []
        for c in chords:
            acc += arp(c, 16, 1, pattern=(0, 1, 2, 1))
        mx.line(t, acc, step, harp, 0.12, pan=0.45)
        # bordao grave de gaita (Re + La), tenso por baixo de tudo
        mx.place(t, bagpipe(freq("D3"), sec_len), 0.06, pan=-0.35)
        mx.place(t, bagpipe(freq("A3"), sec_len), 0.04, pan=-0.35)
        # tambores de guerra
        for b in range(len(chords)):
            tb = t + b * bar
            last = b == len(chords) - 1
            pattern = "K.SSK.SSKKSSSSSS" if last else "K.hSK.hSK.hSKhSh"
            for i, ch in enumerate(pattern):
                ti = tb + i * step
                if ch == "K":
                    mx.place(ti, bodhran_low(i + b), 0.70 if i in (0, 8) else 0.5)
                elif ch == "S":
                    mx.place(ti, snare(i + 3 * b), 0.26 if not last else 0.2 + 0.012 * i, pan=0.1)
                elif ch == "h":
                    mx.place(ti, bodhran_tap(i + b), 0.26, pan=-0.1)
        t += sec_len
    return mx.finish(echo=0.14, delay=0.17)


SONGS = {"battle_march_16": battle_march, "title_theme_16": title_theme, "town_jig_16": town_jig,
         "victory_16": victory, "hero_theme_16": hero_theme,
         "ballad_16": ballad,
         "world_map_16": world_map, "clash_16": clash}


def main() -> None:
    only = sys.argv[1:]
    for name, fn in SONGS.items():
        if only and name not in only:
            continue
        audio = fn()
        path = save(name, audio)
        print(f"{path.name}  {len(audio) / SR:.1f}s  {path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
