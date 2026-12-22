"""Local reviewer-only packet integrity, append-only assessments and paired measures."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from hashlib import sha256
import json

from codal_rag.documents.audit import audit, ERRORS
from codal_rag.storage.json_io import digest, save_once
from .conversion import utc
from .quality import PROFILES, VERSION, partition, private_path

FORMAT = "conversion-annotation/2"
ISSUES = (
    *ERRORS,
    "heading",
    "reading_order",
    "currency",
    "scale",
    "footnote",
    "omitted_content",
    "extra_content",
    "other",
)


def _require(test, message):
    if not test:
        raise ValueError(message)


def parse(text):
    def pairs(items):
        data = dict(items)
        _require(len(data) == len(items), "Duplicate field")
        return data

    data = json.loads(text, object_pairs_hook=pairs)
    _require(type(data) is dict, "Object required")
    digest(data)  # rejects NaN and infinity
    return data


def _bytes(path):
    _require(
        not path.is_symlink()
        and path.is_file()
        and path.stat().st_size <= 16 * 1024**2,
        "Invalid review file",
    )
    return path.read_bytes()


def _read(path):
    return parse(_bytes(path).decode("utf-8"))


def template(page):
    return {
        "text": "",
        "headings": {},
        "cells": {},
        "no_table_reason": "",
        "outputs": {
            k: {"headings": {}, "cells": {}}
            for k in PROFILES
            if page["outputs"][k]["status"] == "converted"
        },
    }


def _text(x):
    return type(x) is str and bool(x.strip())


def validate_labels(labels, page, complete):
    _require(
        type(labels) is dict and set(labels) == set(template(page)),
        "Unexpected annotation fields",
    )
    _require(
        type(labels["text"]) is str and type(labels["no_table_reason"]) is str,
        "Invalid text",
    )
    if complete:
        _require(_text(labels["text"]), "Transcription required")
        if page["stratum"] == "table" and not labels["cells"]:
            _require(_text(labels["no_table_reason"]), "Explain absent table")
    _require(
        type(labels["outputs"]) is dict
        and set(labels["outputs"]) == set(template(page)["outputs"]),
        "Incorrect observation set",
    )
    for group in [labels, *labels["outputs"].values()]:
        if group is not labels:
            _require(
                type(group) is dict and set(group) == {"headings", "cells"},
                "Unknown observation fields",
            )
        headings = group["headings"]
        _require(
            type(headings) is dict
            and all(
                _text(k) and type(v) is int and 1 <= v <= 6 for k, v in headings.items()
            ),
            "Invalid headings",
        )
        _require(type(group["cells"]) is dict, "Cell dictionary required")
        for key, cell in group["cells"].items():
            _require(
                _text(key)
                and type(cell) is dict
                and set(cell)
                == {
                    "value",
                    "row",
                    "column",
                    "unit",
                    "scale",
                    "negative",
                    "period",
                    "source_location",
                },
                "Invalid cell fields",
            )
            for k in ("value", "row", "column", "source_location"):
                _require(_text(cell[k]), "Missing cell value or position")
            _require(
                cell["negative"] is None or type(cell["negative"]) is bool,
                "Invalid negative label",
            )
            for k in ("unit", "scale", "period"):
                _require(
                    cell[k] is None or _text(cell[k]), "Invalid financial annotation"
                )


def event(packet_hash, page, prior, actor, status, labels, issues, notes):
    record = dict(
        schema=FORMAT,
        packet=packet_hash,
        slot=page["slot"],
        revision=len(prior) + 1,
        parent=prior[-1]["hash"] if prior else None,
        actor=actor.strip(),
        status=status,
        labels=labels,
        issues=issues,
        notes=notes.strip(),
        timestamp=utc(),
    )
    item = dict(record, hash=digest(record))
    verify_event(packet_hash, page, prior, item)
    return item


def verify_event(packet_hash, page, prior, item):
    _require(
        type(item) is dict
        and set(item)
        == {
            "schema",
            "packet",
            "slot",
            "revision",
            "parent",
            "actor",
            "status",
            "labels",
            "issues",
            "notes",
            "timestamp",
            "hash",
        },
        "Unknown fields",
    )
    prev = prior[-1] if prior else None
    _require(
        item["schema"] == FORMAT
        and item["packet"] == packet_hash
        and type(item["slot"]) is int
        and item["slot"] == page["slot"]
        and type(item["revision"]) is int
        and item["revision"] == len(prior) + 1
        and item["parent"] == (prev["hash"] if prev else None)
        and digest({k: v for k, v in item.items() if k != "hash"}) == item["hash"],
        "Wrong packet, position or revision",
    )
    status = item["status"]
    _require(
        _text(item["actor"])
        and _text(item["timestamp"])
        and datetime.fromisoformat(item["timestamp"]).tzinfo is not None,
        "Reviewer and UTC time required",
    )
    _require(status in ("draft", "submitted", "disputed", "reviewed"), "Invalid status")
    _require(
        type(item["notes"]) is str
        and type(item["issues"]) is list
        and all(x in ISSUES for x in item["issues"]),
        "Invalid error categories",
    )
    validate_labels(item["labels"], page, status != "draft")
    if status in ("reviewed", "disputed"):
        _require(
            prev and prev["status"] == "submitted" and item["labels"] == prev["labels"],
            "Review must address an unchanged submission",
        )
        _require(
            item["actor"].strip().casefold() != prev["actor"].strip().casefold(),
            "Reviewer must differ from annotator",
        )
        _require(_text(item["notes"]), "Review rationale required")
    elif prev:
        _require(prev["status"] != "reviewed", "Reviewed version is closed")
        author = prior[-2] if prev["status"] == "disputed" else prev
        _require(
            item["actor"].strip().casefold() == author["actor"].strip().casefold(),
            "Author mismatch",
        )


class Review:
    """Trusted local operator supplies the packet digest out-of-band. No directory browser."""

    def __init__(self, root, expected):
        self.root = private_path(root)
        packet = _read(self.root / "review.json")
        _require(
            digest(packet) == expected and packet["version"] == VERSION,
            "Packet integrity failed",
        )
        self.hash = expected
        self.pages = packet["pages"]
        design = partition(packet["design"])
        _require(len(self.pages) == len(design) == 60, "Paired sample required")
        for i, (job, p) in enumerate(zip(design, self.pages), 1):
            _require(
                p["slot"] == i
                and all(p[k] == v for k, v in job.items())
                and set(p["outputs"]) == set(PROFILES),
                "Page identity changed",
            )

    def read(self, slot):
        _require(type(slot) is int and 1 <= slot <= len(self.pages), "Invalid slot")
        page = self.pages[slot - 1]
        records = _read(self.root / f"{slot:02}.json")
        image = _bytes(self.root / f"{slot:02}.png")
        _require(
            set(records) == set(PROFILES)
            and digest(records) == page["records_hash"]
            and sha256(image).hexdigest() == page["preview_hash"],
            "Page contents changed",
        )
        for name in PROFILES:
            r = records[name]
            obs = page["outputs"][name]
            _require(
                r["status"] == obs["status"]
                and set(r) <= {"status", "document", "reason", "markdown"},
                "Invalid private page",
            )
            if r["status"] == "converted":
                doc = r["document"]
                m = doc["metadata"]
                _require(
                    doc["page_numbers"] == [page["page_number"]]
                    and m["document_id"] == page["document_id"]
                    and m["source_hash"] == page["source_hash"]
                    and m["benchmark"] == "financebench"
                    and m["corpus"] == "metadata360"
                    and m["converter"] == name
                    and digest(doc) == obs["conversion_hash"]
                    and digest(doc["raw_pages"][0]["text"]) == obs["text_hash"],
                    "Wrong converter provenance",
                )
        return page, records, image

    def _folder(self, slot):
        _require(type(slot) is int and 1 <= slot <= len(self.pages), "Invalid slot")
        folder = self.root / "annotations" / f"{slot:02}"
        _require(
            not folder.is_symlink() and not folder.parent.is_symlink(),
            "Unsafe review directory",
        )
        return folder

    def validate(self, slot, items):
        _require(type(items) is list and len(items) <= 1000, "Invalid history")
        prior = []
        for item in items:
            verify_event(self.hash, self.pages[slot - 1], prior, item)
            prior.append(item)
        return prior

    def history(self, slot):
        folder = self._folder(slot)
        files = sorted(folder.glob("*.json"))
        _require(
            all(f.name == f"{i:04}.json" for i, f in enumerate(files, 1)),
            "Revision gap",
        )
        return self.validate(slot, [_read(p) for p in files])

    def append(self, slot, prior, actor, status, labels, issues, notes):
        page, _, _ = self.read(slot)
        _require(self.history(slot) == prior, "Concurrent edit")
        value = event(self.hash, page, prior, actor, status, labels, issues, notes)
        save_once(value, self._folder(slot) / f"{value['revision']:04}.json")
        return value

    def export(self, slot):
        rows = self.history(slot)
        _require(rows, "Nothing to export")
        data = dict(schema=FORMAT, packet=self.hash, slot=slot, events=rows)
        path = (
            self.root / "exports" / f"{slot:02}-{len(rows):04}-{digest(data)[:12]}.json"
        )
        _require(
            not path.parent.is_symlink() and not path.is_symlink(), "Unsafe export path"
        )
        if path.exists():
            _require(_read(path) == data, "Export collision")
        else:
            save_once(data, path)
        return path.name

    def restore(self, slot, data):
        self.read(slot)
        _require(
            set(data) == {"schema", "packet", "slot", "events"}
            and data["schema"] == FORMAT
            and data["packet"] == self.hash
            and type(data["slot"]) is int
            and data["slot"] == slot,
            "Wrong annotation export",
        )
        items = self.validate(slot, data["events"])
        prior = self.history(slot)
        _require(items and items[: len(prior)] == prior, "Diverging history")
        for item in items[len(prior) :]:
            save_once(item, self._folder(slot) / f"{item['revision']:04}.json")

    def report(self):
        histories = [self.history(p["slot"]) for p in self.pages]
        state = Counter(h[-1]["status"] if h else "pending" for h in histories)
        result = dict(
            version=FORMAT,
            packet=self.hash,
            states=dict(state),
            history_hash=digest(histories),
            measurements=None,
            scientific_approval=False,
        )
        if state["reviewed"] != 60:
            for page in self.pages:
                self.read(page["slot"])
            return result
        reference = []
        observations = {name: [] for name in PROFILES}
        for h in histories:
            row = h[-1]
            page, records, _ = self.read(row["slot"])
            pos = {
                k: page[k] for k in ("source_hash", "page_number", "stratum", "group")
            }
            labels = row["labels"]
            reference.append(
                dict(pos, **{k: labels[k] for k in ("text", "headings", "cells")})
            )
            for name, obs in labels["outputs"].items():
                observations[name].append(
                    dict(
                        pos,
                        text=records[name]["document"]["raw_pages"][0]["text"],
                        **obs,
                    )
                )
        result["measurements"] = {}
        for group in ("development", "heldout", "all"):
            select = lambda rows: [
                r for r in rows if group == "all" or r["group"] == group
            ]
            target = select(reference)
            result["measurements"][group] = {
                k: audit(target, select(v), len(target), quality=True)
                for k, v in observations.items()
            }
        return result
