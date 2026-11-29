"""Efeitos sonoros 16-bit sintetizados (mesmo motor FM da trilha). Gera assets/sfx/<nome>_<k>.ogg.

    python tools/sfx16.py            # todos
    python tools/sfx16.py hit crit   # so alguns

Cada efeito tem 3 variacoes (semente e afinacao levemente diferentes) para nao cansar o ouvido.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from music16 import SR, TWO_PI, fm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets/sfx"
VARIANTS = (1.0, 0.94, 1.07)


# ============================ blocos ============================
def secs(d: float) -> int:
    return int(SR * d)


def tvec(n: int) -> np.ndarray:
    return np.arange(n) / SR


def noise(n: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).uniform(-1, 1, n)


def svf(x: np.ndarray, fc, q: float = 0.7, mode: str = "bp") -> np.ndarray:
    """Filtro de estado variavel (corte pode variar no tempo): lp / bp / hp."""
    n = len(x)
    fc = np.broadcast_to(np.asarray(fc, dtype=float), (n,))
    f = 2 * np.sin(np.pi * np.clip(fc, 20, SR / 6) / SR)
    damp = 1 / q
    low = band = 0.0
    out = np.empty(n)
    for i in range(n):
        high = x[i] - low - damp * band
        band += f[i] * high
        low += f[i] * band
        out[i] = low if mode == "lp" else band if mode == "bp" else high
    return out


def env_exp(n: int, tau: float, attack: float = 0.002) -> np.ndarray:
    t = tvec(n)
    return np.exp(-t / tau) * np.clip(t / attack, 0, 1)


def sweep(f0: float, f1: float, n: int, curve: float = 1.0) -> np.ndarray:
    k = np.linspace(0, 1, n) ** curve
    return TWO_PI * np.cumsum(f0 * (f1 / f0) ** k) / SR


def mix(*parts) -> np.ndarray:
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[: len(p)] += p
    return out


def at(sig: np.ndarray, delay: float) -> np.ndarray:
    return np.concatenate([np.zeros(secs(delay)), sig])


def metal(freqs, dur: float, tau: float, seed: int) -> np.ndarray:
    """Parciais inarmonicas com decaimento: espada, escudo, sino."""
    n = secs(dur)
    t = tvec(n)
    rng = np.random.default_rng(seed)
    out = np.zeros(n)
    for k, f in enumerate(freqs):
        out += np.sin(TWO_PI * f * t + rng.uniform(0, 6)) * np.exp(-t / (tau / (1 + 0.35 * k))) / (1 + 0.4 * k)
    return out


def whoosh(dur: float, f0: float, f1: float, seed: int, q: float = 1.4) -> np.ndarray:
    n = secs(dur)
    k = np.linspace(0, 1, n)
    fc = f0 * (f1 / f0) ** k
    shape = np.sin(np.pi * k) ** 1.5
    return svf(noise(n, seed), fc, q, "bp") * shape * 1.6


def thump(f0: float, f1: float, dur: float, tau: float) -> np.ndarray:
    n = secs(dur)
    return np.sin(sweep(f0, f1, n, 0.5)) * env_exp(n, tau)


def blip(f: float, dur: float, duty_harm: int = 5) -> np.ndarray:
    """Onda quase quadrada curta (interface)."""
    n = secs(dur)
    t = tvec(n)
    w = sum(np.sin(TWO_PI * f * (2 * h + 1) * t) / (2 * h + 1) for h in range(duty_harm))
    return w * env_exp(n, dur / 2.5, 0.003)


def bell(f: float, dur: float, tau: float) -> np.ndarray:
    n = secs(dur)
    return fm(f, n, [(3.5, 2.0, 0.2, tau / 3)]) * env_exp(n, tau, 0.004)


# ============================ efeitos ============================
def swing_blade(p, s):      # espada / adaga: assobio agudo
    return whoosh(0.22, 900 * p, 4200 * p, s, 2.0)


def swing_heavy(p, s):      # machado: arco largo e grave
    return mix(whoosh(0.34, 250 * p, 1500 * p, s, 1.2), whoosh(0.34, 180 * p, 700 * p, s + 9, 0.9) * 0.6)


def swing_pierce(p, s):     # lanca / estocada: rapido e seco
    return whoosh(0.15, 1600 * p, 700 * p, s, 2.5)


def swing_bow(p, s):        # corda do arco + flecha passando
    n = secs(0.25)
    string = fm(220 * p, n, [(1, 3.0, 0.3, 0.02)]) * env_exp(n, 0.07)
    string *= np.sin(TWO_PI * 9 * tvec(n)) * 0.3 + 0.7
    return mix(string * 0.8, at(whoosh(0.18, 2500 * p, 5000 * p, s, 3.0) * 0.5, 0.05))


def swing_staff(p, s):      # cajado: zunido grave e curto
    return whoosh(0.2, 400 * p, 1200 * p, s, 1.0)


def swing_claw(p, s):       # monstros: rosnado + garras
    n = secs(0.3)
    growl = svf(noise(n, s), 300 * p, 4, "bp") * (1 + 0.8 * np.sin(TWO_PI * 32 * tvec(n)))
    growl *= np.sin(np.pi * np.linspace(0, 1, n))
    return mix(growl * 1.4, at(whoosh(0.12, 2000 * p, 3500 * p, s + 1, 2), 0.16) * 0.8)


def swing_fist(p, s):       # soco / chute: deslocamento de ar curto e encorpado
    return mix(whoosh(0.13, 600 * p, 2600 * p, s, 1.6) * 1.1, whoosh(0.13, 300 * p, 900 * p, s + 4, 1.0) * 0.5)


def _voice(f0: np.ndarray, f1, f2, s: int, rasp: float = 0.35) -> np.ndarray:
    """Voz: pulso glotal com tremor (jitter) + 2 formantes (vogal) que podem deslizar; rasp = rouquidao."""
    n = len(f0)
    rng = np.random.default_rng(s)
    jitter = 1 + svf(rng.normal(0, 1, n), 30, 0.7, "lp") * 0.08
    ph = TWO_PI * np.cumsum(f0 * jitter) / SR
    glot = np.zeros(n)
    for h in range(1, 24):
        glot += np.sin(h * ph) / h
    glot *= 1 + rasp * svf(noise(n, s + 1), 90, 0.8, "bp") * 3          # aspereza (voz rasgada)
    v = svf(glot, f1, 6, "bp") * 1.5 + svf(glot, f2, 8, "bp") * 0.9 + svf(glot, 3000, 4, "bp") * 0.35
    return v + svf(noise(n, s + 2), f2, 1.5, "bp") * 0.25               # sopro


def _room(x: np.ndarray, wet: float = 0.22) -> np.ndarray:
    """Eco curto de sala (tatame): 3 reflexoes."""
    out = np.concatenate([x, np.zeros(secs(0.2))])
    for d, g in ((0.031, 0.5), (0.053, 0.35), (0.087, 0.22)):
        k = secs(d)
        out[k:k + len(x)] += x * g * wet / 0.5
    return out


def kiai(p, s):             # grito de luta "ki-AI!": silaba curta + vogal longa subindo e caindo, rouca, com eco
    # "k": estalo de ar
    kb = svf(noise(secs(0.025), s), 2500, 1.2, "bp") * env_exp(secs(0.025), 0.008, 0.001) * 0.8
    # "ki": curta e aguda (vogal i)
    n1 = secs(0.085)
    t1 = tvec(n1)
    ki = _voice(260 * p * (1 + 0.1 * t1 / t1[-1]), 330, 2300 * p, s, 0.2) * env_exp(n1, 0.05, 0.006)
    # "AI!": sobe rapido, sustenta e cai; formantes deslizam de "a" para "i" no fim
    n2 = secs(0.5)
    k = np.linspace(0, 1, n2)
    f0 = p * (250 + 110 * np.clip(k / 0.12, 0, 1) - 150 * np.clip((k - 0.45) / 0.55, 0, 1) ** 1.5)
    f1 = 820 - 430 * np.clip((k - 0.6) / 0.4, 0, 1)
    f2 = (1250 + 900 * np.clip((k - 0.6) / 0.4, 0, 1)) * p
    env = np.clip(k / 0.04, 0, 1) * (1 - np.clip((k - 0.55) / 0.45, 0, 1)) ** 1.3
    ai = np.tanh(_voice(f0, f1, f2, s + 5, 0.45) * 1.8) * env            # saturacao: forca no grito
    voice = mix(kb, at(ki, 0.01), at(ai, 0.115))
    return _room(voice * 1.2)


def smoke(p, s):            # bomba de fumaca: estalo abafado + chiado de gas se espalhando
    pop = thump(180 * p, 60 * p, 0.18, 0.05) * 1.3
    crack = svf(noise(secs(0.03), s), 2500 * p, 0.8, "bp") * env_exp(secs(0.03), 0.006, 0.0005)
    n = secs(0.7)
    k = np.linspace(0, 1, n)
    hiss = svf(noise(n, s + 2), (3200 - 1800 * k) * p, 0.6, "bp") * np.sin(np.pi * k) ** 0.7 * (1 - k) * 0.9
    return mix(pop, crack, at(hiss, 0.02))


def seiken_hit(p, s):       # soco reto pesado: estalo seco + baque grave do corpo
    n = secs(0.3)
    snap = svf(noise(secs(0.04), s), 3200 * p, 0.9, "bp") * env_exp(secs(0.04), 0.007, 0.0005) * 1.6
    body = thump(110 * p, 42 * p, 0.3, 0.1) * 1.6
    crunch = svf(noise(n, s + 3), 900 * p, 1.0, "bp") * env_exp(n, 0.03) * 0.9
    return mix(snap, body, crunch)


def swing_kick(p, s):       # chute circular: deslocamento de ar longo acompanhando o giro
    return mix(whoosh(0.24, 350 * p, 2400 * p, s, 1.2) * 1.2, whoosh(0.24, 180 * p, 700 * p, s + 4, 0.9) * 0.6)


def kick_hit(p, s):         # peito do pe acertando: "tapa" estalado + baque
    slap = svf(noise(secs(0.06), s), 2200 * p, 0.7, "bp") * env_exp(secs(0.06), 0.012, 0.0005) * 1.8
    body = thump(150 * p, 55 * p, 0.25, 0.07) * 1.2
    return mix(slap, at(body, 0.004))


def ki_blast(p, s):         # rajada de energia do dragao: rugido + explosao
    n = secs(0.6)
    roar = svf(noise(n, s), np.linspace(400, 1400, n) * p, 2, "bp") * np.sin(np.pi * np.linspace(0, 1, n)) * 2
    boom = thump(120 * p, 40 * p, 0.5, 0.18) * 1.2
    sizzle = svf(noise(n, s + 5), 4500, 1, "hp") * env_exp(n, 0.2, 0.05) * 0.5
    return mix(roar, at(boom, 0.12), sizzle)


def hit(p, s):              # golpe na carne: baque + estalo
    n = secs(0.25)
    crunch = svf(noise(n, s), 1800 * p, 0.8, "bp") * env_exp(n, 0.025)
    return mix(thump(160 * p, 45 * p, 0.25, 0.08) * 1.2, crunch * 1.3,
               svf(noise(secs(0.05), s + 3), 4000, 0.7, "hp") * env_exp(secs(0.05), 0.006) * 0.6)


def crit(p, s):             # critico: baque forte + "shing" metalico
    base = hit(p, s) * 1.25
    boom = thump(90 * p, 35 * p, 0.45, 0.16) * 1.1
    shing = metal([2630 * p, 3950 * p, 5310 * p, 7020 * p], 0.6, 0.22, s) * 0.45
    return mix(base, boom, at(shing, 0.01))


def miss(p, s):             # esquiva: o golpe passa direto
    return mix(whoosh(0.2, 3000 * p, 1100 * p, s, 1.8) * 0.9,
               at(svf(noise(secs(0.06), s + 2), 500, 1.0, "lp") * env_exp(secs(0.06), 0.015) * 0.6, 0.18))


def block(p, s):            # bloqueio: escudo / armadura
    clank = metal([520 * p, 1310 * p, 2250 * p, 3170 * p], 0.35, 0.09, s)
    click = svf(noise(secs(0.03), s), 3000, 0.8, "bp") * env_exp(secs(0.03), 0.004)
    return mix(clank * 1.1, click * 1.2, thump(120 * p, 70 * p, 0.12, 0.03) * 0.6)


def kill(p, s):             # derrota: queda grave descendo
    n = secs(0.7)
    fall = np.sin(sweep(260 * p, 55 * p, n, 0.7)) * env_exp(n, 0.3, 0.01)
    body = svf(noise(n, s), 220, 1.0, "lp") * env_exp(n, 0.12)
    return mix(fall * 0.8, at(body * 1.6, 0.18), at(thump(110, 40, 0.3, 0.1), 0.2))


def alert(p, s):            # contra-ataque / ataque duplo
    return mix(blip(1320 * p, 0.07) * 0.6, at(blip(1760 * p, 0.09) * 0.6, 0.075))


def hesitate(p, s):         # "hm?" descendente
    n = secs(0.32)
    return np.sin(sweep(700 * p, 330 * p, n)) * np.sin(np.pi * np.linspace(0, 1, n)) * 0.6


def cast(p, s):             # preparo de magia: brilho subindo
    parts = [at(bell(f * p, 0.4, 0.15) * 0.35, i * 0.05) for i, f in enumerate((523, 659, 784, 1047, 1319))]
    n = secs(0.35)
    shimmer = svf(noise(n, s), np.linspace(2000, 7000, n), 3, "bp") * np.sin(np.pi * np.linspace(0, 1, n)) * 0.4
    return mix(shimmer, *parts)


def fire(p, s):             # chama: rugido + crepitar
    n = secs(0.7)
    roar = svf(noise(n, s), 500 * p, 0.7, "lp") * np.sin(np.pi * np.linspace(0, 1, n) ** 0.6) * 2.2
    rng = np.random.default_rng(s)
    crackle = np.zeros(n)
    for _ in range(22):
        i = rng.integers(0, n - 800)
        crackle[i:i + 800] += svf(noise(800, int(i)), 3500, 1, "bp") * env_exp(800, 0.003) * rng.uniform(0.4, 1)
    return mix(roar, crackle * 1.2)


def ice(p, s):              # gelo: cristais
    rng = np.random.default_rng(s)
    parts = [at(bell(rng.uniform(1800, 3600) * p, 0.35, 0.12) * 0.3, rng.uniform(0, 0.35)) for _ in range(9)]
    n = secs(0.5)
    hiss = svf(noise(n, s), 6000, 0.8, "hp") * env_exp(n, 0.15, 0.03) * 0.4
    return mix(hiss, *parts)


def bolt(p, s):             # raio: estalo + zumbido eletrico
    n = secs(0.55)
    rng = np.random.default_rng(s)
    f = np.repeat(rng.uniform(80, 400, n // 400 + 1) * p, 400)[:n]
    buzz = np.sign(np.sin(TWO_PI * np.cumsum(f) / SR)) * env_exp(n, 0.18) * 0.35
    crack = noise(secs(0.08), s) * env_exp(secs(0.08), 0.015) * 1.3
    return mix(crack, svf(buzz, 2500, 0.7, "lp") * 1.4, at(thump(70, 35, 0.4, 0.15), 0.02))


def drain(p, s):            # dreno: succao subindo
    n = secs(0.6)
    k = np.linspace(0, 1, n)
    suck = svf(noise(n, s), 300 * (12 ** k) * p, 4, "bp") * k ** 1.5 * 1.6
    tone = np.sin(sweep(180 * p, 600 * p, n)) * k * 0.25
    return mix(suck, tone)


def heal(p, s):             # cura: arpejo brilhante subindo
    return mix(*[at(bell(f * p, 0.7, 0.3) * 0.4, i * 0.08) for i, f in enumerate((784, 988, 1175, 1568, 1976))])


def level_up(p, s):         # fanfarrinha
    notes = [(523, 0.0), (659, 0.09), (784, 0.18), (1047, 0.27)]
    parts = [at(fm(f * p, secs(0.5 if i == 3 else 0.12), [(1, 1.2, 0.4, 0.05)]) *
                env_exp(secs(0.5 if i == 3 else 0.12), 0.25 if i == 3 else 0.06) * 0.5, t)
             for i, (f, t) in enumerate(notes)]
    return mix(*parts, at(bell(2093 * p, 0.6, 0.25) * 0.2, 0.27))


def cursor(p, s):
    return blip(1480 * p, 0.035) * 0.35


def confirm(p, s):
    return mix(blip(988 * p, 0.05) * 0.4, at(blip(1480 * p, 0.07) * 0.4, 0.045))


def cancel(p, s):
    return mix(blip(740 * p, 0.05) * 0.4, at(blip(494 * p, 0.07) * 0.4, 0.045))


def coin(p, s):             # compra / venda
    return mix(bell(1976 * p, 0.12, 0.05) * 0.5, at(bell(2637 * p, 0.4, 0.15) * 0.5, 0.07))


def step(p, s):             # passo no mapa
    n = secs(0.07)
    return svf(noise(n, s), 900 * p, 0.8, "lp") * env_exp(n, 0.015) * 1.4


EFFECTS = {f.__name__: f for f in (
    swing_blade, swing_heavy, swing_pierce, swing_bow, swing_staff, swing_claw, swing_fist, kiai, smoke, seiken_hit, swing_kick, kick_hit, ki_blast, hit, crit, miss, block, kill,
    alert, hesitate, cast, fire, ice, bolt, drain, heal, level_up, cursor, confirm, cancel, coin, step)}


def render(fn, k: int) -> np.ndarray:
    x = fn(VARIANTS[k], 11 + 7 * k)
    x = x / (np.abs(x).max() or 1) * 0.89
    fade = min(len(x), secs(0.01))
    x[-fade:] *= np.linspace(1, 0, fade)                       # sem estalo no fim
    return x


def main() -> None:
    import soundfile as sf
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1:]
    total = 0
    for name, fn in EFFECTS.items():
        if only and name not in only:
            continue
        for k in range(len(VARIANTS)):
            path = OUT / f"{name}_{k}.ogg"
            sf.write(str(path), render(fn, k), SR, format="OGG", subtype="VORBIS")
            total += path.stat().st_size
    print(f"{len(list(OUT.glob('*.ogg')))} arquivos em assets/sfx ({total / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
