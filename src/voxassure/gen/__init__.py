"""Synthetic call generator.

Violations are planted by construction, so every label is exact. The generator writes
`calls.jsonl`, `accounts.jsonl`, `preferences.jsonl` and `labels.jsonl`. The auditor
never imports this package's held-out or red-team modules, and never reads labels.
"""
