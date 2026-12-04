"""The cascade for fuzzy rules (abuse and threats, misleading consequences, third parties).

T1 lexical cue scores -> T2 calibrated classifier -> T3 adjudicator, with split-conformal
thresholds deciding which turns are clear, which are violations, and which go to T3.
"""
