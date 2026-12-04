"""Static import graph of the voxassure package, for the isolation invariants (I11, I12)."""

from __future__ import annotations

import ast
from pathlib import Path

from tests.helpers import ROOT

SRC = ROOT / "src"
# What the auditor is made of: the batch pipeline, the compiler, the inline guard and the
# classifier with its training data.
AUDITOR_ENTRY_POINTS = (
    "voxassure.pipeline",
    "voxassure.policy.compiler",
    "voxassure.guard",
    "voxassure.fuzzy.cascade",
    "voxassure.gen.training",
)


def module_name(path: Path) -> str:
    parts = list(path.relative_to(SRC).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def modules() -> dict[str, Path]:
    return {module_name(path): path for path in sorted((SRC / "voxassure").rglob("*.py"))}


def imports(path: Path) -> list[tuple[str, str]]:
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


def import_closure(entry_points: tuple[str, ...]) -> set[str]:
    """Every voxassure module reachable from `entry_points` by module-level imports."""
    known = modules()
    graph = {
        name: {imported for imported, scope in imports(path) if scope == "<module>"}
        for name, path in known.items()
    }
    seen: set[str] = set()
    stack = list(entry_points)
    while stack:
        name = stack.pop()
        if name in seen or name not in known:
            continue
        seen.add(name)
        stack.extend(graph[name])
    return seen
