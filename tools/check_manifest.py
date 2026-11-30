#!/usr/bin/env python3
"""Validate mod metadata, Cargo wiring and the pinned Horizon SDK reference."""
import argparse
import json
import re
import tomllib
from pathlib import Path

REVISION = re.compile(r"^[0-9a-f]{40}$")
MOD_ID = re.compile(r"^[a-z0-9_.-]+$")
VERSION = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
WORKFLOW = ".github/workflows/rust.yml"
SDK_CRATE = ".horizon/sdk/api/crates/horizon-mod-api"


def validate(root: Path) -> list[str]:
    errors: list[str] = []

    def load_toml(rel: str) -> dict:
        try:
            return tomllib.loads((root / rel).read_text(encoding="utf-8"))
        except FileNotFoundError:
            errors.append(f"{rel}: file is missing")
        except (tomllib.TOMLDecodeError, UnicodeError) as exc:
            errors.append(f"{rel}: invalid TOML: {exc}")
        return {}

    mod = load_toml("horizon-mod.toml")
    cargo = load_toml("Cargo.toml")
    try:
        compat = json.loads((root / "compatibility.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append("compatibility.json: file is missing")
        compat = {}
    except (json.JSONDecodeError, UnicodeError) as exc:
        errors.append(f"compatibility.json: invalid JSON: {exc}")
        compat = {}
    if not isinstance(compat, dict):
        errors.append("compatibility.json: expected an object")
        compat = {}

    mod_id, version = mod.get("id"), mod.get("version")
    native = mod.get("native", {})
    horizon, mixins = native.get("horizon"), native.get("mixins")

    if not isinstance(mod_id, str) or not MOD_ID.fullmatch(mod_id):
        errors.append("horizon-mod.toml: id must be a lowercase resource namespace")
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        errors.append("horizon-mod.toml: version must be semantic major.minor.patch")
    if mod.get("api") != "0.2":
        errors.append('horizon-mod.toml: api must be "0.2"')
    if native.get("game") != "26.3":
        errors.append("horizon-mod.toml: [native].game must be 26.3")
    for key, value in (("horizon", horizon), ("mixins", mixins)):
        if not isinstance(value, str) or not REVISION.fullmatch(value):
            errors.append(f"horizon-mod.toml: [native].{key} must be a full commit SHA")

    if compat.get("horizon_revision") != horizon:
        errors.append("compatibility.json: horizon_revision must match [native].horizon")
    if compat.get("horizon_mixins_revision") != mixins:
        errors.append("compatibility.json: horizon_mixins_revision must match [native].mixins")
    if compat.get("mixin_schema") != 6:
        errors.append("compatibility.json: mixin_schema must be 6")

    package = cargo.get("package", {})
    if version and package.get("version") != version:
        errors.append("Cargo.toml: package.version must match the mod version")
    dependency = cargo.get("dependencies", {}).get("mod_api", {})
    if not isinstance(dependency, dict) or dependency.get("package") != "horizon-mod-api":
        errors.append("Cargo.toml: dependencies.mod_api must be package horizon-mod-api")
        dependency = {}
    dep_path = dependency.get("path")
    if not isinstance(dep_path, str) or not dep_path:
        errors.append("Cargo.toml: mod_api must use a local SDK path dependency")
    else:
        resolved = (root / dep_path).resolve()
        if root.resolve() not in resolved.parents:
            errors.append("Cargo.toml: mod_api path escapes the repository")
        elif resolved != (root / SDK_CRATE).resolve():
            errors.append(f"Cargo.toml: mod_api path must be {SDK_CRATE}")

    try:
        workflow = (root / WORKFLOW).read_text(encoding="utf-8")
    except FileNotFoundError:
        errors.append(f"{WORKFLOW}: file is missing")
    else:
        if "api-source.tar.xz" not in workflow:
            errors.append(f"{WORKFLOW}: must restore the SDK from api-source.tar.xz")
        if "horizon-mod.toml" not in workflow:
            errors.append(f"{WORKFLOW}: must derive the SDK revision from horizon-mod.toml")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = validate(args.root.resolve())
    for error in errors:
        print(f"FAIL: {error}")
    if errors:
        return 1
    print("OK: mod metadata, Cargo wiring and Horizon pin agree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
