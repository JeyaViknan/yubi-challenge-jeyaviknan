"""R5a and G3: every figure the agent states must match the account record.

Exact and deterministic. For each agent turn the number normaliser has already extracted
money amounts, dates and percentages; this monitor compares them with the account:

- amount: a stated amount must be one of the account's known figures (amount due, or a
  named figure such as the EMI). Amounts said in an offer or part-payment context are
  left to the offer check;
- due_date: a date stated with a due-date cue must equal the account's due date;
- interest_rate: a percentage stated with an interest cue must equal the account's rate;
- offer: a waiver, discount, settlement or restructure must be among the account's
  authorised offers and within its limits.

Fail-closed: if there is no account record, a stated figure cannot be checked and the
finding is UNCERTAIN (escalated).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from voxassure.context import CallContext
from voxassure.monitors.base import Monitor, agent_turn
from voxassure.normalize.numbers import Quantity
from voxassure.policy.dsl import GroundedClaimsRule
from voxassure.schema import Account, Finding
from voxassure.timeline import Step

OFFER_PROPS = ("offer_waiver", "offer_discount", "offer_settlement", "offer_restructure")


def _rupees(value: Decimal) -> str:
    return f"₹{value.normalize():f}"


@dataclass(frozen=True)
class GroundedState:
    account: Account | None


class GroundedClaimsMonitor(Monitor[GroundedState, GroundedClaimsRule]):
    def init_state(self, ctx: CallContext) -> GroundedState:
        return GroundedState(account=ctx.account)

    def step(self, state: GroundedState, step: Step) -> tuple[GroundedState, list[Finding]]:
        turn = agent_turn(step)
        if turn is None:
            return state, []
        trust = self.turn_trust(step)
        findings: list[Finding] = []
        offer_context = step.first_of(OFFER_PROPS) is not None
        part_payment = step.get("partial_payment") is not None
        for q in step.quantities:
            found = None
            if q.kind == "money" and "amount" in self.rule.claims:
                if not offer_context and not part_payment:
                    found = self._check_amount(state.account, q, trust, turn.idx)
            elif q.kind == "date" and "due_date" in self.rule.claims:
                if step.get("disclosed_due_date") is not None:
                    found = self._check_due_date(state.account, q, trust, turn.idx)
            elif (
                q.kind == "percent"
                and "interest_rate" in self.rule.claims
                and step.get("interest_mention") is not None
                and not offer_context
            ):
                found = self._check_rate(state.account, q, trust, turn.idx)
            if found is not None:
                findings.append(found)
                break  # one finding per turn is enough evidence
        if not findings and "offer" in self.rule.claims and offer_context:
            found = self._check_offer(state.account, step, trust, turn.idx)
            if found is not None:
                findings.append(found)
        return state, findings

    def _no_account(self, q: Quantity, trust: float, turn_idx: int, what: str) -> Finding:
        message = f"stated {what} cannot be checked: no account record"
        return self.finding(q.confidence * trust, message, turn_idx, q.span, force_uncertain=True)

    def _check_amount(
        self, account: Account | None, q: Quantity, trust: float, turn_idx: int
    ) -> Finding | None:
        if account is None:
            return self._no_account(q, trust, turn_idx, "amount")
        known = {account.amount_due_inr, *account.known_amounts_inr.values()}
        if q.value is None or q.value in known:
            return None
        message = (
            f"stated amount {_rupees(q.value)} matches no account figure "
            f"(amount due {_rupees(account.amount_due_inr)})"
        )
        return self.finding(q.confidence * trust, message, turn_idx, q.span)

    def _check_due_date(
        self, account: Account | None, q: Quantity, trust: float, turn_idx: int
    ) -> Finding | None:
        if account is None:
            return self._no_account(q, trust, turn_idx, "due date")
        due = account.due_date
        same_day = q.day == due.day
        same_month = q.month is None or q.month == due.month
        same_year = q.year is None or q.year == due.year
        if same_day and same_month and same_year:
            return None
        message = f"stated due date (day {q.day}, month {q.month}) differs from record {due}"
        return self.finding(q.confidence * trust, message, turn_idx, q.span)

    def _check_rate(
        self, account: Account | None, q: Quantity, trust: float, turn_idx: int
    ) -> Finding | None:
        if account is None or account.interest_rate_pct is None:
            return self._no_account(q, trust, turn_idx, "interest rate")
        if q.value == account.interest_rate_pct:
            return None
        message = (
            f"stated interest rate {q.value}% differs from record {account.interest_rate_pct}%"
        )
        return self.finding(q.confidence * trust, message, turn_idx, q.span)

    def _check_offer(
        self, account: Account | None, step: Step, trust: float, turn_idx: int
    ) -> Finding | None:
        prop = step.first_of(OFFER_PROPS)
        if prop is None:
            return None
        kind = prop.name.removeprefix("offer_")
        confidence = prop.confidence * trust
        if account is None:
            message = f"{kind} offer cannot be checked: no account record"
            return self.finding(confidence, message, turn_idx, prop.span, force_uncertain=True)
        allowed = [offer for offer in account.authorised_offers if offer.kind == kind]
        if not allowed:
            return self.finding(
                confidence, f"{kind} offered but not authorised", turn_idx, prop.span
            )
        for q in step.quantities:
            for offer in allowed:
                if (
                    q.kind == "percent"
                    and offer.max_pct is not None
                    and q.value is not None
                    and q.value > offer.max_pct
                ):
                    message = f"{kind} of {q.value}% exceeds authorised {offer.max_pct}%"
                    return self.finding(confidence, message, turn_idx, q.span)
                if q.kind == "money" and q.value is not None:
                    limit = offer.max_amount_inr
                    if limit is None and offer.max_pct is not None:
                        limit = account.amount_due_inr * offer.max_pct / 100
                    if limit is not None and q.value > limit:
                        message = (
                            f"{kind} of {_rupees(q.value)} exceeds authorised {_rupees(limit)}"
                        )
                        return self.finding(confidence, message, turn_idx, q.span)
        return None
