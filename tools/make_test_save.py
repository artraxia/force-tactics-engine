"""Cria um save de teste que comeca direto numa batalha (sem tocar no slot1 do jogador).

    python tools/make_test_save.py battle_11 [--slot teste_cap2] [--level 8] [--gold 3000] [--tier 2]
    python main.py --slot teste_cap2
    python tools/make_test_save.py battle_11 --slot teste_sincrono --party Aldo,Fiora,Elias,Borg,...
        (--party: grupo na ordem das posicoes iniciais da batalha)
    python tools/make_test_save.py fim --slot teste_ngplus --level 5 --promote --gold 20000 --tier 3
        ("fim" = campanha concluida: a tela de titulo oferece o Novo Jogo+; --promote promove no 20 e sobe ate --level)

Todo o elenco sobe ate --level, recebe a melhor arma de loja do --tier para a sua classe e ervas;
as batalhas anteriores da cadeia ficam como concluidas (o mapa-mundi mostra as bandeiras).
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.characters import GameCatalog  # noqa: E402
from core.characters.progression import can_promote, level_up, promote  # noqa: E402
from core.events import load_battle_definition, new_campaign, save_campaign  # noqa: E402

DATA = ROOT / "data"


def main() -> None:
    args = sys.argv[1:]
    opt = lambda name, default: args[args.index(name) + 1] if name in args else default  # noqa: E731
    target = args[0] if args and not args[0].startswith("--") else "battle_11"
    slot, level = opt("--slot", "teste_cap2"), int(opt("--level", 8))
    gold, tier = int(opt("--gold", 3000)), int(opt("--tier", 2))
    if slot == "slot1":
        sys.exit("slot1 e o save do jogador: escolha outro nome")
    catalog = GameCatalog.from_dir(DATA)
    rng = random.Random(7)
    state = new_campaign(DATA, catalog, rng)
    bid = state.battle_id
    while bid != (None if target == "fim" else target):   # cadeia ate a batalha pedida
        if bid is None:
            sys.exit(f"{target} nao esta na cadeia de batalhas")
        state.completed.append(bid)
        bid = load_battle_definition(DATA, bid).next
    state.battle_id = None if target == "fim" else target
    first = state.completed[0] if state.completed else state.battle_id
    for ch in state.everyone:
        if "--promote" in args:
            while ch.level < 20:
                level_up(ch, rng)
            if can_promote(ch):
                promote(ch, catalog)
        while ch.level < level:
            level_up(ch, rng)
        kinds = [ch.weapon.type] if ch.weapon else ch.char_class.weapon_types   # mesmo tipo que ja usa
        shop = [w for w in catalog.weapons.values()
                if w.type in kinds and w.tier == tier and w.price > 0 and ch.can_equip(w)]
        if shop:
            ch.equip_weapon(catalog.get_weapon(max(shop, key=lambda w: w.attack).id, 0))
        while len(ch.items) < 2 and ch.add_item("herb"):
            pass
        ch.full_restore()
    state.inventory.gold = gold
    size_from = first if target == "fim" else target
    size = len(load_battle_definition(DATA, size_from).start_positions)
    party = opt("--party", "")      # nomes separados por virgula, na ordem das posicoes iniciais
    state.set_party(party.split(",")[:size] if party else state.suggested_party(size))
    path = ROOT / "saves" / f"{slot}.json"
    save_campaign(path, state)
    print(f"{path.relative_to(ROOT)}: {target}, {len(state.everyone)} herois Nv{level}, {gold} ouro, armas tier {tier}")
    print("grupo:", ", ".join(f"{c.name} ({c.char_class.name}, {c.weapon.name if c.weapon else '-'})" for c in state.party))


if __name__ == "__main__":
    main()
