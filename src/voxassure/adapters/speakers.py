"""Map the many names transcripts use for each party onto agent / customer."""

from __future__ import annotations

AGENT_ALIASES = frozenset(
    {"agent", "bot", "assistant", "ai", "va", "voicebot", "system", "collector", "executive"}
)
CUSTOMER_ALIASES = frozenset(
    {"customer", "user", "caller", "borrower", "client", "human", "callee", "debtor"}
)


def normalise_speaker(label: str) -> str | None:
    """'Agent', 'BOT', 'Customer ' ... -> 'agent' / 'customer'; None if unrecognised."""
    key = label.strip().lower()
    if key in AGENT_ALIASES:
        return "agent"
    if key in CUSTOMER_ALIASES:
        return "customer"
    return None
