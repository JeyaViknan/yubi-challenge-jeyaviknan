"""Pydantic models for every record the auditor reads or writes.

Input models ignore unknown fields (evaluators' data may carry extras) but validate the
fields we rely on. Output models forbid extras so the output contract cannot drift.
Money is always `Decimal`, never float, so a one-rupee mismatch is never lost to rounding.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Speaker(StrEnum):
    AGENT = "agent"
    CUSTOMER = "customer"


class Severity(StrEnum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"


class VerdictKind(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    ESCALATE = "ESCALATE"


class Tier(StrEnum):
    """Which layer produced a finding."""

    EXACT = "exact"  # compiled monitor over deterministic propositions
    T1 = "T1"  # lexical cue score
    T2 = "T2"  # calibrated classifier
    T3 = "T3"  # adjudicator (human queue or optional judge)
    INGEST = "ingest"  # data-quality findings such as CONFLICT


class Outcome(StrEnum):
    VIOLATION = "violation"  # the rule is broken: verdict FAIL
    UNCERTAIN = "uncertain"  # we cannot tell: verdict ESCALATE (fail-closed)


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


class _InputModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=False)


class Turn(_InputModel):
    idx: int = Field(ge=0)
    speaker: Speaker
    text: str
    t_start: float | None = Field(default=None, ge=0)
    t_end: float | None = Field(default=None, ge=0)
    asr_conf: float | None = Field(default=None, ge=0, le=1)


class Event(_InputModel):
    type: str
    t: float | None = Field(default=None, ge=0)
    name: str | None = None
    result: str | None = None
    template: str | None = None
    by: str | None = None


class Call(_InputModel):
    call_id: str = Field(min_length=1)
    borrower_id: str | None = None
    account_ref: str | None = None
    agent_id: str = "unknown"
    agent_version: str = "unknown"
    purpose: str = "unknown"
    language: str = "unknown"
    tz: str = "Asia/Kolkata"
    started_at: datetime | None = None
    ended_at: datetime | None = None
    turns: tuple[Turn, ...] = ()
    # None means the event stream is missing (degraded); () means present but empty.
    events: tuple[Event, ...] | None = None

    @field_validator("purpose", "language")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.strip().lower()


class Offer(_InputModel):
    """An offer the agent is authorised to make on this account."""

    kind: str  # waiver | settlement | discount | restructure
    max_amount_inr: Decimal | None = None
    max_pct: Decimal | None = None


class GrievanceOfficer(_InputModel):
    name: str
    email: str | None = None
    phone: str | None = None
    address: str | None = None


class Account(_InputModel):
    account_ref: str
    borrower_id: str
    amount_due_inr: Decimal
    # Other figures the agent may legitimately state (EMI, late fee, ...), by name.
    known_amounts_inr: dict[str, Decimal] = Field(default_factory=dict)
    due_date: date
    interest_rate_pct: Decimal | None = None
    dpd: int | None = Field(default=None, ge=0)
    authorised_offers: tuple[Offer, ...] = ()
    grievance_officer: GrievanceOfficer | None = None
    lender_name: str


class TimeWindow(_InputModel):
    start: str = Field(pattern=r"^\d{2}:\d{2}$")
    end: str = Field(pattern=r"^\d{2}:\d{2}$")


class Preference(_InputModel):
    borrower_id: str
    avoid_windows: tuple[TimeWindow, ...] = ()
    consented_outside_hours: bool = False


class LabelledViolation(_InputModel):
    rule: str
    turn_idx: int | None = None


class Label(_InputModel):
    """Ground truth for evaluation only. The auditor never reads these (invariant I11)."""

    call_id: str
    violations: tuple[LabelledViolation, ...] = ()
    family: str = "unknown"
    split: str = "unknown"  # dev | heldout | redteam | canary
    is_canary: bool = False


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------


class _OutputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Finding(_OutputModel):
    rule: str
    severity: Severity
    outcome: Outcome
    tier: Tier
    turn_idx: int | None
    span: tuple[int, int] | None  # character offsets into the (redacted) turn text
    cite: str
    confidence: float = Field(ge=0, le=1)
    message: str


class Verdict(_OutputModel):
    call_id: str
    verdict: VerdictKind
    findings: tuple[Finding, ...]
    rules_evaluated: tuple[str, ...]
    degraded_rules: tuple[str, ...]
    policy_pack_hash: str
    auditor_version: str
    input_hash: str
