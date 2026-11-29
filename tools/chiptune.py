"""Sintetizador chiptune minimo (numpy) + compositor por partitura em texto.

    python tools/chiptune.py            -> renderiza as musicas de SONGS em assets/music/*.wav

Vozes: pulse (duty 12.5/25/50%), tri (baixo), noise (bateria). Estilo Mega Drive/8-bit: envelope curto,
vibrato leve na melodia, arpejos rapidos como acompanhamento. Partitura: lista de (nota, duracao em 16avos),
nota = "C4", "F#3", "." = pausa. Loop sem clique: o render termina em fronteira de compasso.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
NOTE_IDX = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def freq(name: str) -> float:
    n, octv = name[:-1], int(name[-1])
    semi = NOTE_IDX[n[0]] + (1 if "#" in n else 0) - (1 if "b" in n else 0)
    return 440.0 * 2 ** ((octv - 4) + (semi - 9) / 12)


def pulse(f: float, dur: float, duty: float = 0.25, vib: float = 0.0, amp: float = 0.25,
          attack: float = 0.004, decay: float = 0.08, sustain: float = 0.7, release: float = 0.03) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    ph = (t * f + (vib * np.sin(2 * np.pi * 6 * t) if vib else 0)) % 1.0
    wave_ = np.where(ph < duty, 1.0, -1.0)
    env = np.ones(n)
    a, d, r = int(SR * attack), int(SR * decay), int(SR * release)
    if a: env[:a] = np.linspace(0, 1, a)
    if d: env[a:a + d] = np.linspace(1, sustain, min(d, max(0, n - a)))[:max(0, min(d, n - a))]
    env[a + d:] = sustain
    if r and n > r: env[-r:] *= np.linspace(1, 0, r)
    return wave_ * env * amp


def tri(f: float, dur: float, amp: float = 0.3) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    ph = (t * f) % 1.0
    w = 4 * np.abs(ph - 0.5) - 1
    w = np.round(w * 8) / 8          # 4 bits, como o triangulo do NES
    env = np.ones(n)
    r = int(SR * 0.02)
    if n > r: env[-r:] = np.linspace(1, 0, r)
    return w * env * amp


def noise(dur: float, amp: float = 0.2, tone: float = 0.0, seed: int = 1) -> np.ndarray:
    n = int(SR * dur)
    rng = np.random.default_rng(seed)
    w = rng.uniform(-1, 1, n)
    if tone:      # "tom" do bumbo: ruido filtrado + seno descendente
        t = np.arange(n) / SR
        w = 0.5 * w + 0.8 * np.sin(2 * np.pi * (tone * np.exp(-t * 30)) * t)
    env = np.exp(-np.arange(n) / SR * (18 if tone else 45))
    return w * env * amp


def render_track(score, step: float, voice, **kw) -> np.ndarray:
    """score: lista de (nota|'.', duracao em passos). Devolve o audio da voz."""
    parts = []
    for note, d in score:
        dur = d * step
        if note == ".":
            parts.append(np.zeros(int(SR * dur)))
        else:
            parts.append(voice(freq(note), dur, **kw))
    return np.concatenate(parts)


def render_drums(pattern: str, step: float) -> np.ndarray:
    """pattern: string por passo: K bumbo, S caixa, h chimbal, . nada."""
    out = []
    for i, ch in enumerate(pattern):
        if ch == "K": out.append(noise(step, 0.5, tone=110, seed=i))
        elif ch == "S": out.append(noise(step, 0.35, seed=i + 100))
        elif ch == "h": out.append(noise(step, 0.12, seed=i + 200)[: int(SR * step)] * np.linspace(1, 0.2, int(SR * step)))
        else: out.append(np.zeros(int(SR * step)))
    return np.concatenate(out)


def mix(*tracks: np.ndarray) -> np.ndarray:
    n = max(len(t) for t in tracks)
    out = np.zeros(n)
    for t in tracks:
        out[: len(t)] += t
    peak = np.abs(out).max() or 1
    return out / peak * 0.9


def write_wav(path: Path, audio: np.ndarray) -> None:
    data = (audio * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(data.tobytes())


# ---------------------------------------------------------------------------
# "Marcha da Força" — tema de batalha original (homenagem ao estilo SF2)
# 150 BPM, 4/4, passo = semicolcheia. Forma: intro fanfarra | A | A' | B (modula p/ Eb) | A'' | ponte
# ---------------------------------------------------------------------------
def arp(chord: list[str], steps: int, pattern=(0, 1, 2, 1)) -> list:
    return [(chord[pattern[i % len(pattern)]], 1) for i in range(steps)]


def battle_march() -> np.ndarray:
    bpm = 150
    step = 60 / bpm / 4
    # --- melodia (pulse 25%, vibrato) ---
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
    melody = intro + A + A2 + B + A3 + bridge

    # --- acompanhamento (pulse 50%, arpejos) por compasso ---
    chords_intro = [["C4", "E4", "G4"]] * 2 + [["G3", "B3", "D4"]] * 2
    chords_A = [["C4", "E4", "G4"], ["G3", "B3", "D4"], ["A3", "C4", "E4"], ["F3", "A3", "C4"],
                ["F3", "A3", "C4"], ["G3", "B3", "D4"], ["C4", "E4", "G4"], ["G3", "B3", "D4"]]
    chords_A2 = chords_A[:-1] + [["G3", "B3", "D4"]]
    chords_B = [["Eb4", "G4", "Bb4"], ["Bb3", "D4", "F4"], ["Cm4" if False else "C4", "Eb4", "G4"], ["Ab3", "C4", "Eb4"],
                ["Ab3", "C4", "Eb4"], ["Bb3", "D4", "F4"], ["Eb4", "G4", "Bb4"], ["G3", "B3", "D4"]]
    chords_A3 = [["C4", "E4", "G4"], ["G3", "B3", "D4"], ["A3", "C4", "E4"], ["F3", "A3", "C4"],
                 ["F3", "A3", "C4"], ["G3", "B3", "D4"], ["C4", "E4", "G4"], ["C4", "E4", "G4"]]
    chords_bridge = [["G3", "B3", "D4"], ["G3", "B3", "D4"], ["G3", "B3", "D4"], ["G3", "B3", "D4"]]
    chords = chords_intro + chords_A + chords_A2 + chords_B + chords_A3 + chords_bridge
    acc = []
    for c in chords:
        acc += arp(c, 16)

    # --- baixo (triangulo): tonica em oitavas, 8 por compasso ---
    bass = []
    for c in chords:
        root = c[0]
        low = root[:-1] + str(int(root[-1]) - 1)
        bass += [(low, 2), (root, 2)] * 4

    # --- bateria ---
    bar = "K.h.S.h.K.h.S.hh"
    drums = bar * len(chords)

    mel = render_track(melody, step, pulse, duty=0.25, vib=0.004, amp=0.28)
    acc_t = render_track(acc, step, pulse, duty=0.5, amp=0.11, decay=0.03, sustain=0.5)
    bass_t = render_track(bass, step, tri, amp=0.32)
    drum_t = render_drums(drums, step)
    n_bars = len(chords)
    total = int(SR * step * 16 * n_bars)
    tracks = [t[:total] if len(t) >= total else np.pad(t, (0, total - len(t))) for t in (mel, acc_t, bass_t, drum_t)]
    return mix(*tracks)


def title_theme() -> np.ndarray:
    """Tema de titulo: lento, solene, mesma celula melodica da marcha em tempo de hino."""
    bpm = 84
    step = 60 / bpm / 4
    melody = [("C5", 6), ("D5", 2), ("E5", 8), ("G5", 6), ("E5", 2), ("D5", 8),
              ("C5", 6), ("D5", 2), ("E5", 4), ("G5", 4), ("A5", 8), ("G5", 8),
              ("F5", 6), ("E5", 2), ("D5", 8), ("E5", 6), ("D5", 2), ("C5", 8),
              ("B4", 4), ("C5", 4), ("D5", 8), ("C5", 16)]
    chords = [["C4", "E4", "G4"], ["G3", "B3", "D4"], ["A3", "C4", "E4"], ["F3", "A3", "C4"],
              ["F3", "A3", "C4"], ["G3", "B3", "D4"], ["C4", "E4", "G4"], ["C4", "E4", "G4"]]
    acc = []
    for c in chords:
        acc += [(c[0], 4), (c[1], 4), (c[2], 4), (c[1], 4)]
    bass = []
    for c in chords:
        root = c[0]; low = root[:-1] + str(int(root[-1]) - 1)
        bass += [(low, 8), (root, 8)]
    mel = render_track(melody, step, pulse, duty=0.5, vib=0.003, amp=0.26, attack=0.02, decay=0.2, sustain=0.8, release=0.08)
    acc_t = render_track(acc, step, pulse, duty=0.125, amp=0.10, attack=0.01, decay=0.1, sustain=0.6)
    bass_t = render_track(bass, step, tri, amp=0.28)
    total = int(SR * step * 16 * len(chords))
    tracks = [t[:total] if len(t) >= total else np.pad(t, (0, total - len(t))) for t in (mel, acc_t, bass_t)]
    return mix(*tracks)


SONGS = {"battle_march": battle_march, "title_theme": title_theme}


def main() -> None:
    out = ROOT / "assets/music"
    out.mkdir(parents=True, exist_ok=True)
    for name, fn in SONGS.items():
        audio = fn()
        write_wav(out / f"{name}.wav", audio)
        print(f"{name}.wav  {len(audio) / SR:.1f}s")


if __name__ == "__main__":
    main()
