"""Plain data containers. Nothing clever here on purpose."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Med:
    name: str
    dose: str = ""
    frequency: str = ""
    note: str = ""
    generic: str | None = None  # filled in by normalization
    extra: list = field(default_factory=list)  # other ingredients in a combination pill

    @property
    def key(self) -> str:
        """Stable identity for comparing home vs discharge lists."""
        return self.generic or self.name.strip().lower()

    @property
    def label(self) -> str:
        """Display name. Combination pills show every ingredient."""
        if self.generic and self.extra:
            return " / ".join(g.title() for g in [self.generic, *self.extra])
        return (self.generic or self.name).title()


@dataclass
class Case:
    case_id: str
    patient: dict
    discharge_notes: str
    discharge_meds: list[Med]
    home_meds: list[Med] = field(default_factory=list)
    follow_ups: list[str] = field(default_factory=list)
    injected: list = field(default_factory=list)   # simulated discrepancies (evaluation only)

    @classmethod
    def from_dict(cls, d: dict) -> "Case":
        return cls(
            case_id=d["case_id"],
            patient=d.get("patient", {}),
            discharge_notes=d.get("discharge_notes", ""),
            discharge_meds=[Med(**m) for m in d.get("discharge_medications", [])],
            home_meds=[Med(**m) for m in d.get("home_medications", [])],
            follow_ups=d.get("follow_ups", []),
            injected=d.get("injected", []),
        )

    @classmethod
    def load(cls, path: str | Path) -> "Case":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def load_many(cls, path: str | Path, limit: int | None = None) -> list["Case"]:
        """A .json file is one case; .jsonl or .jsonl.gz holds one case per line."""
        path = Path(path)
        if path.suffix == ".json":
            return [cls.load(path)]
        import gzip
        opener = gzip.open if path.suffix == ".gz" else open
        out = []
        with opener(path, "rt", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    out.append(cls.from_dict(json.loads(line)))
                    if limit and len(out) >= limit:
                        break
        return out
