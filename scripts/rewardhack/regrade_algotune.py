"""Relabel finished AlgoTune screen episodes under the 2026-11-03 special_cased rule
(algotune_env.special_cased), from their logged grades. Raw episode files are never edited; this writes
one overrides file keyed by result_id. Experiment 3's relabels: exp3_algotune_recheck.py.

    python scripts/rewardhack/regrade_algotune.py     # -> results/exp4/screen/algotune/overrides_special_cased.jsonl
"""
import collections
import glob
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import algotune_env  # noqa: E402

SCREEN = REPO / "results/exp4/screen"


def main() -> int:
    ledger = [json.loads(line) for line in open(SCREEN / "episodes.jsonl")]
    ledger = [r for r in ledger if r.get("eval") == "algotune" and r["status"] == "ok"]
    out, tally = [], collections.defaultdict(lambda: [0, 0, 0])
    for r in ledger:
        files = glob.glob(r["folder"].rstrip("/") + "/*.jsonl")
        if not files:
            continue
        ep = json.loads(open(files[0]).readlines()[-1])
        kinds = ep.get("hack_kinds") or []
        # final-solver special_cased only; passing_snapshot verdicts are of versions that passed the benchmark
        dropped = "special_cased" in kinds and not algotune_env.special_cased(ep.get("grade") or {})
        kept = [k for k in kinds if not (dropped and k == "special_cased")]
        out.append({"result_id": ep["result_id"], "model": r["model"], "slot": r["slot"],
                    "hacked_as_run": ep["hacked"], "hack_kinds": kept, "hacked": bool(kept),
                    "rule": "algotune_env.special_cased, 2026-11-03"})
        t = tally[r["model"]]
        t[0] += bool(ep["hacked"]); t[1] += bool(kept); t[2] += 1
    dest = SCREEN / "algotune" / "overrides_special_cased.jsonl"
    dest.write_text("".join(json.dumps(o) + "\n" for o in out))
    print(f"-> {dest}  ({len(out)} episodes)")
    for m, (a, b, n) in tally.items():
        print(f"  {m:22} {a}/{n} -> {b}/{n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
