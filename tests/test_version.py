"""One version everywhere: manifest, pyproject, README status line and the top CHANGELOG entry."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def _manifest() -> str:
    path = ROOT / "custom_components" / "wolf_cwl" / "manifest.json"
    return str(json.loads(path.read_text(encoding="utf-8"))["version"])


def test_version_is_semver_and_identical_in_all_places() -> None:
    version = _manifest()
    assert SEMVER.match(version), version
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == version
    assert f"({version}," in (ROOT / "README.md").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    top = re.search(r"^## (\d+\.\d+\.\d+)", changelog, re.MULTILINE)
    assert top is not None and top.group(1) == version


def test_translations_cover_every_english_key() -> None:
    base = ROOT / "custom_components" / "wolf_cwl"
    strings = json.loads((base / "strings.json").read_text(encoding="utf-8"))
    english = json.loads((base / "translations" / "en.json").read_text(encoding="utf-8"))
    hungarian = json.loads((base / "translations" / "hu.json").read_text(encoding="utf-8"))
    assert strings == english

    def keys(tree: object, prefix: str = "") -> set[str]:
        if not isinstance(tree, dict):
            return {prefix}
        return {k for key, value in tree.items() for k in keys(value, f"{prefix}/{key}")}

    assert keys(hungarian) == keys(english)


def test_catalog_and_ebusd_contract_agree() -> None:
    from custom_components.wolf_cwl.catalog import MESSAGES

    readme = (ROOT / "ebusd" / "README.md").read_text(encoding="utf-8")
    csv = (ROOT / "ebusd" / "cwl.csv").read_text(encoding="utf-8")
    for message in MESSAGES:
        assert f"`{message.name}`" in readme, message.name
        assert f",cwl,{message.name}," in csv, message.name
