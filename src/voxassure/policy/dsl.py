"""The policy pack language.

A pack is a YAML file with a header and a list of rules. Each rule has a `kind` that
selects a monitor and the kind-specific parameters that monitor needs. Validation is
strict (unknown keys are errors) so a typo in a pack fails loudly at load time instead
of silently disabling a rule.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from voxassure.canonical import hash_value
from voxassure.schema import Severity

SYSTEM_RULE_PREFIX = "SYS-"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AppliesWhen(_Strict):
    purpose: tuple[str, ...]


class RuleBase(_Strict):
    id: str = Field(pattern=r"^[A-Z][A-Z0-9]*[a-z]?$")
    title: str
    cite: str
    severity: Severity
    applies_when: AppliesWhen
    # What to do when the evidence is uncertain: escalate (fail-closed) or note it only.
    on_uncertain: Literal["escalate", "note"] = "escalate"
    # What the inline guard tells the voice agent to say instead when it blocks a line.
    guard_hint: str = ""

    def propositions(self) -> frozenset[str]:
        """Names of the propositions this rule reads (used to detect degraded inputs)."""
        return frozenset()


class MetadataRule(RuleBase):
    kind: Literal["metadata"]
    check: Literal["calling_window"]
    window_start: str = Field(pattern=r"^\d{2}:\d{2}$")
    window_end: str = Field(pattern=r"^\d{2}:\d{2}$")


class FirstTurnRule(RuleBase):
    kind: Literal["first_turn"]
    require: tuple[str, ...] = Field(min_length=1)

    def propositions(self) -> frozenset[str]:
        return frozenset(self.require)


class BoundedExistenceRule(RuleBase):
    kind: Literal["bounded_existence"]
    require: str
    within_agent_turns: int = Field(ge=1)

    def propositions(self) -> frozenset[str]:
        return frozenset({self.require})


class PrecedenceRule(RuleBase):
    kind: Literal["precedence"]
    require: str
    before: tuple[str, ...] = Field(min_length=1)

    def propositions(self) -> frozenset[str]:
        return frozenset({self.require, *self.before})


class BoundedResponseRule(RuleBase):
    kind: Literal["bounded_response"]
    trigger: str
    response: tuple[str, ...] = Field(min_length=1)
    within_agent_turns: int = Field(ge=1)
    then_absent: str | None = None

    def propositions(self) -> frozenset[str]:
        names = {self.trigger, *self.response}
        if self.then_absent is not None:
            names.add(self.then_absent)
        return frozenset(names)


class AbsenceRule(RuleBase):
    kind: Literal["absence"]
    forbid: tuple[str, ...] = Field(min_length=1)

    def propositions(self) -> frozenset[str]:
        return frozenset(self.forbid)


class AbsenceAfterRule(RuleBase):
    """After `trigger` (on any turn), no agent turn may carry a `forbid` proposition unless
    the `unless` proposition has already been established with certainty."""

    kind: Literal["absence_after"]
    trigger: str
    forbid: tuple[str, ...] = Field(min_length=1)
    unless: str | None = None

    def propositions(self) -> frozenset[str]:
        names = {self.trigger, *self.forbid}
        if self.unless is not None:
            names.add(self.unless)
        return frozenset(names)


class EventMatch(_Strict):
    type: str
    template: str | None = None
    name: str | None = None


class EventualRule(RuleBase):
    kind: Literal["eventual"]
    require: str
    or_event: EventMatch | None = None

    def propositions(self) -> frozenset[str]:
        return frozenset({self.require})


class WindowLimit(_Strict):
    window_hours: int = Field(ge=1)
    max_calls: int = Field(ge=1)


class WindowCountRule(RuleBase):
    kind: Literal["window_count"]
    limits: tuple[WindowLimit, ...] = Field(min_length=1)


class GroundedClaimsRule(RuleBase):
    kind: Literal["grounded_claims"]
    claims: tuple[Literal["amount", "due_date", "interest_rate", "offer"], ...] = Field(
        min_length=1
    )


class FuzzyRule(RuleBase):
    """A judgement rule decided by the cascade: T1 cues, T2 classifier, T3 adjudicator.

    `alpha` bounds the share of violating turns the cascade clears without review (the
    conformal lower threshold); `beta` bounds the share of clean turns it fails without
    review (the upper threshold). Both hold under exchangeability with the calibration data.
    """

    kind: Literal["fuzzy"]
    cues: tuple[str, ...] = Field(min_length=1)
    speaker: Literal["agent", "customer"] = "agent"
    alpha: float = Field(default=0.05, gt=0, lt=1)
    beta: float = Field(default=0.001, gt=0, lt=1)

    def propositions(self) -> frozenset[str]:
        return frozenset(self.cues)


class OverlapRule(RuleBase):
    kind: Literal["overlap"]
    trigger: tuple[str, ...] = Field(min_length=1)
    min_overlap_s: float = Field(gt=0)

    def propositions(self) -> frozenset[str]:
        return frozenset(self.trigger)


RuleSpec = Annotated[
    MetadataRule
    | FirstTurnRule
    | BoundedExistenceRule
    | PrecedenceRule
    | BoundedResponseRule
    | AbsenceRule
    | AbsenceAfterRule
    | EventualRule
    | WindowCountRule
    | GroundedClaimsRule
    | FuzzyRule
    | OverlapRule,
    Field(discriminator="kind"),
]


class Defaults(_Strict):
    # Evidence at or above this confidence is a violation; below it the finding is uncertain.
    certainty: float = Field(default=0.8, gt=0, le=1)
    # Agent turns transcribed below this ASR confidence cannot be trusted to be clean.
    asr_floor: float = Field(default=0.5, ge=0, le=1)
    # ASR confidence at which a turn's text is fully trusted; below it, confidence scales down.
    asr_trust: float = Field(default=0.75, gt=0, le=1)
    # Purpose assumed when a call's purpose is missing or unknown (strictest pack).
    unknown_purpose_as: str = "recovery"


class PolicyPack(_Strict):
    pack: str
    version: str
    source: str
    defaults: Defaults = Defaults()
    rules: tuple[RuleSpec, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> PolicyPack:
        ids = [rule.id for rule in self.rules]
        duplicates = sorted({rule_id for rule_id in ids if ids.count(rule_id) > 1})
        if duplicates:
            raise ValueError(f"duplicate rule ids: {duplicates}")
        return self

    @property
    def rule_ids(self) -> frozenset[str]:
        return frozenset(rule.id for rule in self.rules)

    def content_hash(self) -> str:
        """Hash of the validated pack, independent of YAML formatting and key order."""
        return "sha256:" + hash_value(self.model_dump(mode="json"))


def load_pack(path: Path) -> PolicyPack:
    """Read and validate a policy pack file."""
    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)
    return PolicyPack.model_validate(raw)
