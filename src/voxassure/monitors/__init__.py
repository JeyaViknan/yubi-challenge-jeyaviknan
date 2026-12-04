"""Finite-state runtime monitors, one module per rule kind.

Each monitor exposes `init_state(ctx)`, `step(state, step) -> (state, findings)` and
`finish(state, ctx) -> findings`. State is a small frozen dataclass, replaced (never
mutated) on every step, so the same monitor object can serve many calls at once, the
offline audit and the inline guard alike.
"""
