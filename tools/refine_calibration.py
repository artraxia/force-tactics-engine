"""Meio passo de calibracao: sobe/desce 1 nivel so em METADE dos inimigos (alternados), para as fases que
ficam oscilando entre faceis e dificeis com passos de 1 nivel inteiro. Depois de tools/auto_calibrate.py."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auto_calibrate import HI, LO, MAX_FALLEN, N, ROOT, SKIP, measure  # noqa: E402


def half_shift(bid: str, delta: int, parity: int) -> None:
    p = ROOT / "data/battles" / f"{bid}.json"
    b = json.loads(p.read_text(encoding="utf-8"))
    for i, e in enumerate(b["enemies"]):
        if i % 2 == parity:
            e["level"] = max(1, e.get("level", 1) + delta)
    p.write_text(json.dumps(b, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def fix(bid: str) -> str:
    wins, fallen = measure(bid)
    hist = [f"{wins}/{N} ({fallen:.1f})"]
    rate = wins / N
    if rate < LO:                                  # dificil: desce metade; se ainda dificil, a outra metade
        for parity in (0, 1):
            half_shift(bid, -1, parity)
            wins, fallen = measure(bid); rate = wins / N
            hist.append(f"-1/2 -> {wins}/{N} ({fallen:.1f})")
            if rate >= LO:
                break
    elif rate > HI and fallen <= MAX_FALLEN:       # facil: sobe metade; se passar do ponto, volta
        half_shift(bid, +1, 0)
        w2, f2 = measure(bid)
        if w2 / N < LO - 0.06:
            half_shift(bid, -1, 0)
            hist.append(f"+1/2 -> {w2}/{N} ({f2:.1f}) desfeito")
        else:
            hist.append(f"+1/2 -> {w2}/{N} ({f2:.1f})")
    return f"{bid}: " + " ; ".join(hist)


def main() -> None:
    battles = sorted(p.stem for p in (ROOT / "data/battles").glob("battle_*.json") if p.stem not in SKIP)
    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(fix, battles))
    text = "\n".join(out)
    (ROOT / "design/calibracao_refino.txt").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
