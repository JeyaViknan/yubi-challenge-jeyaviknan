"""The README and SUBMISSION.md stay true to the repository and the brief: the README's
results table matches bench/results/, every image and local link in both files exists, and
SUBMISSION.md keeps the required header and sections within 800 words."""

import json
import re
from pathlib import Path

import pytest
from scripts import render_tables, wordcount

from voxassure.schema import Account, Call, Label, Preference

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
SUBMISSION = ROOT / "SUBMISSION.md"
HEADER_FIELDS = (
    "Submission Header",
    "Candidate Name",
    "Institution & Roll Identifier",
    "GitHub Repository Link",
    "Target Commit Hash",
)
SECTIONS = (
    "1. Problem Definition",
    "2. Solution Approach with use case",
    "3. User Interface Design",
    "4. System Architecture & Technical Approach",
    "5. Invariants, Concurrency & Edge Conditions",
    "6. Empirical Benchmarks & Performance Metrics",
    "7. Trade-Off Analysis & Scalability Limits",
    "8. AI Assistance Audit Log",
)


def _local_targets(text: str) -> list[str]:
    """Paths in src=, srcset= and Markdown links that are not web addresses or anchors."""
    found = re.findall(r'(?:src|srcset|href)="([^"]+)"', text)
    found += re.findall(r"\]\(([^)\s]+)\)", text)
    return [t.split("#")[0] for t in found if not t.startswith(("http://", "https://", "#"))]


def test_results_table_matches_the_bench_results() -> None:
    text = README.read_text(encoding="utf-8")
    assert render_tables.render(text) == text, "run scripts/render_tables.py"


def test_render_refuses_a_readme_without_the_markers() -> None:
    with pytest.raises(ValueError, match="must contain"):
        render_tables.render("# no table here\n")


@pytest.mark.parametrize("doc", [README, SUBMISSION], ids=lambda doc: doc.name)
def test_every_image_and_local_link_exists(doc: Path) -> None:
    targets = _local_targets(doc.read_text(encoding="utf-8"))
    assert any(t.startswith("docs/assets/") for t in targets)
    missing = [t for t in targets if not (ROOT / t).exists()]
    assert missing == []


def test_submission_stays_within_800_words() -> None:
    assert wordcount.count_words(SUBMISSION.read_text(encoding="utf-8")) <= wordcount.LIMIT


def test_word_count_skips_tokens_without_letters_or_digits() -> None:
    assert wordcount.count_words("| a | b · 3 | -- |") == 3


def test_submission_has_the_header_and_sections_in_order() -> None:
    text = SUBMISSION.read_text(encoding="utf-8")
    fields = re.findall(r"^\*\*(.+?):\*\*", text, flags=re.MULTILINE)
    assert tuple(fields) == HEADER_FIELDS
    headings = re.findall(r"^## (.+)$", text, flags=re.MULTILINE)
    assert tuple(headings) == SECTIONS


def test_the_readme_input_examples_match_the_schema() -> None:
    """Every JSON example in the README's input format parses into the model it shows."""
    blocks = re.findall(r"```json\n(.*?)```", README.read_text(encoding="utf-8"), re.DOTALL)
    shown: set[str] = set()
    for block in blocks:
        record = json.loads(block)
        if "turns" in record:
            call = Call.model_validate(record)
            assert call.events is not None
            assert call.turns
            shown.add("call")
        elif "lender_name" in record:
            Account.model_validate(record)
            shown.add("account")
        elif "avoid_windows" in record:
            Preference.model_validate(record)
            shown.add("preference")
        elif "violations" in record:
            Label.model_validate(record)
            shown.add("label")
    assert shown == {"call", "account", "preference", "label"}
