#!/usr/bin/env python3
"""Zero-dependency Rust repository doctor and verification gate.

Subcommands:
  doctor  Inspect core Rust toolchain, optional tools, RUSTC_WRAPPER conflicts,
          workspace lint hygiene, and dependency configuration.
  gate    Run fmt, clippy (-D warnings), nextest+doctest (or cargo test),
          cargo-machete, and cargo-deny, reporting missing tools honestly as
          `degraded` instead of silently passing.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

RUSTC_WRAPPER_RE = re.compile(r'^\s*rustc-wrapper\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
GIT_DEP_RE = re.compile(r'\bgit\s*=')
GIT_PIN_RE = re.compile(r'\b(rev|tag)\s*=')
TOKIO_FULL_RE = re.compile(r'\btokio\s*=\s*\{[^}]*features\s*=\s*\[[^\]]*"full"[^\]]*\]')


def probe_command(cmd: list[str], cwd: Path | None = None, timeout: int = 5) -> dict[str, Any]:
    """Return installation status and first version line for a CLI tool."""
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"installed": False, "version": None}
    if proc.returncode != 0:
        return {"installed": False, "version": None}
    raw = (proc.stdout or proc.stderr or "").strip()
    first_line = raw.splitlines()[0] if raw else "installed"
    return {"installed": True, "version": first_line}


def read_text_safe(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def extract_rustc_wrappers(toml_text: str | None) -> list[str]:
    if not toml_text:
        return []
    return [match.group(1) for match in RUSTC_WRAPPER_RE.finditer(toml_text)]


def iter_cargo_tomls(root: Path) -> list[Path]:
    """Collect Cargo.toml files while skipping target/ and hidden VCS/vendor dirs."""
    results: list[Path] = []
    skip_dirs = {"target", ".git", "node_modules", ".venv"}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
        if "Cargo.toml" in filenames:
            results.append(Path(dirpath) / "Cargo.toml")
    return results


def inspect_project(cwd: Path, home_dir: Path | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    """Inspect a Rust project or workspace without executing build commands."""
    env_map = os.environ if env is None else env
    home = Path.home() if home_dir is None else home_dir

    root_toml_path = cwd / "Cargo.toml"
    root_toml = read_text_safe(root_toml_path)
    is_rust_project = root_toml is not None
    is_workspace = bool(root_toml and re.search(r"(?m)^\[workspace\]", root_toml))

    has_clippy_toml = (cwd / "clippy.toml").is_file() or (cwd / ".clippy.toml").is_file()
    has_deny_toml = (cwd / "deny.toml").is_file()
    has_rust_toolchain = (cwd / "rust-toolchain.toml").is_file() or (cwd / "rust-toolchain").is_file()
    has_cargo_lock = (cwd / "Cargo.lock").is_file()

    has_workspace_lints = bool(
        root_toml and re.search(r"(?m)^\[workspace\.lints(?:\.|\])", root_toml)
    )
    has_root_lints = bool(root_toml and re.search(r"(?m)^\[lints(?:\.|\])", root_toml))
    has_forbid_unsafe = bool(root_toml and re.search(r'unsafe_code\s*=\s*"forbid"', root_toml))

    wrapper_sources: list[dict[str, str]] = []
    env_wrapper = env_map.get("RUSTC_WRAPPER", "").strip()
    if env_wrapper:
        wrapper_sources.append({"source": "env:RUSTC_WRAPPER", "value": env_wrapper})
    for source_label, config_path in [
        ("project:.cargo/config.toml", cwd / ".cargo" / "config.toml"),
        ("home:~/.cargo/config.toml", home / ".cargo" / "config.toml"),
    ]:
        for wrapper in extract_rustc_wrappers(read_text_safe(config_path)):
            wrapper_sources.append({"source": source_label, "value": wrapper})

    unique_wrappers = sorted({os.path.basename(item["value"]) for item in wrapper_sources})
    wrapper_conflict = len(unique_wrappers) > 1

    unpinned_git_deps: list[str] = []
    tokio_full_in_libs: list[str] = []
    crates_missing_lints: list[str] = []

    if is_rust_project:
        for cargo_path in iter_cargo_tomls(cwd):
            rel = cargo_path.relative_to(cwd).as_posix()
            text = read_text_safe(cargo_path) or ""
            is_package = bool(re.search(r"(?m)^\[package\]", text))
            has_lib = bool(re.search(r"(?m)^\[lib\]", text)) or (cargo_path.parent / "src" / "lib.rs").is_file()
            if is_package:
                has_crate_lints = bool(re.search(r"(?m)^\[lints(?:\.|\])", text))
                if not has_crate_lints:
                    crates_missing_lints.append(rel)
            for line_no, line in enumerate(text.splitlines(), start=1):
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                if GIT_DEP_RE.search(line) and not GIT_PIN_RE.search(line):
                    unpinned_git_deps.append(f"{rel}:{line_no}")
                if has_lib and TOKIO_FULL_RE.search(line):
                    tokio_full_in_libs.append(f"{rel}:{line_no}")

    return {
        "cwd": str(cwd),
        "is_rust_project": is_rust_project,
        "is_workspace": is_workspace,
        "has_cargo_lock": has_cargo_lock,
        "has_rust_toolchain": has_rust_toolchain,
        "has_clippy_toml": has_clippy_toml,
        "has_deny_toml": has_deny_toml,
        "has_workspace_lints": has_workspace_lints,
        "has_root_lints": has_root_lints,
        "has_forbid_unsafe_at_root": has_forbid_unsafe,
        "crates_missing_lints": crates_missing_lints,
        "unpinned_git_deps": unpinned_git_deps,
        "tokio_full_in_libs": tokio_full_in_libs,
        "rustc_wrappers": wrapper_sources,
        "rustc_wrapper_conflict": wrapper_conflict,
    }


def run_doctor(cwd: Path, home_dir: Path | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    probe_cwd = cwd if cwd.is_dir() else None
    core = {
        "rustc": probe_command(["rustc", "--version"], cwd=probe_cwd),
        "cargo": probe_command(["cargo", "--version"], cwd=probe_cwd),
        "rustfmt": probe_command(["rustfmt", "--version"], cwd=probe_cwd),
        "clippy": probe_command(["cargo", "clippy", "--version"], cwd=probe_cwd),
    }
    optional = {
        "cargo_nextest": probe_command(["cargo", "nextest", "--version"], cwd=probe_cwd),
        "cargo_deny": probe_command(["cargo", "deny", "--version"], cwd=probe_cwd),
        "cargo_machete": probe_command(["cargo", "machete", "--version"], cwd=probe_cwd),
        "cargo_audit": probe_command(["cargo", "audit", "--version"], cwd=probe_cwd),
    }
    project = inspect_project(cwd, home_dir=home_dir, env=env)

    blocking: list[str] = []
    if not core["rustc"]["installed"] or not core["cargo"]["installed"]:
        blocking.append("Missing core Rust toolchain (rustc/cargo). Install via rustup.")
    if not core["rustfmt"]["installed"]:
        blocking.append("Missing rustfmt component (`rustup component add rustfmt`).")
    if not core["clippy"]["installed"]:
        blocking.append("Missing clippy component (`rustup component add clippy`).")
    if project["rustc_wrapper_conflict"]:
        joined = ", ".join(f'{w["source"]}={w["value"]}' for w in project["rustc_wrappers"])
        blocking.append(f"Conflicting RUSTC_WRAPPER configurations ({joined}). Keep at most one.")

    degraded = [name for name, info in optional.items() if not info["installed"]]

    recommendations: list[str] = []
    if project["is_rust_project"]:
        if not project["has_rust_toolchain"]:
            recommendations.append("Add rust-toolchain.toml to pin compiler, rustfmt, and clippy versions.")
        if project["is_workspace"] and not project["has_workspace_lints"]:
            recommendations.append("Define [workspace.lints] in root Cargo.toml (see assets/workspace-lints.toml).")
        elif not project["is_workspace"] and not project["has_root_lints"]:
            recommendations.append("Define [lints] in Cargo.toml (see assets/workspace-lints.toml).")
        if project["crates_missing_lints"]:
            recommendations.append(
                "Add `[lints] workspace = true` (or explicit lints) to: "
                + ", ".join(project["crates_missing_lints"])
            )
        if not project["has_clippy_toml"]:
            recommendations.append("Add clippy.toml (assets/clippy.toml) to allow .unwrap()/.expect() in tests.")
        if not project["has_deny_toml"]:
            recommendations.append("Add deny.toml (assets/deny.toml) and run `cargo deny check`.")
        if project["unpinned_git_deps"]:
            recommendations.append("Pin git dependencies with rev= or tag=: " + ", ".join(project["unpinned_git_deps"]))
        if project["tokio_full_in_libs"]:
            recommendations.append(
                'Trim tokio features=["full"] in library crates: ' + ", ".join(project["tokio_full_in_libs"])
            )

    return {
        "status": "issues" if blocking else "ok",
        "exit_code": 2 if blocking else 0,
        "core": core,
        "optional": optional,
        "project": project,
        "blocking": blocking,
        "degraded": degraded,
        "recommendations": recommendations,
    }


def run_step(name: str, cmd: list[str], cwd: Path, timeout_sec: int) -> dict[str, Any]:
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        duration_ms = int((time.monotonic() - start) * 1000)
        combined = (proc.stderr or proc.stdout or "").strip()
        return {
            "name": name,
            "command": " ".join(cmd),
            "status": "pass" if proc.returncode == 0 else "fail",
            "exit_code": proc.returncode,
            "timed_out": False,
            "duration_ms": duration_ms,
            "output": "" if proc.returncode == 0 else combined[-2000:],
        }
    except subprocess.TimeoutExpired:
        duration_ms = int((time.monotonic() - start) * 1000)
        return {
            "name": name,
            "command": " ".join(cmd),
            "status": "fail",
            "exit_code": 124,
            "timed_out": True,
            "duration_ms": duration_ms,
            "output": f"Command timed out after {timeout_sec}s",
        }
    except OSError as exc:
        duration_ms = int((time.monotonic() - start) * 1000)
        return {
            "name": name,
            "command": " ".join(cmd),
            "status": "fail",
            "exit_code": 127,
            "timed_out": False,
            "duration_ms": duration_ms,
            "output": str(exc),
        }


def run_gate(
    cwd: Path,
    *,
    strict: bool = False,
    advisories: bool = False,
    use_locked: bool | None = None,
    timeout_sec: int = 300,
) -> dict[str, Any]:
    root_toml = read_text_safe(cwd / "Cargo.toml")
    if root_toml is None:
        return {
            "status": "fail",
            "exit_code": 2,
            "cwd": str(cwd),
            "error": f"No Cargo.toml found in {cwd}",
            "gates": [],
        }

    is_workspace = bool(re.search(r"(?m)^\[workspace\]", root_toml))
    has_lib = is_workspace or bool(re.search(r"(?m)^\[lib\]", root_toml)) or (cwd / "src" / "lib.rs").is_file()
    locked = (cwd / "Cargo.lock").is_file() if use_locked is None else use_locked

    scope_args = ["--workspace"] if is_workspace else []
    locked_args = ["--locked"] if locked else []

    gates: list[dict[str, Any]] = []
    gates.append(run_step("fmt", ["cargo", "fmt", "--all", "--", "--check"], cwd, timeout_sec))
    gates.append(
        run_step(
            "clippy",
            ["cargo", "clippy", *scope_args, "--all-targets", "--all-features", *locked_args, "--", "-D", "warnings"],
            cwd,
            timeout_sec,
        )
    )

    if probe_command(["cargo", "nextest", "--version"], cwd=cwd)["installed"]:
        gates.append(
            run_step(
                "nextest",
                ["cargo", "nextest", "run", *scope_args, *locked_args, "--no-tests=warn"],
                cwd,
                timeout_sec,
            )
        )
        if has_lib:
            gates.append(run_step("doctest", ["cargo", "test", "--doc", *scope_args, *locked_args], cwd, timeout_sec))
    else:
        gates.append(run_step("test", ["cargo", "test", *scope_args, *locked_args], cwd, timeout_sec))

    if probe_command(["cargo", "machete", "--version"], cwd=cwd)["installed"]:
        gates.append(run_step("machete", ["cargo", "machete", "--with-metadata"], cwd, timeout_sec))
    else:
        gates.append({"name": "machete", "status": "degraded", "reason": "cargo-machete not installed"})

    if (cwd / "deny.toml").is_file():
        if probe_command(["cargo", "deny", "--version"], cwd=cwd)["installed"]:
            gates.append(
                run_step(
                    "deny_policy",
                    ["cargo", "deny", "check", "licenses", "bans", "sources", "--hide-inclusion-graph"],
                    cwd,
                    timeout_sec,
                )
            )
            if advisories:
                gates.append(
                    run_step(
                        "deny_advisories",
                        ["cargo", "deny", "check", "advisories", "-W", "unmaintained"],
                        cwd,
                        timeout_sec,
                    )
                )
        else:
            gates.append({"name": "deny_policy", "status": "degraded", "reason": "cargo-deny not installed"})
    elif advisories:
        gates.append({"name": "deny_advisories", "status": "degraded", "reason": "deny.toml not present"})

    failed = any(g["status"] == "fail" for g in gates)
    degraded = any(g["status"] == "degraded" for g in gates)
    status = "fail" if failed else "degraded" if degraded else "pass"
    exit_code = 2 if (failed or (strict and degraded)) else 0
    return {
        "status": status,
        "exit_code": exit_code,
        "cwd": str(cwd),
        "locked": locked,
        "workspace": is_workspace,
        "gates": gates,
    }


def format_doctor(report: dict[str, Any]) -> str:
    lines = [
        f'in-rust-we-trust doctor — {report["status"].upper()} ({report["project"]["cwd"]})',
        "",
        "Core toolchain:",
    ]
    for name, info in report["core"].items():
        lines.append(f'  - {name}: {info["version"] if info["installed"] else "MISSING"}')
    lines.append("")
    lines.append("Optional tools:")
    for name, info in report["optional"].items():
        lines.append(f'  - {name}: {info["version"] if info["installed"] else "not installed"}')
    if report["blocking"]:
        lines.append("")
        lines.append("BLOCKING:")
        for item in report["blocking"]:
            lines.append(f"  ! {item}")
    if report["recommendations"]:
        lines.append("")
        lines.append("Recommendations:")
        for item in report["recommendations"]:
            lines.append(f"  * {item}")
    return "\n".join(lines)


def format_gate(report: dict[str, Any]) -> str:
    if "error" in report:
        return f'Error: {report["error"]}'
    lines = [f'in-rust-we-trust gate — {report["status"].upper()} ({report["cwd"]})']
    for gate in report["gates"]:
        detail = ""
        if "reason" in gate:
            detail = f' ({gate["reason"]})'
        elif "duration_ms" in gate:
            detail = f' ({gate["duration_ms"]}ms)'
        lines.append(f'  - {gate["name"]}: {gate["status"].upper()}{detail}')
        if gate.get("output"):
            lines.append(gate["output"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="In Rust We Trust — doctor and verification gate")
    sub = parser.add_subparsers(dest="command", required=True)

    doc_p = sub.add_parser("doctor", help="Inspect Rust toolchain, wrappers, and workspace lint hygiene")
    doc_p.add_argument("--cwd", type=Path, default=Path.cwd(), help="Target Rust repository or workspace directory")
    doc_p.add_argument("--json", action="store_true", help="Emit JSON report")

    gate_p = sub.add_parser("gate", help="Run fmt, clippy, tests, machete, and deny checks")
    gate_p.add_argument("--cwd", type=Path, default=Path.cwd(), help="Target Rust repository or workspace directory")
    gate_p.add_argument("--json", action="store_true", help="Emit JSON report")
    gate_p.add_argument("--strict", action="store_true", help="Exit non-zero if any optional check is degraded")
    gate_p.add_argument("--advisories", action="store_true", help="Also run online RustSec advisories check")
    gate_p.add_argument("--no-locked", action="store_true", help="Omit --locked even when Cargo.lock exists")
    gate_p.add_argument("--timeout", type=int, default=300, help="Per-command timeout in seconds (default: 300)")

    args = parser.parse_args(argv)
    cwd = args.cwd.resolve()

    if args.command == "doctor":
        report = run_doctor(cwd)
        print(json.dumps(report, indent=2) if args.json else format_doctor(report))
        return int(report["exit_code"])

    report = run_gate(
        cwd,
        strict=args.strict,
        advisories=args.advisories,
        use_locked=False if args.no_locked else None,
        timeout_sec=args.timeout,
    )
    print(json.dumps(report, indent=2) if args.json else format_gate(report))
    return int(report["exit_code"])


if __name__ == "__main__":
    sys.exit(main())
