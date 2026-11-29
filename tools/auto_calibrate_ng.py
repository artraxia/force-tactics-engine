"""Calibra o Novo Jogo+ fase a fase: ajusta data/ngplus.json ("offsets": niveis extras por fase) ate a IA,
com um grupo de fim de campanha (promovido, nivel 5, melhor equipamento de loja), vencer LO..HI no NG+1.

    python tools/auto_calibrate_ng.py [rodadas] [N]
"""
import json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 4
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20
LO, HI, MAX_FALLEN = 0.70, 0.87, 3.5
FILE = ROOT / "data/ngplus.json"


def measure(bid):
    out = subprocess.run([sys.executable, str(ROOT / "tools/balance_ngplus.py"), str(N), "1", "5", bid],
                         capture_output=True, text=True, cwd=ROOT).stdout
    m = re.search(r"(\d+)/(\d+)\s+caidos ([\d.]+)", out)
    return int(m.group(1)), float(m.group(3))


def main():
    data = json.loads(FILE.read_text()) if FILE.exists() else {"offsets": {}}
    off = data["offsets"]
    battles = sorted(p.stem for p in (ROOT / "data/battles").glob("battle_*.json"))
    todo, log = battles, {b: [] for b in battles}
    for rnd in range(ROUNDS + 1):
        with ThreadPoolExecutor(8) as ex:
            res = dict(zip(todo, ex.map(measure, todo)))
        nxt = []
        for b, (w, f) in res.items():
            log[b].append(f"{w}/{N} ({f:.1f}) [{off.get(b, 0):+d}]")
            if rnd == ROUNDS:
                continue
            step = 2 if abs(w / N - (LO + HI) / 2) > 0.3 else 1
            if w / N > HI and f <= MAX_FALLEN:
                off[b] = off.get(b, 0) + step; nxt.append(b)
            elif w / N < LO:
                off[b] = off.get(b, 0) - step; nxt.append(b)
        FILE.write_text(json.dumps({"_doc": "Novo Jogo+: niveis extras por fase (tools/auto_calibrate_ng.py).",
                                    "offsets": dict(sorted(off.items()))}, indent=1) + "\n")
        print(f"rodada {rnd}: {len(nxt)} ajustadas", flush=True)
        if not nxt:
            break
        todo = nxt
    text = "\n".join(f"{b}: " + " -> ".join(v) for b, v in log.items())
    (ROOT / "design/calibracao_ngplus.txt").write_text(text + "\n")
    print(text)


main()
