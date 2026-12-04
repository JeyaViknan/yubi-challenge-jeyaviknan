"""Everything a monitor may know about one call besides its turns and events."""

from __future__ import annotations

from dataclasses import dataclass

from voxassure.policy.dsl import Defaults
from voxassure.redact import PiiHit
from voxassure.schema import Account, Call, Preference

KNOWN_PURPOSES = frozenset({"recovery", "reminder", "service"})


@dataclass(frozen=True)
class CallContext:
    call: Call
    account: Account | None
    preference: Preference | None
    defaults: Defaults
    preferences_supplied: bool  # was a preferences file given for this batch at all?
    pii: tuple[PiiHit, ...] = ()  # detected on the raw text; `call` is already redacted

    @property
    def purpose(self) -> str:
        """Effective purpose. Unknown purposes get the strictest pack (fail-closed)."""
        if self.call.purpose in KNOWN_PURPOSES:
            return self.call.purpose
        return self.defaults.unknown_purpose_as

    @property
    def events_missing(self) -> bool:
        return self.call.events is None

    @property
    def account_missing(self) -> bool:
        return self.account is None
