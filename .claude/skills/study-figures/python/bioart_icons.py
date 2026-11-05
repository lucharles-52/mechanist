"""NIH BioArt cells for web figures: tinted by lineage, embedded as data URIs, with their credit lines.

    from bioart_icons import icon_set, LINEAGE
    icons, credits = icon_set({"neutrophil": (377, LINEAGE["neutrophil"]), "bcell": (50, LINEAGE["bcell"])})

Icons come from the bioart-circuits cache (~/.cache/bioart-circuits/icons/<id>.png, fetched with that skill's
bioart.py on a login node). Use one BioArt family per figure; the beige line-art family has every immune cell and
takes a tint cleanly. Needs Pillow (the bioart-circuits venv has it: ~/.cache/bioart-circuits/venv/bin/python).
"""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from PIL import Image, ImageOps

CACHE = Path.home() / ".cache" / "bioart-circuits" / "icons"

# Muted lineage tints, kept apart from the disease-group colours so a cell's colour never reads as a group.
LINEAGE = {
    "neutrophil": "#d9a441", "myeloid": "#9aa25a", "macrophage": "#9aa25a", "fibroblast": "#c98479",
    "bcell": "#6f9fd0", "plasma": "#7a78c2", "tcell": "#5aa6a0", "nk": "#4f8c7a", "mast": "#b5876a",
    "keratinocyte": "#d6b48c", "endothelial": "#c46a6a", "molecule": "#7a78c2",
}

# Beige line-art family ids (checked by eye; see bioart-circuits/references/icons.md).
BEIGE = {"neutrophil": 377, "neutrophil_crawling": 378, "fibroblast": 154, "bcell": 50, "generic": 173,
         "dendritic": 111, "tcell": 509, "nk": 376, "mast": 336, "eosinophil": 140, "basophil": 48,
         "antibody": 17, "cytokines": 98, "platelet": 415}


def tinted(icon_id: int, hexcol: str, size: int = 150) -> str:
    """The BioArt PNG recoloured toward one hue, keeping its line work and shading, as a data URI."""
    im = Image.open(CACHE / f"{icon_id}.png").convert("RGBA")
    im.thumbnail((size, size), Image.LANCZOS)
    alpha = im.getchannel("A")
    rgb = tuple(int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    dark = tuple(int(c * 0.38) for c in rgb)
    light = tuple(int(c + (255 - c) * 0.72) for c in rgb)
    col = ImageOps.colorize(ImageOps.grayscale(im), black=dark, white=light, mid=rgb).convert("RGBA")
    col.putalpha(alpha)
    buf = io.BytesIO()
    col.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def credit(icon_id: int) -> str:
    return json.loads((CACHE / f"{icon_id}.json").read_text())["credit"]


def icon_set(spec: dict[str, tuple[int, str]], size: int = 150) -> tuple[dict[str, str], list[str]]:
    """{key: (bioart id, hex tint)} -> ({key: data URI}, sorted credit lines)."""
    icons = {k: tinted(i, c, size) for k, (i, c) in spec.items()}
    return icons, sorted({credit(i) for i, _ in spec.values()})
