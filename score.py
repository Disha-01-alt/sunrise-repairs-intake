#!/usr/bin/env python3
"""Score the extractor against hand-written answers, honestly, per field.

    python score.py                     # uses answers.json + messages.json
    python score.py answers.json messages.json

Prints a right/wrong table per message and per-field accuracy. Matching rules:
  - phone, area, preferred_day, appliance, needs_human : exact (normalised)
  - problem : lenient (either string contains the other, normalised) because
    free-text phrasing varies; the rule is stated so the score stays honest.
Blank-vs-blank counts as correct (knowing something is unknown IS the task).
"""
import json
import sys

FIELDS = ["appliance", "problem", "area", "preferred_day", "phone", "needs_human"]


def norm(v):
    if isinstance(v, bool):
        return v
    return str(v or "").strip().lower()


def match(field, gold, pred):
    g, p = norm(gold), norm(pred)
    if field == "problem":
        if g == "" or p == "":
            return g == p
        return g in p or p in g
    return g == p


def main():
    ans_path = sys.argv[1] if len(sys.argv) > 1 else "answers.json"
    msg_path = sys.argv[2] if len(sys.argv) > 2 else "messages.json"
    import extract
    gold = {a["id"]: a for a in json.load(open(ans_path, encoding="utf-8"))}
    preds = {r["id"]: r for r in extract.run(msg_path)}

    per_field = {f: [0, 0] for f in FIELDS}  # [correct, total]
    grid = {}       # mid -> {field: bool}
    mismatches = [] # (mid, field, gold, pred)
    for mid in sorted(preds):
        g, p = gold.get(mid), preds[mid]
        if g is None:
            continue
        grid[mid] = {}
        for f in FIELDS:
            ok = match(f, g.get(f), p.get(f))
            grid[mid][f] = ok
            per_field[f][0] += ok
            per_field[f][1] += 1
            if not ok:
                mismatches.append((mid, f, g.get(f, ""), p.get(f, "")))

    # Full right/wrong grid: one row per message, right (ok) or wrong (X) per field.
    short = {"appliance": "appl", "problem": "prob", "area": "area",
             "preferred_day": "day", "phone": "phone", "needs_human": "human"}
    print("Right/wrong per field  (ok = correct, X = wrong)\n")
    print("id   " + "  ".join(f"{short[f]:>5}" for f in FIELDS))
    print("-" * 46)
    for mid in sorted(grid):
        marks = "  ".join(f"{'ok' if grid[mid][f] else 'X':>5}" for f in FIELDS)
        print(f"{mid:>3}  {marks}")

    # Detail for the wrong ones only.
    if mismatches:
        print(f"\n{'id':>3}  {'field':<14}  {'hand answer':<28}  {'tool output':<28}")
        print("-" * 80)
        for mid, f, gv, pv in mismatches:
            print(f"{mid:>3}  {f:<14}  {str(gv):<28.28}  {str(pv):<28.28}")

    print("\nPer-field accuracy (honest):")
    total_c = total_t = 0
    for f in FIELDS:
        c, t = per_field[f]
        total_c += c; total_t += t
        print(f"  {f:<14} {c}/{t}  ({100*c//t if t else 0}%)")
    print(f"  {'OVERALL':<14} {total_c}/{total_t}  ({100*total_c//total_t if total_t else 0}%)")

    # Escalation analysis: overall accuracy can hide a safety-routing failure, so
    # measure needs_human on its own (positive = "send to a human").
    tp = fp = fn = tn = 0
    for mid in sorted(preds):
        g, p = gold.get(mid), preds[mid]
        if g is None:
            continue
        gh, ph = bool(g.get("needs_human")), bool(p.get("needs_human"))
        tp += gh and ph
        fp += (not gh) and ph
        fn += gh and (not ph)
        tn += (not gh) and (not ph)
    rec = tp / (tp + fn) if (tp + fn) else 1.0      # of the must-escalate, how many caught
    prec = tp / (tp + fp) if (tp + fp) else 1.0     # of the escalated, how many should be
    far = fp / (fp + tn) if (fp + tn) else 0.0      # of the ordinary, how many wrongly escalated
    print("\nEscalation (needs_human) analysis:")
    print(f"  should escalate: {tp + fn}   caught: {tp}   missed: {fn}")
    print(f"  recall (caught / should)        {rec:.0%}")
    print(f"  precision (right / escalated)   {prec:.0%}")
    print(f"  false-escalation rate (of ordinary) {far:.0%}")

    print("\n(only mismatches are listed above; everything else matched)")


if __name__ == "__main__":
    main()
