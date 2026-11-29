"""Textos a traduzir: os tr("...") do codigo + os nomes e falas dos dados. Mostra o que falta em data/i18n/<lang>.json.

    python tools/i18n_check.py                 # resumo do ingles
    python tools/i18n_check.py en --missing    # lista o que falta
    python tools/i18n_check.py en --export f   # grava os que faltam em f (JSON {texto: ""}) para traduzir
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
EXTRA = ["Impacto", "Perfuracao"]          # estilos da lanca: comparados no codigo e traduzidos so na tela


def code_strings() -> set[str]:
    out = set()
    for path in list((ROOT / "core").rglob("*.py")) + list((ROOT / "presentation").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                out.add(node.args[0].value)
    return out


def data_strings() -> set[str]:
    out = set(EXTRA)
    load = lambda rel: json.loads((DATA / rel).read_text(encoding="utf-8"))   # noqa: E731
    for c in load("classes.json")["classes"].values():
        out.add(c["name"])
    items = load("items.json")
    for group in ("weapons", "accessories", "consumables", "materials"):
        for it in items[group].values():
            out.add(it["name"])
            if it.get("rarity"):
                out.add(it["rarity"])
    out.add("comum")
    for sp in load("spells.json")["spells"].values():
        out.add(sp["name"])
    for t in load("terrains.json")["terrains"].values():
        out.add(t["name"])
    for f in (DATA / "battles").glob("*.json"):
        b = json.loads(f.read_text(encoding="utf-8"))
        out.add(b["name"])
        if b.get("intro"):
            out.add(b["intro"])
        if (b.get("objective") or {}).get("boss"):
            out.add(b["objective"]["boss"])
        for k in ("name", "greeting"):
            if (b.get("town") or {}).get(k):
                out.add(b["town"][k])
        for e in b["enemies"]:
            out.add(e["name"])
    for f in (DATA / "world").glob("*.json"):
        w = json.loads(f.read_text(encoding="utf-8"))
        out.add(w["name"])
        for p in w["places"].values():
            if p.get("town"):
                out.add(p["town"])
    return {s for s in out if s}


def all_strings() -> set[str]:
    return code_strings() | data_strings()


def fields(s: str) -> list[str]:
    """Marcadores de formato ({name}, {v:g}) de um texto, para conferir a traducao."""
    return sorted(re.findall(r"(?<!\{)\{([^{}]*)\}(?!\})", s))


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    lang = args[0] if args else "en"
    path = DATA / "i18n" / f"{lang}.json"
    table = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    wanted = all_strings()
    missing = sorted(s for s in wanted if not table.get(s))
    bad = sorted(s for s in wanted if table.get(s) and fields(s) != fields(table[s]))
    unused = sorted(set(table) - wanted)
    print(f"{lang}: {len(wanted)} textos, {len(wanted) - len(missing)} traduzidos, {len(missing)} faltando, "
          f"{len(bad)} com marcadores diferentes, {len(unused)} sobrando")
    if "--missing" in sys.argv:
        for s in missing:
            print("  ", repr(s))
        for s in bad:
            print("  marcadores:", repr(s), "->", repr(table[s]))
    if "--export" in sys.argv:
        dest = Path(sys.argv[sys.argv.index("--export") + 1])
        dest.write_text(json.dumps({s: "" for s in missing}, ensure_ascii=False, indent=1), encoding="utf-8")
        print("exportado:", dest)


if __name__ == "__main__":
    main()
