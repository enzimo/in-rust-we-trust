# Tooling and Build Hygiene

Adopt Rust tools that give clear reliability or speed gains. Skip experimental wrappers and never stack conflicting compiler wrappers.

## 1. Core Toolchain (Non-Negotiable)

- Pin the toolchain in `rust-toolchain.toml` (`channel`, `profile = "minimal"`, `components = ["rustfmt", "clippy"]`) so local machines and CI run identical compiler and Clippy versions.
- Commit `Cargo.lock` for applications and workspaces, and pass `--locked` to `cargo check`, `cargo clippy`, `cargo test`, and `cargo build`.
- Keep feature flags minimal in library crates (avoid `tokio = { features = ["full"] }` in libraries; enable only the exact features used).

## 2. High-Value Optional Tools (Adopt)

| Tool | Purpose | Recommended Usage |
|---|---|---|
| **`cargo-nextest`** | Process-isolated parallel test runner with per-test timeouts and crisp failure output | Local dev and CI (`cargo nextest run --workspace --locked` + `cargo test --doc --workspace --locked`). |
| **`cargo-deny`** | Supply-chain policy: RustSec advisories, SPDX license allowlists, banned/duplicate crates, and registry/git source restrictions | Split offline PR checks (`cargo deny check licenses bans sources --hide-inclusion-graph`) from online scheduled/release advisory checks (`cargo deny check advisories -W unmaintained`). |
| **`cargo-machete`** | Sub-second unused dependency detector (no compilation) | Local dev and CI (`cargo machete --with-metadata`). Add `[package.metadata.cargo-machete] ignored = [...]` only for macro/feature-only false positives. |
| **`cargo-audit`** | Standalone RustSec vulnerability/unsoundness/yanked check | Useful if you do not run `cargo-deny check advisories`, or as a lightweight release-gate step (`cargo audit --deny yanked --deny unsound`). |

## 3. Linkers, Caches, and Watchers (Use Selectively)

- **Fast linking (`rust-lld` / `mold`):** Rust 1.90+ ships and enables `rust-lld` by default on `x86_64-unknown-linux-gnu`. Only install `mold` on huge workspaces where link time is measurably a bottleneck.
- **Build caching (`sccache` or `kache`):** Worth adding when rebuilding across many branches/worktrees or large C/C++ sys crates.
  - **Rule:** Configure **at most one** `RUSTC_WRAPPER` across `env:RUSTC_WRAPPER`, `.cargo/config.toml`, and `~/.cargo/config.toml`.
  - **Filesystem caution:** Tools relying on Copy-on-Write reflinks (`kache` zero-copy restores, `cargo-steward`) work best on local APFS/Btrfs/XFS volumes—not on NFS or network mounts. Prefer `sccache` or plain local `target/` directories on network storage.
- **Target directory cleanup:** Only needed when disk space is tight across many worktrees. Prefer `cargo clean` or mature `cargo-sweep` over early experimental target-GC wrappers.
- **Interactive watchers (`bacon`):** Helpful for human developers editing in a terminal; do not require them in CI or non-interactive AI agent loops.
- **Coverage & mutation testing (`cargo-llvm-cov`, `cargo-mutants`):** Use selectively on critical parsers, authorization engines, or state machines—not on every trivial edit.
