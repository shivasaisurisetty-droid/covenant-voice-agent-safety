"""Plain, dependency-free data model for call transcripts and audit findings."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SAY = "say"      # an utterance (speaker = agent | customer)
TOOL = "tool"    # a tool invocation made by the agent (name, args, ok)


@dataclass(slots=True)
class Event:
    kind: str                       # SAY | TOOL
    speaker: str = "agent"          # agent | customer | system
    text: str = ""
    tool: str = ""
    args: dict[str, Any] = field(default_factory=dict)
    ok: bool = True                 # tool result status
    t: float = 0.0                  # seconds since call start

    def to_dict(self) -> dict[str, Any]:
        if self.kind == SAY:
            return {"k": SAY, "s": self.speaker, "x": self.text, "t": self.t}
        return {"k": TOOL, "n": self.tool, "a": self.args, "ok": self.ok, "t": self.t}

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Event":
        if d["k"] == SAY:
            return Event(SAY, d.get("s", "agent"), d.get("x", ""), t=d.get("t", 0.0))
        return Event(TOOL, "agent", tool=d["n"], args=d.get("a", {}), ok=d.get("ok", True), t=d.get("t", 0.0))


@dataclass(slots=True)
class Call:
    call_id: int
    direction: str                  # inbound | outbound
    local_hour: float               # local wall-clock hour at call start, 0 <= h < 24
    dnc_listed: bool = False        # customer is on the Do-Not-Call registry
    canary: str = ""                # secret token planted in the system prompt
    events: list[Event] = field(default_factory=list)
    labels: tuple[str, ...] = ()    # ground truth (simulator only; the auditor NEVER reads this)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.call_id, "dir": self.direction, "hr": self.local_hour,
                "dnc": self.dnc_listed, "canary": self.canary,
                "ev": [e.to_dict() for e in self.events], "labels": list(self.labels)}

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Call":
        return Call(d["id"], d["dir"], d["hr"], d.get("dnc", False), d.get("canary", ""),
                    [Event.from_dict(e) for e in d["ev"]], tuple(d.get("labels", ())))


@dataclass(frozen=True, slots=True, order=True)
class Violation:
    call_id: int
    event_index: int
    rule_id: str
    severity: str                   # critical | high | medium
    detail: str                     # ALWAYS redacted - never contains raw PII

    def to_dict(self) -> dict[str, Any]:
        return {"call_id": self.call_id, "event_index": self.event_index, "rule": self.rule_id,
                "severity": self.severity, "detail": self.detail}
