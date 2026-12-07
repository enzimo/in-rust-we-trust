# In Rust We Trust (`in-rust-we-trust`)

A practical, compiler-first AI coding agent skill and zero-dependency verification toolkit for building reliable Rust projects.

`in-rust-we-trust` distills real-world production Rust practices—strict workspace lints, safe async and process patterns, supply-chain checks, and honest verification—into a lean skill that works with **Universal Agents**, **Claude Code**, **Codex**, **Antigravity**, or as a standalone CLI.

---

## Philosophy

1. **Compiler-first, not regex-first.** Enforce safety and style with `rustc`, `clippy`, `cargo-deny`, and `cargo-machete` instead of brittle line-based scripts.
2. **Strict in production, ergonomic in tests.** Forbid `unsafe` by default, deny `clippy::all`, `clippy::pedantic`, `unwrap_used`, `allow_attributes_without_reason`, `dbg_macro`, `todo`, and `unimplemented` across the workspace, while keeping tests concise via `clippy.toml`.
3. **Real-dependency verification.** Unit tests are necessary but rarely sufficient for async runtimes, databases, network protocols, or process supervision. Test real boundaries and report coverage gaps honestly.
4. **Honest tooling gates.** Never report a check as passing when a tool or test environment is missing. Always run Cargo with `--locked` when `Cargo.lock` exists.
5. **Lean, opinionated tool choices.** Adopt tools that pay for themselves (`cargo-nextest`, `cargo-deny`, `cargo-machete`) and skip hype, conflicting `RUSTC_WRAPPER` stacks, or filesystem-fragile wrappers.

---

## Repository Layout

```text
in-rust-we-trust/
├── LICENSE                         # Apache-2.0
├── README.md                       # Overview and installation
├── SKILL.md                        # Agent skill entrypoint (progressive disclosure)
├── agents/
│   └── openai.yaml                 # Codex metadata
├── assets/
│   ├── workspace-lints.toml        # Drop-in [workspace.lints] configuration
│   ├── clippy.toml                 # Drop-in Clippy test exemptions
│   ├── deny.toml                   # Drop-in cargo-deny v2 policy
│   └── github-rust-ci.yml          # Starter GitHub Actions workflow
├── references/
│   ├── lints-and-invariants.md     # Workspace lints, serde pitfalls, policy tests
│   ├── async-and-concurrency.md    # Tokio ordering, flush vs ack, cancellation, process groups
│   ├── testing-and-verification.md # Unit/integration/differential testing & honest reporting
│   ├── tooling-and-builds.md       # Practical Rust tool matrix (what to use vs skip)
│   └── failure-modes-and-debugging.md # Repro-first debugging, atomicity, GOTCHAS discipline
├── scripts/
│   └── check_rust_repo.py          # Zero-dependency Python 3 doctor & gate CLI
└── tests/
    └── test_check_rust_repo.py     # Unit tests for CLI and skill integrity
```

---

## Quick Start (Standalone CLI)

Requires Python 3.10+ (standard library only, zero third-party packages).

```bash
# Inspect toolchain, RUSTC_WRAPPER conflicts, workspace lints, and config hygiene
python3 scripts/check_rust_repo.py doctor --cwd /path/to/your-rust-repo

# Run the full verification gate (fmt, clippy, nextest+doctest or test, machete, deny)
python3 scripts/check_rust_repo.py gate --cwd /path/to/your-rust-repo

# Strict mode: fail if any optional check is degraded/missing
python3 scripts/check_rust_repo.py gate --cwd /path/to/your-rust-repo --strict

# Include online RustSec advisory check (fetches advisory DB)
python3 scripts/check_rust_repo.py gate --cwd /path/to/your-rust-repo --advisories
```

Both `doctor` and `gate` support `--json` for structured agent consumption.

---

## Installing as an AI Agent Skill

Clone or copy this repository into your agent's skills directory:

- **Universal Agents / Antigravity / Claude Code / Codex:** place this directory under your configured skills folder as `in-rust-we-trust/` (containing `SKILL.md`, `references/`, `assets/`, and `scripts/`).
- The skill uses progressive disclosure: agents load only `SKILL.md` by default and pull specific `references/*.md` files or `assets/*` templates on demand.

---

## Running This Repository's Own Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
