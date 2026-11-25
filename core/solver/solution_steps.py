"""Structured solution data kept separate from calculations and rendering."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class SolutionStep:
    action: str
    why: str
    rule: str
    formula: str


@dataclass(frozen=True)
class Solution:
    operation: str
    original: str
    steps: tuple[SolutionStep, ...]
    result: str
    verification: str = ""
    limitations: str = ""

    def to_dict(self):
        return {"operation": self.operation, "original": self.original,
                "steps": [asdict(step) for step in self.steps], "result": self.result,
                "verification": self.verification, "limitations": self.limitations}

    @classmethod
    def from_dict(cls, value):
        return cls(value["operation"], value["original"],
                   tuple(SolutionStep(**step) for step in value["steps"]),
                   value["result"], value.get("verification", ""), value.get("limitations", ""))
