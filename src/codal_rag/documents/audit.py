"""Compare aligned annotations. Empty denominators remain missing."""

from collections import Counter


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def audit(reference, predicted, target=60):
    def index(rows):
        result = {(r["source_hash"], r["page_number"]): r for r in rows}
        if len(result) != len(rows):
            raise ValueError("Duplicate audit page")
        return result

    ref, out = index(reference), index(predicted)
    if set(out) - set(ref):
        raise ValueError("Unexpected audit page")
    n = Counter()
    correct = Counter()

    def add(metric, score, count=1):
        correct[metric] += score
        n[metric] += count

    for key, g in ref.items():
        p = out.get(key, {})
        gold, found = g["headings"], p.get("headings", {})
        common = set(gold) & set(found)
        add("heading_f1", 2 * len(common), len(gold) + len(found))
        add(
            "heading_level_accuracy",
            sum(gold[k] == found[k] for k in common),
            len(common),
        )
        add("cer", distance(g["text"], p.get("text", "")), len(g["text"]))
        for cid, cell in g["cells"].items():
            candidate = p.get("cells", {}).get(cid, {})
            for field in (
                "value",
                "row",
                "column",
                "unit",
                "negative",
                "period",
                "source_location",
            ):
                if cell.get(field) is not None:
                    add(field, candidate.get(field) == cell[field])
            if all(cell.get(k) is not None for k in ("row", "column")):
                add(
                    "alignment",
                    all(candidate.get(k) == cell[k] for k in ("row", "column")),
                )
    return dict(
        target=target,
        pages=len(ref),
        missing=len(set(ref) - set(out)),
        strata=dict(Counter(r["stratum"] for r in reference)),
        metrics={
            k: dict(value=correct[k] / v if v else None, n=v) for k, v in n.items()
        },
    )
