"""Blind ratings on a preassigned subset, stored separately from the Studio draft."""

import json
from codal_rag.benchmark.schema import LEVELS
from codal_rag.evaluation.judging import alpha
from codal_rag.financial.taxonomy import TAXONOMY
from codal_rag.storage.json_io import digest


def _validate(level, labels):
    if level is not None and level not in LEVELS:
        raise ValueError("Invalid level")
    if labels is not None and (
        not isinstance(labels, list)
        or set(labels) - TAXONOMY.keys()
        or len(set(labels)) != len(labels)
    ):
        raise ValueError("Invalid labels")


class Panel:
    """Operator holds the database. Distribute only individual assignment payloads."""

    def __init__(self, studio):
        self.db = studio.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS panels(id TEXT PRIMARY KEY,plan TEXT);
        CREATE TABLE IF NOT EXISTS votes(panel TEXT,unit TEXT,rater TEXT,body TEXT,
            stamp TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(panel,unit,rater));
        CREATE TABLE IF NOT EXISTS resolutions(panel TEXT PRIMARY KEY,body TEXT,
            stamp TEXT DEFAULT CURRENT_TIMESTAMP);
        """)

    def plan(self, name, units, raters):
        reviewers = [r.strip() for r in raters]
        if (
            not units
            or len(set(reviewers)) != len(reviewers)
            or len(reviewers) < 2
            or not all(reviewers)
        ):
            raise ValueError("Assign distinct reviewers on a nonempty shared sample")
        # No draft labels, inference level, other reviewers or their decisions.
        items = {}
        for q, cid in units:
            c = next(c for c in q["gold_claims"] if c["claim_id"] == cid)
            key = digest([q["question_id"], q["annotation_version"], cid])
            if key in items:
                raise ValueError("Duplicate shared unit")
            items[key] = dict(
                question_id=q["question_id"],
                claim_id=cid,
                revision=q["annotation_version"],
                question=q["question_text"],
                claim=c["claim_text"],
                evidence=c["evidence_sets"],
            )
        plan = dict(version=1, units=items, raters=reviewers)
        with self.db:
            self.db.execute("INSERT INTO panels VALUES(?,?)", (name, json.dumps(plan)))
        return digest(plan)

    def _plan(self, name):
        row = self.db.execute("SELECT plan FROM panels WHERE id=?", (name,)).fetchone()
        if not row:
            raise ValueError("Unknown panel")
        return json.loads(row[0])

    def assignment(self, name, rater):
        plan = self._plan(name)
        if rater not in plan["raters"]:
            raise ValueError("Unassigned reviewer")
        return plan["units"]

    def vote(self, name, unit, rater, *, level, labels, human):
        if human is not True or unit not in self.assignment(name, rater):
            raise ValueError("Assigned human vote required")
        _validate(level, labels)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute(
                "SELECT 1 FROM resolutions WHERE panel=?", (name,)
            ).fetchone():
                raise ValueError("Closed panel")
            if self.db.execute(
                "SELECT 1 FROM votes WHERE panel=? AND unit=? AND rater=?",
                (name, unit, rater),
            ).fetchone():
                raise ValueError("Duplicate vote")
            self.db.execute(
                "INSERT INTO votes(panel,unit,rater,body) VALUES(?,?,?,?)",
                (name, unit, rater, json.dumps(dict(level=level, labels=labels))),
            )

    def _ratings(self, name):
        plan = self._plan(name)
        groups = {key: dict.fromkeys(plan["raters"]) for key in plan["units"]}
        for key, rater, body in self.db.execute(
            "SELECT unit,rater,body FROM votes WHERE panel=?", (name,)
        ):
            groups[key][rater] = json.loads(body)
        return groups

    def agreement(self, name):
        groups = self._ratings(name)

        def variable(label=None):
            def value(v):
                if v is None or label is None:
                    return v and v["level"]
                return None if v["labels"] is None else label in v["labels"]

            return alpha(
                [{r: value(v) for r, v in unit.items()} for unit in groups.values()]
            )

        return dict(
            version=1,
            plan_hash=digest(self._plan(name)),
            votes_hash=digest(groups),
            inference_level=variable(),
            labels={k: variable(k) for k in TAXONOMY},
        )

    def adjudicate(self, name, actor, final, reason):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if (
                not actor.strip()
                or not reason.strip()
                or set(final) != set(self._plan(name)["units"])
            ):
                raise ValueError("Incomplete resolution")
            for row in final.values():
                if row["level"] is None or row["labels"] is None:
                    raise ValueError("Missing resolution")
                _validate(row["level"], row["labels"])
            result = dict(
                agreement=self.agreement(name), actor=actor, reason=reason, final=final
            )
            self.db.execute(
                "INSERT INTO resolutions(panel,body) VALUES(?,?)", (name, json.dumps(result))
            )
        return result

    def archive(self, name):
        row = self.db.execute(
            "SELECT body FROM resolutions WHERE panel=?", (name,)
        ).fetchone()
        if not row:
            raise ValueError("Still collecting independent ratings")
        return dict(
            plan=self._plan(name),
            votes=self._ratings(name),
            resolution=json.loads(row[0]),
        )
