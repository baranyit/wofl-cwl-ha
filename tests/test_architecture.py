"""Static guards for the bus-safety invariants in AGENTS.md."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[1] / "custom_components" / "wolf_cwl"
CORE_MODULES = [
    "errors.py",
    "const.py",
    "catalog.py",
    "models.py",
    "ebusd_http.py",
    "client.py",
    "ebusd_tcp.py",
    "commands.py",
    "runtime.py",
]
READ_PATH_MODULES = ["ebusd_http.py", "client.py"]
WRITE_MODULES = {"commands", "ebusd_tcp"}
# Query parameters (or ebusd commands) that would make ebusd talk to the bus.
BUS_QUERYING_WORDS = ("required", "poll", "maxage", "?", "scan", "grab")


def _tree(name: str) -> ast.Module:
    return ast.parse((PACKAGE / name).read_text(encoding="utf-8"))


def _strings(tree: ast.Module) -> list[str]:
    """String literals that are code, not docstrings."""
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]


@pytest.mark.parametrize("module", CORE_MODULES)
def test_core_module_has_no_home_assistant_import(module: str) -> None:
    for node in ast.walk(_tree(module)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        assert not any(n == "homeassistant" or n.startswith("homeassistant.") for n in names)


@pytest.mark.parametrize("module", READ_PATH_MODULES)
def test_read_path_never_references_writes(module: str) -> None:
    for node in ast.walk(_tree(module)):
        if isinstance(node, ast.Attribute):
            assert "writ" not in node.attr.lower(), f"{module}: {node.attr}"
        if isinstance(node, ast.Name):
            assert "writ" not in node.id.lower(), f"{module}: {node.id}"
        if isinstance(node, ast.ImportFrom):
            imported = {(node.module or "").split(".")[0]} | {a.name for a in node.names}
            assert not imported & WRITE_MODULES, f"{module} imports {imported & WRITE_MODULES}"


@pytest.mark.parametrize("module", READ_PATH_MODULES)
def test_read_path_sends_no_bus_querying_parameters(module: str) -> None:
    for text in _strings(_tree(module)):
        for word in BUS_QUERYING_WORDS:
            assert word not in text.lower(), f"{module}: {text!r} contains {word!r}"


def test_only_the_tcp_module_opens_connections() -> None:
    for path in sorted(PACKAGE.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in {"open_connection", "post", "put"}:
                assert path.name == "ebusd_tcp.py", f"{path.name}: {node.attr}"


def test_the_only_command_the_integration_builds_is_write() -> None:
    source = (PACKAGE / "ebusd_tcp.py").read_text(encoding="utf-8")
    assert source.count('f"write -c {circuit} {name} {value}"') == 1
    for word in ("scan", "grab", "read -", "hex "):
        assert f'"{word}' not in source
