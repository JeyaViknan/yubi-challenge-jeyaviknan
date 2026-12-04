"""Build reproducibility guards: exact pins, hashed locks, digest-pinned base image."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The runtime image ships exactly these packages: numerical code is plain numpy, and there
# is no network client or model runtime, so the audit cannot depend on an external service.
RUNTIME_ALLOWED = frozenset(
    {"annotated-types", "numpy", "pydantic", "pydantic-core", "pyyaml", "typing-extensions",
     "typing-inspection"}
)  # fmt: skip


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


def test_runtime_lock_contains_only_allowed_packages() -> None:
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8").lower()
    names = set(re.findall(r"^([a-z0-9][a-z0-9._-]*)==", lock, flags=re.MULTILINE))
    assert names == RUNTIME_ALLOWED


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
