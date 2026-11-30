"""Monta assets/sprites/strips/<classe>.png (12 quadros x 64 px) a partir de poses recortadas.

    python tools/build_strip.py <classe> <pose0.png> ... <pose11.png> [--size 64] [--width 0.75] [--keep-scale 1] [--out-dir pasta]

--frame-width 1.5: quadros mais largos que altos (golpes largos cabem inteiros, sem cortar cauda/efeito);
o jogo detecta pela largura da folha (presentation/sprites.py).
--keep-scale 1: nenhuma pose encolhe por ser larga (lanca esticada, arco): todas usam a escala da pose parada,
a traseira do corpo fica no mesmo lugar da pose parada e o que passar da borda (ponta da arma) e cortado.

Ordem dos 12 quadros: parado, respirando, andar A, andar B, correr, agachado, preparo, golpe, recuo,
dano, especial, derrotado. Todas as poses sao reduzidas com a MESMA escala (a da pose mais alta, limitada
pela largura), para o personagem nao mudar de tamanho entre quadros; ancoradas no pe.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def _torso_x(img: Image.Image) -> int:
    """Centro (x) do tronco: media das colunas opacas na faixa de 15% a 45% da altura, a partir do topo."""
    w, h = img.size
    a = img.getchannel("A").load()
    xs = [x for y in range(int(h * 0.15), int(h * 0.45)) for x in range(w) if a[x, y] > 110]
    return round(sum(xs) / len(xs)) if xs else w // 2


def main() -> None:
    argv = sys.argv[1:]
    opts, args = {}, []
    i = 0
    while i < len(argv):
        if argv[i].startswith("--"):
            opts[argv[i]] = argv[i + 1]; i += 2
        else:
            args.append(argv[i]); i += 1
    cls, paths = args[0], [Path(a) for a in args[1:]]
    import os
    hd = os.environ.get("FT_HD") == "1"          # tela lateral em alta: dobra o quadro e grava em strips_hd/
    size = int(opts.get("--size", 64)) * (2 if hd else 1)
    width = float(opts.get("--width", 0.75))
    fw = round(size * float(opts.get("--frame-width", 1)))      # largura do quadro (>= altura)
    margin = int(opts.get("--top-margin", 1))                     # folga no topo (auras altas nao encostam)
    poses = [Image.open(p).convert("RGBA") for p in paths]
    poses = [p.crop(p.getbbox()) for p in poses]
    # escala unica: a pose parada (indice 0) cabe em (size-2) de altura e width*size de largura;
    # poses mais largas (golpe com arco) podem ultrapassar a largura ate o limite do quadro
    ref = poses[0]
    scale = min((size - 2) / ref.height, int(size * width) / ref.width)
    strip = Image.new("RGBA", (fw * len(poses), size), (0, 0, 0, 0))
    pad = (fw - size) // 2                                        # quadro largo: o corpo fica no centro
    keep = opts.get("--keep-scale", "0") == "1"
    ref_left = (size - max(1, round(ref.width * scale))) // 2
    if keep:
        ref_small = ref.resize((max(1, round(ref.width * scale)), max(1, round(ref.height * scale))))
        ref_torso = ref_left + _torso_x(ref_small)
    for i, p in enumerate(poses):
        s = min(scale, (size - margin) / p.height) if keep else min(scale, (size - margin) / p.height, (fw - 1) / p.width)
        w, h = max(1, round(p.width * s)), max(1, round(p.height * s))
        small = p.resize((w, h), Image.LANCZOS)
        px = small.load()
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                px[x, y] = (r, g, b, 255 if a > 110 else 0)
        if keep and w > size - 2 * ref_left:   # pose larga: o TRONCO fica onde estava na pose parada
            tx = _torso_x(small)
            x = pad + ref_torso - tx
            frame = Image.new("RGBA", (fw, size), (0, 0, 0, 0))
            frame.paste(small, (x, size - 1 - h), small)
            strip.paste(frame, (i * fw, 0), frame)
        else:
            strip.paste(small, (i * fw + (fw - w) // 2, size - 1 - h), small)
    default_dir = ROOT / "assets/sprites" / ("strips_hd" if hd else "strips")
    out = Path(opts["--out-dir"]) / f"{cls}.png" if "--out-dir" in opts else default_dir / f"{cls}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    strip.save(out)
    print(f"{out} ({strip.size}, {len(poses)} quadros)")


if __name__ == "__main__":
    main()
