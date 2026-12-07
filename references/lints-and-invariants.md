# Lints, Safety Boundaries, and Policy Invariants

Enforce Rust engineering standards through the compiler and workspace tests rather than fragile regex checks.

## 1. Centralize Workspace Lints

Define lints once in the workspace root `Cargo.toml` under `[workspace.lints]` and inherit them in every crate with:

```toml
[lints]
workspace = true
```

Recommended baseline (copy from `assets/workspace-lints.toml`):
- `unsafe_code = "forbid"` — prevents accidental `unsafe` across the entire workspace. If a low-level crate truly requires `unsafe`, isolate it into a dedicated crate, document every `unsafe` block with `// SAFETY:`, and test it under Miri.
- `all = { level = "deny", priority = -1 }` and `pedantic = { level = "deny", priority = -1 }` — automatically enforces `await_holding_lock` (part of `clippy::suspicious`), lossy cast warnings (`cast_possible_truncation`, `cast_sign_loss`, `cast_lossless`), `needless_pass_by_value`, `manual_let_else`, and `# Errors` / `# Panics` docs.
- `unwrap_used = "deny"` — eliminates unhandled `.unwrap()` panics in production paths.
- `allow_attributes_without_reason = "deny"` — forces every `#[allow(...)]` or `#[expect(...)]` to state `reason = "..."`.
- `dbg_macro = "deny"`, `todo = "deny"`, `unimplemented = "deny"` — keeps debugging macros and unfinished stubs out of merged code.

### Why `expect_used` is optional
Static invariants such as `LazyLock::new(|| Regex::new(...).expect("constant regex"))` or infallible `write!` into a `String` are often clearest with `.expect("...")`. Denying `unwrap_used` while allowing justified `.expect("...")` gives high signal without forcing noisy workarounds. Enable `expect_used = "deny"` only if your team wants strict zero-expect enforcement.

### The `clippy.toml` integration-test nuance
Setting `allow-unwrap-in-tests = true` in `clippy.toml` exempts `#[test]` functions and `#[cfg(test)]` modules—**not** non-`#[test]` helper functions in `tests/*.rs` integration test crates. When running `cargo clippy --workspace --all-targets`, either:
- use `.expect("descriptive failure")` in shared integration test helpers, or
- place `#![allow(clippy::unwrap_used, reason = "Integration test helpers may unwrap")]` at the top of integration test files.

## 2. Mark Private Crates `publish = false`

In private workspaces, set `publish = false` under `[workspace.package]` and `publish.workspace = true` in every crate. This prevents accidental `cargo publish` to crates.io and lets `cargo-deny`'s `allow-wildcard-paths = true` permit internal `{ path = "../..." }` dependencies while still blocking wildcard version specs (`*`) on external crates.

## 3. Strict Serde & Wire-Contract Boundaries

- **Internally tagged enums drop unknown fields on unit variants:** Even with `#[serde(deny_unknown_fields)]`, an internally tagged unit variant (`Admit`) silently discards unknown JSON fields. Use empty struct variants (`Admit {}`) so extra wire fields are rejected cleanly.
- **Check raw wire frame size before JSON parsing or compaction:** Parsing and re-serializing strips whitespace and can admit an oversized raw frame. Enforce byte limits on the incoming raw bytes (accounting for any framing delimiter such as `\n`) before decoding.
- **Never rely on Serde/schema defaults for protocol versions or message kinds:** Require explicit protocol version and event/message type fields on every frame so incomplete payloads cannot silently pass as valid.
- **Validate against canonical schemas when crossing language boundaries:** Structural Serde deserialization can accept inputs stricter validators reject (or vice versa). Mirror schemas and golden valid/invalid fixtures in one test suite run by both sides.

## 4. Encode Architectural Boundaries as Tests (`repo-policy`)

When an invariant matters across crates—such as "only crate A and crate B may depend on the message broker client," "no secrets or personal details in tracked files," or "generated files match their source schema"—write a lightweight `repo-policy` crate whose `cargo test` fails immediately on violations. Compiler and test enforcement survives refactors; prose reminders do not.
