"""Unit tests for scripts/check_rust_repo.py and skill integrity."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_rust_repo as cli  # noqa: E402


class TestDoctorAndProjectInspection(unittest.TestCase):
    def test_detects_rustc_wrapper_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            home = Path(tmp) / "home"
            (root / ".cargo").mkdir(parents=True)
            (home / ".cargo").mkdir(parents=True)
            (root / "Cargo.toml").write_text('[package]\nname = "demo"\nversion = "0.1.0"\n', encoding="utf-8")
            (root / ".cargo" / "config.toml").write_text('[build]\nrustc-wrapper = "sccache"\n', encoding="utf-8")
            (home / ".cargo" / "config.toml").write_text('[build]\nrustc-wrapper = "kache"\n', encoding="utf-8")

            report = cli.inspect_project(root, home_dir=home, env={})
            self.assertTrue(report["rustc_wrapper_conflict"])
            self.assertEqual(len(report["rustc_wrappers"]), 2)

            doc = cli.run_doctor(root, home_dir=home, env={})
            self.assertEqual(doc["status"], "issues")
            self.assertEqual(doc["exit_code"], 2)
            self.assertTrue(any("RUSTC_WRAPPER" in msg for msg in doc["blocking"]))

    def test_single_rustc_wrapper_across_sources_is_not_a_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            home = Path(tmp) / "home"
            (root / ".cargo").mkdir(parents=True)
            home.mkdir(parents=True)
            (root / "Cargo.toml").write_text('[package]\nname = "demo"\nversion = "0.1.0"\n', encoding="utf-8")
            (root / ".cargo" / "config.toml").write_text(
                '[build]\nrustc-wrapper = "/usr/bin/sccache"\n', encoding="utf-8"
            )

            report = cli.inspect_project(root, home_dir=home, env={"RUSTC_WRAPPER": "sccache"})
            self.assertFalse(report["rustc_wrapper_conflict"])

    def test_flags_missing_lints_unpinned_git_and_tokio_full_in_lib(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            crate_dir = root / "crates" / "my-lib"
            (crate_dir / "src").mkdir(parents=True)
            (crate_dir / "src" / "lib.rs").write_text("pub fn hi() {}\n", encoding="utf-8")
            (root / "Cargo.toml").write_text('[workspace]\nmembers = ["crates/my-lib"]\n', encoding="utf-8")
            (crate_dir / "Cargo.toml").write_text(
                '[package]\nname = "my-lib"\nversion = "0.1.0"\n\n'
                "[dependencies]\n"
                'tokio = { version = "1", features = ["full"] }\n'
                'foo = { git = "https://example.com/foo.git" }\n',
                encoding="utf-8",
            )

            report = cli.inspect_project(root, home_dir=root / "empty-home", env={})
            self.assertTrue(report["is_workspace"])
            self.assertFalse(report["has_workspace_lints"])
            self.assertEqual(report["crates_missing_lints"], ["crates/my-lib/Cargo.toml"])
            self.assertEqual(report["unpinned_git_deps"], ["crates/my-lib/Cargo.toml:7"])
            self.assertEqual(report["tokio_full_in_libs"], ["crates/my-lib/Cargo.toml:6"])

    def test_clean_hardened_workspace_has_no_recommendations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            crate_dir = root / "crates" / "core"
            (crate_dir / "src").mkdir(parents=True)
            (crate_dir / "src" / "lib.rs").write_text("pub fn ok() {}\n", encoding="utf-8")
            (root / "Cargo.toml").write_text(
                '[workspace]\nmembers = ["crates/core"]\n\n'
                '[workspace.lints.rust]\nunsafe_code = "forbid"\n',
                encoding="utf-8",
            )
            (crate_dir / "Cargo.toml").write_text(
                '[package]\nname = "core"\nversion = "0.1.0"\n\n[lints]\nworkspace = true\n',
                encoding="utf-8",
            )
            (root / "rust-toolchain.toml").write_text('[toolchain]\nchannel = "1.95.0"\n', encoding="utf-8")
            (root / "clippy.toml").write_text("allow-unwrap-in-tests = true\n", encoding="utf-8")
            (root / "deny.toml").write_text("[advisories]\nversion = 2\n", encoding="utf-8")

            with mock.patch.object(cli, "probe_command", return_value={"installed": True, "version": "1.0"}):
                doc = cli.run_doctor(root, home_dir=root / "empty-home", env={})
            self.assertEqual(doc["status"], "ok")
            self.assertEqual(doc["recommendations"], [])


class TestGateHonesty(unittest.TestCase):
    def test_gate_fails_when_no_cargo_toml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = cli.run_gate(Path(tmp))
            self.assertEqual(report["status"], "fail")
            self.assertEqual(report["exit_code"], 2)

    def test_gate_marks_missing_optional_tools_degraded_and_strict_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Cargo.toml").write_text('[package]\nname = "demo"\nversion = "0.1.0"\n', encoding="utf-8")
            (root / "Cargo.lock").write_text("", encoding="utf-8")
            (root / "deny.toml").write_text("", encoding="utf-8")

            def fake_probe(cmd: list[str], cwd: Path | None = None, timeout: int = 5) -> dict[str, object]:
                self.assertEqual(cwd, root)
                return {"installed": False, "version": None}

            def fake_step(name: str, cmd: list[str], cwd: Path, timeout_sec: int) -> dict[str, object]:
                return {
                    "name": name,
                    "command": " ".join(cmd),
                    "status": "pass",
                    "exit_code": 0,
                    "timed_out": False,
                    "duration_ms": 1,
                    "output": "",
                }

            with (
                mock.patch.object(cli, "probe_command", side_effect=fake_probe),
                mock.patch.object(cli, "run_step", side_effect=fake_step),
            ):
                normal = cli.run_gate(root, strict=False)
                strict = cli.run_gate(root, strict=True)

            self.assertEqual(normal["status"], "degraded")
            self.assertEqual(normal["exit_code"], 0)
            self.assertEqual(strict["status"], "degraded")
            self.assertEqual(strict["exit_code"], 2)
            names = {g["name"]: g["status"] for g in normal["gates"]}
            self.assertEqual(names["machete"], "degraded")
            self.assertEqual(names["deny_policy"], "degraded")
            self.assertTrue(normal["locked"])


class TestSkillStructure(unittest.TestCase):
    def test_skill_frontmatter_and_local_links_exist(self) -> None:
        skill_md = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill_md.startswith("---\n"))
        self.assertIn("name: in-rust-we-trust\n", skill_md)
        self.assertIn("description: ", skill_md)

        links = re.findall(r"\]\(((?:references|assets|scripts)/[^)]+)\)", skill_md)
        self.assertGreaterEqual(len(links), 8)
        for rel in links:
            target = REPO_ROOT / rel
            self.assertTrue(target.is_file(), f"Broken local skill link: {rel}")

    def test_no_private_repo_or_host_path_leaks(self) -> None:
        forbidden = [
            "ua-rust",
            "universal-agents",
            "ua-kernel",
            "ua-runtime-host",
            "ua-wire",
            "ua-access",
            "/home/node",
            "/Users/",
        ]
        for path in REPO_ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
                continue
            if path.name == "test_check_rust_repo.py":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for token in forbidden:
                self.assertNotIn(token, text, f"Forbidden token {token!r} found in {path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    unittest.main()
