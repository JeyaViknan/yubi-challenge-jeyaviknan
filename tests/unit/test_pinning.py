"""Build reproducibility guards: exact pins, hashed locks, digest-pinned base image."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = ("torch", "transformers", "sentence-transformers", "langchain", "openai")


def _pyproject_deps() -> list[str]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    deps = list(project["dependencies"])
    for extra in project["optional-dependencies"].values():
        deps.extend(extra)
    return deps


def test_every_pyproject_dependency_is_pinned_exactly() -> None:
    for dep in _pyproject_deps():
        assert re.fullmatch(r"[A-Za-z0-9_.\-]+==[0-9][A-Za-z0-9.]*", dep), dep


def test_lockfiles_pin_and_hash_every_package() -> None:
    for name in ("requirements.lock", "requirements-dev.lock"):
        text = (ROOT / name).read_text(encoding="utf-8")
        entries = [line for line in text.splitlines() if re.match(r"^[a-z0-9]", line)]
        assert entries, name
        for entry in entries:
            assert "==" in entry, entry
        blocks = re.split(r"\n(?=[a-z0-9])", text)
        for block in blocks[1:]:
            assert "--hash=sha256:" in block, block.splitlines()[0]


def test_no_forbidden_dependencies() -> None:
    lock = (ROOT / "requirements-dev.lock").read_text(encoding="utf-8").lower()
    for name in FORBIDDEN:
        assert not re.search(rf"^{re.escape(name)}==", lock, flags=re.MULTILINE), name


def test_base_image_is_pinned_by_digest() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    froms = [line for line in dockerfile.splitlines() if line.startswith("FROM ")]
    assert froms
    for line in froms:
        assert re.search(r"@sha256:[0-9a-f]{64}$", line), line
        assert ":latest" not in line


def test_docker_install_requires_hashes() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "--require-hashes" in dockerfile
    assert "--only-binary=:all:" in dockerfile
