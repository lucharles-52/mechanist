"""mechanist run --config configs/p033.yaml [--mode single|multi] [--run-id ID] [--stop-after findings]
mechanist compare runs/A runs/B
mechanist conference --source runs/<finished run> --run-id ID --question "..." [--rounds 5]"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from mechanist.runner import RunConfig, Runner

RUN_ROOT = Path(__file__).resolve().parents[2] / "runs"


def _flat(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out |= _flat(v, f"{prefix}{k}.")
        else:
            out[f"{prefix}{k}"] = v
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="mechanist")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--config", type=Path, required=True)
    r.add_argument("--mode", choices=["multi", "single"])
    r.add_argument("--run-id")
    r.add_argument("--run-root", type=Path, default=RUN_ROOT)
    r.add_argument("--stop-after")
    r.add_argument("--base-url", help="override llm.base_url (e.g. the port of a vLLM server started for this job)")
    r.add_argument("--model", help="override llm.model")
    k = sub.add_parser("conference", help="a case conference on one question, from a run's frozen evidence")
    k.add_argument("--source", type=Path, required=True, help="the run whose evidence (through revise) it starts from")
    k.add_argument("--run-id", required=True)
    k.add_argument("--run-root", type=Path, default=RUN_ROOT)
    k.add_argument("--question", default="", help="needed for a new conference; a resumed one keeps its own")
    k.add_argument("--rounds", type=int, default=5)
    k.add_argument("--checks", type=int, default=8)
    k.add_argument("--ask-wait", type=int, default=0, help="seconds a question to the scientist waits while watched")
    z = sub.add_parser("puzzles", help="phase 1 of the redesign: what a run sets out to explain (docs/REDESIGN.md)")
    z.add_argument("--source", type=Path, required=True, help="the run whose findings, dossier and data check it reads")
    z.add_argument("--run-id", required=True)
    z.add_argument("--run-root", type=Path, default=RUN_ROOT)
    z.add_argument("--question", default="", help="the submitter's question, answered first")
    z.add_argument("--per-lineage", type=int, default=4)
    z.add_argument("--limit", type=int, default=40)
    z.add_argument("--by-fold", type=int, default=4, help="per lineage, genes kept by fold beside the largest gaps")
    c = sub.add_parser("compare")
    c.add_argument("runs", nargs="+", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "run":
        cfg = RunConfig.from_yaml(a.config)
        if a.mode:
            cfg.mode = a.mode
        if a.base_url:
            cfg.llm.base_url = a.base_url
        if a.model:
            cfg.llm.model = a.model
        run_id = a.run_id or f"{cfg.study}_{cfg.disease}_{cfg.mode}_{dt.datetime.now():%Y%m%d_%H%M%S}"
        out = Runner(cfg, a.run_root / run_id).run(stop_after=a.stop_after)
        print(out)
    elif a.cmd == "conference":
        from mechanist.conference import Conference, ConferenceError, start
        runner, kc = start(a.source, a.run_root / a.run_id, a.question, rounds=a.rounds, checks=a.checks,
                           ask_wait=a.ask_wait)
        if not kc.question:
            ap.error("a new conference needs --question")
        try:
            Conference(runner, kc).run()
        except ConferenceError as exc:  # the source run cannot carry a conference: say why, without a traceback
            raise SystemExit(f"conference not started: {exc}") from None
        print(a.run_root / a.run_id)
    elif a.cmd == "puzzles":
        from mechanist import puzzles
        from mechanist.runner import RunConfig, Runner
        runner = Runner(RunConfig.from_yaml(a.source / "config.yaml"), a.run_root / a.run_id)
        out = puzzles.run(runner, a.source, a.question, a.per_lineage, a.limit, a.by_fold)
        for p in out["puzzles"]:
            print(f"{p['id']} [{p['class']}] {p['why']}  <- {', '.join(p['from'])}")
        print(a.run_root / a.run_id / "puzzles.json")
    else:
        rows = {}
        for d in a.runs:
            p = d / "report.json"
            rows[d.name] = _flat(json.loads(p.read_text())) if p.exists() else {}
        keys = sorted({k for v in rows.values() for k in v})
        names = list(rows)
        w = max(len(k) for k in keys) if keys else 10
        print(" " * w + " | " + " | ".join(names))
        for k in keys:
            print(k.ljust(w) + " | " + " | ".join(str(rows[n].get(k, "")) for n in names))


if __name__ == "__main__":
    main()
