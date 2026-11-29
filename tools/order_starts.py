"""Reordena as posicoes iniciais (start_positions) de cada batalha para o grupo sempre comecar junto.

    python tools/order_starts.py            # reordena todas e reporta
    python tools/order_starts.py --check    # so verifica

A 1a vaga (lider) e a posicao mais central; cada vaga seguinte e a mais proxima das ja escolhidas.
Assim qualquer grupo menor que o numero de vagas (os N primeiros) tambem comeca em bloco.
Uma vaga sem vizinha (distancia de Chebyshev > 1 de todas as anteriores) e reportada como erro.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
Pos = tuple[int, int]


def cheb(a: Pos, b: Pos) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def manh(a: Pos, b: Pos) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def order(points: list[Pos]) -> list[Pos]:
    pts = [tuple(p) for p in points]
    start = min(pts, key=lambda p: (sum(manh(p, q) for q in pts), p[1], p[0]))
    out, rest = [start], [p for p in pts if p != start]
    while rest:
        nxt = min(rest, key=lambda p: (min(cheb(p, q) for q in out), min(manh(p, q) for q in out), manh(p, start), p))
        out.append(nxt)
        rest.remove(nxt)
    return out


def gaps(points: list[Pos]) -> list[int]:
    """Indices das vagas que nao encostam (nem na diagonal) em nenhuma vaga anterior."""
    return [i for i in range(1, len(points)) if min(cheb(points[i], q) for q in points[:i]) > 1]


def main() -> None:
    check = "--check" in sys.argv
    bad = 0
    for f in sorted((ROOT / "data/battles").glob("*.json")):
        text = f.read_text(encoding="utf-8")
        d = json.loads(text)
        new = order(d["start_positions"])
        g = gaps(new)
        if g:
            bad += 1
            print(f"{d['id']}: vagas soltas {[new[i] for i in g]}")
        if not check and [list(p) for p in new] != d["start_positions"]:
            d["start_positions"] = [list(p) for p in new]
            f.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"{d['id']}: reordenada")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
