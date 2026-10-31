"""The intracellular step of a cytokine link: which JAKs and STATs its receptor uses.

A link is drawn as ligand -> receptor -> response; the JAK-STAT step between receptor and response has no slot of its
own, so a circuit built on a gamma-chain or IL-22 receptor link never showed the kinases a JAK inhibitor acts on.
This table is standard receptor biology, kept in code (prompts stay generic). For each link whose receptor is listed,
`annotate` adds the step only when the run's own text for the link names the kinase or STAT ("named"); a step only the
table supplies ("known": receptor biology, not tested in this dataset) is not drawn (2026-10-21: it read as forced).
"""

from __future__ import annotations

import re

# receptor chain -> (JAKs, STATs)
RECEPTORS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # common gamma chain family (IL-2, -4, -7, -9, -15, -21)
    "IL2RG": (("JAK1", "JAK3"), ("STAT5",)), "IL2RB": (("JAK1", "JAK3"), ("STAT5",)),
    "IL2RA": (("JAK1", "JAK3"), ("STAT5",)), "IL15RA": (("JAK1", "JAK3"), ("STAT5",)),
    "IL7R": (("JAK1", "JAK3"), ("STAT5",)), "IL9R": (("JAK1", "JAK3"), ("STAT5",)),
    "IL4R": (("JAK1", "JAK3"), ("STAT6",)), "IL21R": (("JAK1", "JAK3"), ("STAT3",)),
    "IL13RA1": (("JAK1", "TYK2"), ("STAT6",)),
    # IL-10 family (IL-10, -19, -20, -22, -24, -26)
    "IL10RA": (("JAK1", "TYK2"), ("STAT3",)), "IL10RB": (("JAK1", "TYK2"), ("STAT3",)),
    "IL22RA1": (("JAK1", "TYK2"), ("STAT3",)), "IL20RA": (("JAK1", "TYK2"), ("STAT3",)),
    "IL20RB": (("JAK1", "TYK2"), ("STAT3",)),
    # interferons
    "IFNAR1": (("JAK1", "TYK2"), ("STAT1", "STAT2")), "IFNAR2": (("JAK1", "TYK2"), ("STAT1", "STAT2")),
    "IFNLR1": (("JAK1", "TYK2"), ("STAT1", "STAT2")),
    "IFNGR1": (("JAK1", "JAK2"), ("STAT1",)), "IFNGR2": (("JAK1", "JAK2"), ("STAT1",)),
    # gp130 family (IL-6, -11, -31, OSM, LIF)
    "IL6R": (("JAK1", "JAK2"), ("STAT3",)), "IL6ST": (("JAK1", "JAK2"), ("STAT3",)),
    "IL11RA": (("JAK1", "JAK2"), ("STAT3",)), "OSMR": (("JAK1", "JAK2"), ("STAT3",)),
    "LIFR": (("JAK1", "JAK2"), ("STAT3",)), "IL31RA": (("JAK1", "JAK2"), ("STAT3",)),
    # IL-12 family
    "IL12RB1": (("JAK2", "TYK2"), ("STAT4",)), "IL12RB2": (("JAK2", "TYK2"), ("STAT4",)),
    "IL23R": (("JAK2", "TYK2"), ("STAT3",)), "IL27RA": (("JAK1", "JAK2"), ("STAT1", "STAT3")),
    # beta-common and single-chain receptors
    "CSF2RA": (("JAK2",), ("STAT5",)), "CSF2RB": (("JAK2",), ("STAT5",)), "IL3RA": (("JAK2",), ("STAT5",)),
    "IL5RA": (("JAK2",), ("STAT5",)), "CSF3R": (("JAK1", "JAK2"), ("STAT3",)), "CRLF2": (("JAK1", "JAK2"), ("STAT5",)),
    "EPOR": (("JAK2",), ("STAT5",)), "MPL": (("JAK2",), ("STAT5",)), "GHR": (("JAK2",), ("STAT5",)),
    "PRLR": (("JAK2",), ("STAT5",)), "LEPR": (("JAK2",), ("STAT3",)),
}
ALIASES = {"IL15R": "IL15RA", "IFNGR": "IFNGR1", "IFNAR": "IFNAR1", "GP130": "IL6ST", "IL22R": "IL22RA1",
           "IL20R": "IL20RA", "IL10R": "IL10RA", "CD25": "IL2RA", "CD122": "IL2RB", "CD132": "IL2RG", "CD127": "IL7R"}
TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9]*")
NAMED = re.compile(r"\b(JAK[123]|TYK2|STAT[1-6][AB]?|pSTAT[1-6])\b", re.I)
GENERIC = re.compile(r"\bJAK\s*[-/–]\s*STAT\b", re.IGNORECASE)


def named(text: str) -> list[str]:
    """The JAK-STAT signalling a text names, in order: kinases and STATs (pSTAT3 reads as STAT3, STAT5A as STAT5), or
    'JAK-STAT' when it names only the pathway."""
    out = []
    for m in NAMED.findall(text or ""):
        g = re.sub(r"^(STAT\d)[AB]$", r"\1", m.upper().removeprefix("P"))
        if g not in out:
            out.append(g)
    return out or (["JAK-STAT"] if GENERIC.search(text or "") else [])


def receptors_of(via: str) -> list[str]:
    """The listed receptor chains in a link's receptor part (the middle of 'ligand -> receptor -> response'; the whole
    text when it has no arrows)."""
    out = []
    for seg in re.split(r"\s*;\s*", via or ""):
        parts = [p for p in re.split(r"\s*(?:→|->)\s*", seg) if p.strip()]
        part = parts[1] if len(parts) >= 3 else seg  # without three parts the receptor's place is unknown
        for t in TOKEN.findall(part):
            g = ALIASES.get(t.upper(), t.upper())
            if g in RECEPTORS and g not in out:
                out.append(g)
    return out


def step_for(via: str, note: str = "") -> dict | None:
    """The JAK-STAT step of a link. "named" when the run's text names a kinase or STAT of a listed receptor (only those
    receptors are kept: a link naming STAT5 over IL2RB and IL6R is JAK1/3 → STAT5, not JAK1/2/3 → STAT3/5), or names
    a kinase or STAT with no listed receptor (that is the step); "known" when only the table supplies it."""
    recs, said = receptors_of(via), named(f"{via} {note}")
    if not recs:
        if not said:
            return None
        jaks = [x for x in said if x.startswith(("JAK", "TYK"))]
        stats = [x for x in said if x.startswith("STAT")]
        text = " → ".join(x for x in ("/".join(jaks), "/".join(stats)) if x) or "JAK-STAT"
        return {"receptors": [], "jaks": jaks, "stats": stats, "source": "named", "text": text,
                "why": "named in this run's evidence for the step"}
    hit = [r for r in recs if "JAK-STAT" in said or set(said) & set(RECEPTORS[r][0] + RECEPTORS[r][1])]
    src = "named" if hit else "known"
    recs = hit or recs
    jaks = list(dict.fromkeys(j for r in recs for j in RECEPTORS[r][0]))
    stats = list(dict.fromkeys(s for r in recs for s in RECEPTORS[r][1]))
    return {"receptors": recs, "jaks": jaks, "stats": stats, "source": src,
            "text": f"{'/'.join(jaks)} → {'/'.join(stats)}",
            "why": ("named in this run's evidence for the link" if src == "named"
                    else f"the standard signalling of {'/'.join(recs)}; not tested in this dataset")}


def annotate(edges: list[dict]) -> list[dict]:
    """Each edge with a 'signalling' field when its receptor uses a JAK-STAT pair."""
    out = []
    for e in edges:
        s = step_for(str(e.get("via") or ""), str(e.get("note") or ""))
        out.append({**e, "signalling": s} if s and s["source"] == "named" else e)  # only what the run itself named
    return out
