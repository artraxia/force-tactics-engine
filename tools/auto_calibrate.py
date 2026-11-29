"""Calibra o nivel dos inimigos fase a fase ate a vitoria da IA (com compras realistas) cair na faixa alvo.

    python tools/auto_calibrate.py [rodadas] [N]

Meta (modo "orcamento" de balance_report_screens.py): LO..HI vitorias em N, e caidos <= MAX_FALLEN.
Acima da faixa: inimigos +1 nivel; abaixo: -1 nivel (minimo 1). As fases em SKIP ficam como estao.
Grava data/battles/*.json e um relatorio em design/calibracao.txt.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20
LO, HI = 0.72, 0.87           # 15..17 de 20
MAX_FALLEN = 3.5
SKIP = {"battle_01", "battle_02", "battle_03"}


def measure(bid: str) -> tuple[int, float]:
    out = subprocess.run([sys.executable, str(ROOT / "tools/balance_report_screens.py"), str(N), "orcamento", bid],
                         capture_output=True, text=True, cwd=ROOT).stdout
    m = re.search(r"(\d+)/(\d+)\s+caidos ([\d.]+)", out)
    return int(m.group(1)), float(m.group(3))


def shift(bid: str, delta: int) -> None:
    p = ROOT / "data/battles" / f"{bid}.json"
    b = json.loads(p.read_text(encoding="utf-8"))
    for e in b["enemies"]:
        e["level"] = max(1, e.get("level", 1) + delta)
    p.write_text(json.dumps(b, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    battles = sorted(p.stem for p in (ROOT / "data/battles").glob("battle_*.json"))
    todo = [b for b in battles if b not in SKIP]
    log = {b: [] for b in battles}
    for rnd in range(ROUNDS + 1):
        with ThreadPoolExecutor(8) as ex:
            res = dict(zip(todo, ex.map(measure, todo)))
        nxt = []
        for bid, (wins, fallen) in res.items():
            rate = wins / N
            log[bid].append(f"{wins}/{N} ({fallen:.1f})")
            if rnd == ROUNDS:
                continue
            if rate > HI and fallen <= MAX_FALLEN:
                shift(bid, +1); log[bid].append("+1"); nxt.append(bid)
            elif rate < LO:
                shift(bid, -1); log[bid].append("-1"); nxt.append(bid)
        print(f"rodada {rnd}: {len(nxt)} fases ajustadas", flush=True)
        if not nxt:
            break
        todo = nxt
    lines = [f"{b}: " + " -> ".join(v) for b, v in log.items() if v]
    (ROOT / "design/calibracao.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
