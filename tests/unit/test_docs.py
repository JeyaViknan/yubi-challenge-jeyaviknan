"""The README stays true to the repository: its results table matches bench/results/ and
every image and local link it uses points at a file that exists."""

import re
from pathlib import Path

import pytest
from scripts import render_tables

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"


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


def test_every_image_and_local_link_in_the_readme_exists() -> None:
    targets = _local_targets(README.read_text(encoding="utf-8"))
    assert any(t.startswith("docs/assets/") for t in targets)
    missing = [t for t in targets if not (ROOT / t).exists()]
    assert missing == []
