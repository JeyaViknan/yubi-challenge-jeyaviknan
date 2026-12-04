"""I11 - label isolation: the auditor never sees labels or the evaluation-only families.

Three checks:
1. Static: no module imports the held-out or red-team families, except the evaluation
   modules that exist to use them, and the CLI only inside the `gen` and `redteam`
   commands. Labels files are only read by the CLI's labelled mode, after verdicts.
2. Static, transitive: the module-level import closure of the auditor and of the
   classifier's training code contains no evaluation-only module and no `voxassure.eval`.
3. Runtime: `voxassure run` in a fresh interpreter never loads those modules, and its
   verdicts are byte-identical with no labels file or with a nonsense one.
"""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

from tests.helpers import ROOT

SRC = ROOT / "src"
EVALUATION_ONLY = frozenset(
    {
        "voxassure.gen.heldout_families",
        "voxassure.gen.redteam",
        "voxassure.gen.sample",
        "voxassure.eval.redteam",
    }
)
# Modules allowed to import evaluation-only modules, and where.
ALLOWED = {
    "voxassure.gen.sample": {"<module>"},
    "voxassure.eval.redteam": {"<module>"},
    "voxassure.cli": {"_cmd_gen", "_cmd_redteam"},
}
AUDITOR_ENTRY_POINTS = (
    "voxassure.pipeline",
    "voxassure.policy.compiler",
    "voxassure.guard",
    "voxassure.fuzzy.cascade",
    "voxassure.gen.training",
)


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(SRC).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _modules() -> dict[str, Path]:
    return {_module_name(path): path for path in sorted((SRC / "voxassure").rglob("*.py"))}


def _imports(path: Path) -> list[tuple[str, str]]:
    """(imported module, enclosing function or "<module>") for every import in a file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[tuple[str, str]] = []

    def visit(node: ast.AST, scope: str) -> None:
        for child in ast.iter_child_nodes(node):
            child_scope = scope
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                child_scope = child.name
            if isinstance(child, ast.Import):
                found.extend((alias.name, scope) for alias in child.names)
            elif isinstance(child, ast.ImportFrom) and child.module:
                found.append((child.module, scope))
                found.extend((f"{child.module}.{alias.name}", scope) for alias in child.names)
            visit(child, child_scope)

    visit(tree, "<module>")
    return found


def test_inv_i11_evaluation_only_modules_are_imported_only_where_allowed() -> None:
    problems = []
    for name, path in _modules().items():
        for imported, scope in _imports(path):
            if imported in EVALUATION_ONLY and scope not in ALLOWED.get(name, set()):
                problems.append(f"{name} imports {imported} in {scope}")
    assert problems == []


def test_inv_i11_auditor_import_closure_is_clean() -> None:
    modules = _modules()
    graph = {
        name: {imported for imported, scope in _imports(path) if scope == "<module>"}
        for name, path in modules.items()
    }
    seen: set[str] = set()
    stack = list(AUDITOR_ENTRY_POINTS)
    while stack:
        name = stack.pop()
        if name in seen or name not in modules:
            continue
        seen.add(name)
        stack.extend(graph[name])
    assert {"voxassure.pipeline", "voxassure.gen.training"} <= seen
    assert seen & EVALUATION_ONLY == set()
    assert [name for name in seen if name.startswith("voxassure.eval")] == []


def test_inv_i11_only_the_cli_reads_labels() -> None:
    readers = [
        name
        for name, path in _modules().items()
        if "labels.jsonl" in path.read_text(encoding="utf-8")
        and not name.startswith(("voxassure.gen", "voxassure.eval"))
    ]
    assert readers == ["voxassure.cli"]


RUN_THREE_WAYS = """
import sys
from voxassure.cli import main
for folder, out in zip(sys.argv[2:5], sys.argv[5:8]):
    main(["run", "--input", folder, "--out", out, "--pack", sys.argv[1]])
print("LOADED", " ".join(sorted(m for m in sys.modules if m.startswith("voxassure"))))
"""


def _copy_without_labels(source: Path, target: Path) -> Path:
    target.mkdir()
    for name in ("calls.jsonl", "accounts.jsonl", "preferences.jsonl"):
        shutil.copyfile(source / name, target / name)
    return target


def _pack_without_fuzzy_rules(target: Path) -> Path:
    """The real pack minus R4/R5b/R6, so the fresh interpreter skips the 7 s of cascade
    training. Module imports do not change: the cascade and its training-data module are
    imported at module level whatever the pack holds (asserted below)."""
    pack = yaml.safe_load((ROOT / "policies" / "rbi_recovery_2027.yaml").read_text("utf-8"))
    pack["rules"] = [rule for rule in pack["rules"] if rule["kind"] != "fuzzy"]
    target.write_text(yaml.safe_dump(pack, sort_keys=False, allow_unicode=True), "utf-8")
    return target


def test_inv_i11_run_ignores_labels_and_never_loads_evaluation_modules(
    tiny_sample: Path, tmp_path: Path
) -> None:
    """`voxassure run` in a fresh interpreter, on the same calls with the real labels, no
    labels and nonsense labels: identical verdicts, and no evaluation-only module loaded."""
    pack = _pack_without_fuzzy_rules(tmp_path / "pack.yaml")
    unlabelled = _copy_without_labels(tiny_sample, tmp_path / "none")
    nonsense = _copy_without_labels(tiny_sample, tmp_path / "nonsense")
    lines = []
    for line in (tiny_sample / "calls.jsonl").read_text(encoding="utf-8").splitlines():
        call_id = json.loads(line)["call_id"]
        violations = [{"rule": rule, "turn_idx": 0} for rule in ("R3", "R4", "G1", "R9")]
        lines.append(json.dumps({"call_id": call_id, "violations": violations, "split": "dev"}))
    (nonsense / "labels.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    folders = [tiny_sample, unlabelled, nonsense]
    outs = [tmp_path / f"out_{k}" for k in range(3)]
    result = subprocess.run(
        [sys.executable, "-c", RUN_THREE_WAYS, str(pack), *map(str, folders), *map(str, outs)],
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
        env={"PYTHONPATH": str(SRC), "PYTHONHASHSEED": "0", "PATH": "/usr/bin:/bin"},
    )
    loaded = set(result.stdout.split("LOADED", 1)[1].split())
    assert {"voxassure.pipeline", "voxassure.fuzzy.cascade", "voxassure.gen.training"} <= loaded
    assert loaded & EVALUATION_ONLY == set()
    verdicts = [(out / "verdicts.jsonl").read_bytes() for out in outs]
    assert verdicts[0] == verdicts[1] == verdicts[2]
    assert (outs[0] / "metrics.json").exists()  # labelled mode did run, after the verdicts
