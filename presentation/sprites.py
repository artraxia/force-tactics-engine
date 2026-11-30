"""Carrega os sprites das classes (assets/sprites/<classe>.png) com cache de versoes espelhadas/ampliadas."""
from __future__ import annotations

from pathlib import Path

import pygame

FRAME = 32   # tamanho padrao (sem sheet); cada sheet define o seu: largura // 2
TEAM_ROW = {"ally": 0, "enemy": 1}


class SpriteBank:
    def __init__(self, sprites_dir: Path):
        self.dir = Path(sprites_dir)
        self._sheets: dict[str, pygame.Surface | None] = {}
        self._cache: dict[tuple, pygame.Surface] = {}
        self._exists: dict[str, bool] = {}

    def id_for(self, ch) -> str:
        """Sprite do personagem conforme o equipamento: <classe>__<tipo de arma>__<visual da armadura>[__<mao 2>].

        Variantes ficam em assets/sprites/<id>.png (+ strips/<id>.png). Sem a variante exata, tenta a mesma arma
        com a roupa base e, por fim, a propria classe (ex.: guerreiro de espada sem armadura = "warrior")."""
        cls = ch.char_class.id
        wtype = ch.weapon.type if ch.weapon else "none"
        armor = ch.equipment.get("armor")
        look = (armor.look if armor and armor.look else "base")
        # mao secundaria: escudo ("shield") ou 2a arma ("dual_<tipo>"); sem a variante, cai na de mao vazia
        if "offhand" in ch.equipment:
            hand = "shield"
        elif getattr(ch, "offhand", None) is not None:
            hand = f"dual_{ch.offhand.type}"
        else:
            hand = "empty"          # mao livre (ex.: centauro sem escudo); sem variante, usa a normal
        keys = [f"{cls}__{wtype}__{look}__{hand}", f"{cls}__{wtype}__base__{hand}", f"{cls}__{hand}",
                f"{cls}__{wtype}__{look}", f"{cls}__{wtype}__base"]
        for key in keys:
            if key not in self._exists:
                self._exists[key] = (self.dir / f"{key}.png").exists()
            if self._exists[key]:
                return key
        return cls

    def _sheet(self, class_id: str) -> pygame.Surface | None:
        if class_id not in self._sheets:
            path = self.dir / f"{class_id}.png"
            self._sheets[class_id] = pygame.image.load(str(path)).convert_alpha() if path.exists() else None
        return self._sheets[class_id]

    def frame(self, class_id: str, team: str, index: int, face_left: bool = False,
              scale: int = 1) -> pygame.Surface:
        key = (class_id, team, index % 2, face_left, scale)
        if key not in self._cache:
            self._cache[key] = self._build(*key)
        return self._cache[key]

    def _build(self, class_id, team, index, face_left, scale) -> pygame.Surface:
        sheet = self._sheet(class_id)
        if sheet is None:  # sem sprite: circulo com a cor do time
            surf = pygame.Surface((FRAME, FRAME), pygame.SRCALPHA)
            color = (60, 110, 230) if team == "ally" else (210, 50, 50)
            pygame.draw.circle(surf, color, (FRAME // 2, FRAME // 2), FRAME // 2 - 3)
        else:
            size = sheet.get_width() // 2   # sheets de 32 ou 48 px convivem
            surf = sheet.subsurface((index * size, TEAM_ROW.get(team, 1) * size, size, size)).copy()
        if face_left:
            surf = pygame.transform.flip(surf, True, False)
        if scale != 1:
            w, h = surf.get_size()
            surf = pygame.transform.scale(surf, (w * scale, h * scale))  # vizinho mais proximo: pixel art nitida
        return surf


# ---------- tiras de 12 poses (assets/sprites/strips/<classe>.png, 12 x 64 px) ----------
# indices: 0 parado, 1 respirando, 2/3 andar, 4 correr, 5 agachado, 6 preparo, 7 golpe, 8 recuo,
#          9 dano, 10 especial, 11 derrotado
POSE_IDLE, POSE_BREATH, POSE_WALK_A, POSE_WALK_B, POSE_RUN, POSE_CROUCH = 0, 1, 2, 3, 4, 5
POSE_WINDUP, POSE_STRIKE, POSE_FOLLOW, POSE_HURT, POSE_SPECIAL, POSE_DEFEATED = 6, 7, 8, 9, 10, 11
STRIP_FRAMES = 12
# folha de tecnicas (strips/<classe>__tech.png, 12 quadros): indices a partir de TECH no lugar dos da tira normal
TECH = 100
TECH_POSES = {"seiken": (TECH + 0, TECH + 1, TECH + 2), "mawashi_geri": (TECH + 3, TECH + 4, TECH + 5),
              "kiai": (TECH + 6, TECH + 7, TECH + 8), "ibuki": (TECH + 9, TECH + 10, TECH + 10)}
TECH_GUARD = TECH + 2          # volta a guarda: substitui o "recuo" (chute) do ataque normal do monge
TECH_BOW = TECH + 11
TECH_FALLBACK = {0: POSE_WINDUP, 1: POSE_STRIKE, 2: POSE_IDLE, 3: POSE_WINDUP, 4: POSE_FOLLOW, 5: POSE_CROUCH,
                 6: POSE_WINDUP, 7: POSE_SPECIAL, 8: POSE_IDLE, 9: POSE_IDLE, 10: POSE_IDLE, 11: POSE_IDLE}
NO_TINT = {"goblin", "goblin_king", "dire_wolf", "giant_bat", "kobold", "goblin_shaman", "bandit", "orc", "orc_warlord"}   # monstros: arte propria, sem tom vermelho
STRIP_ALIAS = {"archmage": "mage", "bishop": "priest", "tide_lord": "merman", "paladin": "knight",
               "lich": "necromancer", "sniper": "archer", "turtle_bishop": "turtle_priest", "dragon_master": "monk"}   # promovidos sem tira propria


def _enemy_tint(surf: pygame.Surface) -> pygame.Surface:
    """Mesma tonalizacao de tools/build_sprite.py: puxa para o vermelho."""
    out = surf.copy()
    try:
        import numpy as np
        arr = pygame.surfarray.pixels3d(out)
        a = arr.astype(int)
        a[..., 0] = np.minimum(255, a[..., 0] * 115 // 100 + 20)
        a[..., 1] = a[..., 1] * 8 // 10
        a[..., 2] = a[..., 2] * 8 // 10
        arr[...] = a.astype("uint8")
        del arr
    except ImportError:   # sem numpy: tinge com um overlay vermelho
        red = pygame.Surface(out.get_size(), pygame.SRCALPHA)
        red.fill((255, 40, 40, 70))
        out.blit(red, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return out


def _strip_path(bank: SpriteBank, class_id: str) -> Path:
    own = bank.dir / "strips" / f"{class_id}.png"
    if own.exists():           # promovido com animacao propria
        return own
    return bank.dir / "strips" / f"{STRIP_ALIAS.get(class_id, class_id)}.png"


def _strip(self: SpriteBank, class_id: str, hd: bool = False, tech: bool = False) -> pygame.Surface | None:
    """Tira de 12 poses. hd=True: versao de 128 px (strips_hd/), usada na tela lateral; senao a de 64.
    tech=True: folha de tecnicas da classe (<classe>__tech.png), se existir."""
    key = ("strip_hd" if hd else "strip", class_id, tech)
    if key not in self._sheets:
        path = _strip_path(self, class_id)
        if tech:
            path = path.with_name(path.stem + "__tech.png")
            own = self.dir / "strips" / f"{class_id}__tech.png"
            if own.exists():
                path = own
        if hd:
            path = path.parent.parent / "strips_hd" / path.name
        self._sheets[key] = pygame.image.load(str(path)).convert_alpha() if path.exists() else None
    return self._sheets[key]


def has_poses(self: SpriteBank, class_id: str) -> bool:
    return _strip(self, class_id) is not None


def has_tech(self: SpriteBank, class_id: str) -> bool:
    return _strip(self, class_id, tech=True) is not None


def pose(self: SpriteBank, class_id: str, team: str, index: int, face_left: bool = False,
         scale: int = 1) -> pygame.Surface:
    """Quadro `index` (0..11) da tira da classe; sem tira, cai no sprite parado normal.
    index >= TECH: quadro da folha de tecnicas (sem a folha, usa a pose equivalente da tira normal)."""
    tech = index >= TECH
    if tech:
        if not has_tech(self, class_id):
            return pose(self, class_id, team, TECH_FALLBACK[index - TECH], face_left, scale)
        index -= TECH
    hd = None
    if scale >= 2 and scale % 2 == 0:            # ampliacao par: usa a tira de 128 com metade do zoom (mais detalhe)
        hd = _strip(self, class_id, hd=True, tech=tech)
    strip = hd if hd is not None else _strip(self, class_id, tech=tech)
    if hd is not None:
        scale //= 2
    if strip is None:
        return self.frame(class_id, team, index % 2, face_left, scale)
    key = ("pose", class_id, team, index % STRIP_FRAMES, face_left, scale, hd is not None, tech)
    if key not in self._cache:
        size = strip.get_height()
        # quadros largos (folha de tecnicas com golpes largos): a folha tem 12 quadros mais largos que altos
        fw = strip.get_width() // STRIP_FRAMES if strip.get_width() // size > STRIP_FRAMES else size
        surf = strip.subsurface(((index % STRIP_FRAMES) * fw, 0, fw, size)).copy()
        if team != "ally" and class_id not in NO_TINT:
            surf = _enemy_tint(surf)
        if face_left:
            surf = pygame.transform.flip(surf, True, False)
        if scale != 1:
            surf = pygame.transform.scale(surf, (fw * scale, size * scale))
        self._cache[key] = surf
    return self._cache[key]


SpriteBank.has_poses = has_poses
SpriteBank.has_tech = has_tech
SpriteBank.pose = pose
