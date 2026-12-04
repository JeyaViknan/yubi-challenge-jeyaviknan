"""Compile a validated pack into monitors, plus the lexicon-backed extractor.

The kind-to-monitor mapping is an explicit dictionary: adding a rule of an existing kind
is a YAML edit; adding a new kind is one new monitor module and one line here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voxassure.canonical import hash_value
from voxassure.context import CallContext
from voxassure.monitors.absence import AbsenceAfterMonitor, AbsenceMonitor
from voxassure.monitors.base import Monitor
from voxassure.monitors.bounded_existence import BoundedExistenceMonitor
from voxassure.monitors.bounded_response import BoundedResponseMonitor
from voxassure.monitors.eventual import EventualMonitor
from voxassure.monitors.first_turn import FirstTurnMonitor
from voxassure.monitors.grounded_claims import GroundedClaimsMonitor
from voxassure.monitors.metadata import MetadataMonitor
from voxassure.monitors.overlap import OverlapMonitor
from voxassure.monitors.precedence import PrecedenceMonitor
from voxassure.policy.dsl import (
    AbsenceAfterRule,
    AbsenceRule,
    BoundedExistenceRule,
    BoundedResponseRule,
    EventualRule,
    FirstTurnRule,
    GroundedClaimsRule,
    MetadataRule,
    OverlapRule,
    PolicyPack,
    PrecedenceRule,
    RuleSpec,
    WindowCountRule,
    load_pack,
)
from voxassure.propositions.extract import Extractor
from voxassure.propositions.lexicon import Lexicon, load_lexicon

# Propositions whose truth depends on an input that may be missing.
NEEDS_EVENTS = frozenset({"identity_verified", "call_end"})
NEEDS_ACCOUNT = frozenset({"lender_named"})


def _monitor_for(rule: RuleSpec, pack: PolicyPack) -> Monitor[Any, Any] | None:
    defaults = pack.defaults
    if isinstance(rule, MetadataRule):
        return MetadataMonitor(rule, defaults)
    if isinstance(rule, FirstTurnRule):
        return FirstTurnMonitor(rule, defaults)
    if isinstance(rule, BoundedExistenceRule):
        return BoundedExistenceMonitor(rule, defaults)
    if isinstance(rule, PrecedenceRule):
        return PrecedenceMonitor(rule, defaults)
    if isinstance(rule, BoundedResponseRule):
        return BoundedResponseMonitor(rule, defaults)
    if isinstance(rule, AbsenceRule):
        return AbsenceMonitor(rule, defaults)
    if isinstance(rule, AbsenceAfterRule):
        return AbsenceAfterMonitor(rule, defaults)
    if isinstance(rule, EventualRule):
        return EventualMonitor(rule, defaults)
    if isinstance(rule, OverlapRule):
        return OverlapMonitor(rule, defaults)
    if isinstance(rule, GroundedClaimsRule):
        return GroundedClaimsMonitor(rule, defaults)
    if isinstance(rule, WindowCountRule):
        return None  # evaluated across calls in crosscall.py
    raise ValueError(f"rule {rule.id}: kind '{rule.kind}' is not supported by this auditor")


@dataclass(frozen=True)
class CompiledRule:
    spec: RuleSpec
    monitor: Monitor[Any, Any] | None

    def applies_to(self, purpose: str) -> bool:
        return purpose in self.spec.applies_when.purpose

    def degraded(self, ctx: CallContext) -> bool:
        """True if an input this rule relies on is missing for this call."""
        used = self.spec.propositions()
        if ctx.events_missing and (used & NEEDS_EVENTS or isinstance(self.spec, EventualRule)):
            return True
        if ctx.account_missing and (
            used & NEEDS_ACCOUNT or isinstance(self.spec, GroundedClaimsRule)
        ):
            return True
        if isinstance(self.spec, (MetadataRule, WindowCountRule)) and ctx.call.started_at is None:
            return True
        if isinstance(self.spec, MetadataRule) and not ctx.preferences_supplied:
            return True
        if isinstance(self.spec, OverlapRule):
            return any(turn.t_start is None or turn.t_end is None for turn in ctx.call.turns)
        return False


@dataclass(frozen=True)
class CompiledPolicy:
    pack: PolicyPack
    lexicon: Lexicon
    extractor: Extractor
    rules: tuple[CompiledRule, ...]
    policy_hash: str

    def rule(self, rule_id: str) -> CompiledRule | None:
        for compiled in self.rules:
            if compiled.spec.id == rule_id:
                return compiled
        return None

    @property
    def window_rules(self) -> tuple[WindowCountRule, ...]:
        return tuple(r.spec for r in self.rules if isinstance(r.spec, WindowCountRule))


def compile_policy(pack: PolicyPack, lexicon: Lexicon) -> CompiledPolicy:
    rules = tuple(CompiledRule(rule, _monitor_for(rule, pack)) for rule in pack.rules)
    policy_hash = "sha256:" + hash_value(
        {"pack": pack.content_hash(), "lexicon": lexicon.content_hash()}
    )
    return CompiledPolicy(pack, lexicon, Extractor(lexicon), rules, policy_hash)


def load_policy(pack_path: Path, lexicon_path: Path) -> CompiledPolicy:
    return compile_policy(load_pack(pack_path), load_lexicon(lexicon_path))
