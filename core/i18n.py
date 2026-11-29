"""Idiomas: o texto-fonte do jogo e o portugues; as traducoes ficam em data/i18n/<codigo>.json ({portugues: traducao}).

    tr("Loja de Armas")                      -> "Weapon Shop" em ingles
    tr("{name} ataca!", name=unit.name)      -> o modelo e traduzido e depois preenchido

O idioma e lido de saves/settings.json ("language") quando este modulo e importado, antes de qualquer outro texto
do jogo; trocar o idioma no titulo grava a preferencia e reinicia o jogo. Texto sem traducao sai em portugues
(tools/i18n_check.py lista o que falta). Python puro: sem pygame.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = {"pt": "Português", "en": "English"}
DEFAULT = "pt"

_lang = DEFAULT
_table: dict[str, str] = {}


def _saved_language() -> str:
    env = os.environ.get("FT_LANG")
    if env:
        return env
    try:
        prefs = json.loads((ROOT / "saves" / "settings.json").read_text(encoding="utf-8"))
        return prefs.get("language", DEFAULT)
    except (OSError, ValueError):
        return DEFAULT


def set_language(code: str) -> None:
    global _lang, _table
    _lang = code if code in LANGUAGES else DEFAULT
    _table = {}
    if _lang != DEFAULT:
        try:
            _table = json.loads((ROOT / "data" / "i18n" / f"{_lang}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _table = {}


def language() -> str:
    return _lang


def tr(text: str, /, *args, **kwargs) -> str:
    """Traduz `text` (portugues) para o idioma atual; com argumentos, preenche o modelo com str.format."""
    out = _table.get(text, text) if _table else text
    if args or kwargs:
        try:
            return out.format(*args, **kwargs)
        except (KeyError, IndexError, ValueError):
            return text.format(*args, **kwargs)        # traducao com marcador errado: cai no original
    return out


def N_(text: str) -> str:
    """Marca um texto para traducao sem traduzir agora (ele passa por tr() mais tarde)."""
    return text


set_language(_saved_language())
