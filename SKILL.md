---
name: in-rust-we-trust
description: Practical, compiler-first Rust engineering skill and verification toolkit for AI coding agents. Use when setting up, hardening, reviewing, debugging, or verifying Rust crates and workspaces—enforcing strict Cargo workspace lints, Clippy rules, cargo-deny/cargo-machete/cargo-nextest workflows, safe async and process patterns, real-dependency testing, and honest completion gates.
license: Apache-2.0
---

# In Rust We Trust

Compiler-first Rust engineering workflow for AI coding agents: **inspect -> harden -> implement -> verify -> record**.

## Workflow

### 1. Inspect the repository first
Run the zero-dependency doctor script before editing code or recommending tools:

```bash
python3 scripts/check_rust_repo.py doctor --cwd <repo-root> --json
```

Check:
- **Blocking issues (`exit_code == 2`):** missing `rustc`/`cargo`, or conflicting `RUSTC_WRAPPER` configurations across environment variables and Cargo configs. Resolve before building.
- **Workspace hygiene:** pinned `rust-toolchain.toml`, committed `Cargo.lock`, centralized `[workspace.lints]`, `clippy.toml`, `deny.toml`, and `publish = false` on private crates.

### 2. Enforce compiler-backed guardrails
Prefer Cargo, `rustc`, and `clippy` over ad-hoc lint scripts. When hardening an existing workspace or starting a new one, load [references/lints-and-invariants.md](references/lints-and-invariants.md) and apply the templates from `assets/`:

- [assets/workspace-lints.toml](assets/workspace-lints.toml) — `unsafe_code = "forbid"`, `clippy::all = "deny"`, `clippy::pedantic = "deny"`, `unwrap_used = "deny"`, `allow_attributes_without_reason = "deny"`, `dbg_macro = "deny"`, `todo = "deny"`, `unimplemented = "deny"`.
- [assets/clippy.toml](assets/clippy.toml) — allows `.unwrap()`, `.expect()`, and prints inside `#[test]` / `#[cfg(test)]` while keeping production code strict.
- [assets/deny.toml](assets/deny.toml) — license allowlists, source restrictions, wildcard bans, and RustSec advisory checks.
- [assets/github-rust-ci.yml](assets/github-rust-ci.yml) — splits offline PR checks (`fmt`, `clippy`, `machete`, `deny licenses bans sources`, `test`) from online advisory checks.

### 3. Load domain references only when needed

| Situation | Read |
|---|---|
| Tightening lints, strict Serde DTOs, boundary-enforcement tests | [references/lints-and-invariants.md](references/lints-and-invariants.md) |
| Tokio tasks, channels, locks, network flushes, bounded I/O, child processes | [references/async-and-concurrency.md](references/async-and-concurrency.md) |
| Choosing unit vs integration/live/differential tests and verifying fixtures | [references/testing-and-verification.md](references/testing-and-verification.md) |
| Choosing Cargo tools (`nextest`, `deny`, `machete`, linkers, build caches) | [references/tooling-and-builds.md](references/tooling-and-builds.md) |
| Debugging failures, transactional state, root-cause fixes, `GOTCHAS.md` | [references/failure-modes-and-debugging.md](references/failure-modes-and-debugging.md) |

### 4. Verify honestly before calling work done
Run the verification gate:

```bash
python3 scripts/check_rust_repo.py gate --cwd <repo-root> --json
```

This runs, in order:
1. `cargo fmt --all -- --check`
2. `cargo clippy --workspace --all-targets --all-features --locked -- -D warnings`
3. `cargo nextest run --workspace --locked` + `cargo test --doc --workspace --locked` (falls back to `cargo test --workspace --locked` if `cargo-nextest` is absent)
4. `cargo machete --with-metadata` (reported as `degraded` if absent)
5. `cargo deny check licenses bans sources --hide-inclusion-graph` when `deny.toml` exists (reported as `degraded` if `cargo-deny` is absent; add `--advisories` to also query RustSec online)

Pass `--strict` to fail if any optional check is `degraded`.

### 5. Capture durable lessons
When a subtle bug, dependency quirk, or concurrency race is resolved, add both a regression test that reproduces the failure and a short entry to the repository's `GOTCHAS.md` (observed symptom, root cause, current approach, prevention test).

## Non-Negotiable Engineering Floor

1. **Forbid `unsafe` unless explicitly justified.** Default every crate to `unsafe_code = "forbid"`. Only relax on a dedicated low-level crate with documented `// SAFETY:` invariants and Miri/audit coverage.
2. **Zero `.unwrap()` in production code.** Propagate structured errors (`thiserror` for libraries, `anyhow` or typed errors for binaries). Use `.expect("invariant")` only for proven invariants (such as static regexes) or eliminate it via `Result`.
3. **Every `#[allow(...)]` requires a `reason = "..."`.** Never silence a lint without stating why it is safe or intentional.
4. **Always respect `Cargo.lock`.** Run build, lint, and test commands with `--locked` unless deliberately updating dependencies.
5. **One `RUSTC_WRAPPER` at most.** Never stack `sccache`, `kache`, or custom wrappers across environment variables and Cargo config files.
6. **Honest status reporting.** Missing services, credentials, or optional tools are coverage gaps (`degraded`), never passing checks.
7. **Fix root causes, not symptoms.** Replicate failures first; never hide anomalous states behind silent fallbacks.
