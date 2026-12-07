# Testing Strategy and Honest Verification

Unit tests prove local logic, but real production failures in Rust services usually happen at boundaries: SQL transactions, network reconnects, process groups, framing limits, and cross-language serialization.

## 1. Match Test Types to Failure Modes

- **Unit tests (`#[cfg(test)]`):** Pure parsers, state machines, canonicalization, crypto verification, and error-mapping tables. Map exhaustive error enums in one helper function so new upstream error variants fail to compile rather than falling through to a catch-all.
- **Real-dependency integration tests (`tests/`):** Exercise real SQLite/PostgreSQL transactions, real loopback HTTP/TLS endpoints, real message brokers, and real spawned child processes whenever behavior depends on locks, timeouts, signals, or wire serialization.
  - Example: SQLite serializes writers globally and hides read-modify-write races that only appear on PostgreSQL. Test concurrent two-writer transactions against both backends when both are supported.
- **Conformance & seeded differential tests:** When Rust implements a protocol or shares a contract with another language, replay a shared corpus of valid and invalid fixtures (including edge cases like weak cryptographic keys, Unicode normalization expansions, and escaped control characters) and run seeded randomized differential tests comparing verdicts across implementations.

## 2. Protect Test Integrity

- **Freeze binaries before running external integration suites:** Never point an integration harness at a mutable `target/debug/` binary that concurrent builds can overwrite mid-test. Copy built artifacts to an immutable directory (or verify SHA-256) before testing.
- **Use release builds for timing-sensitive live suites:** Debug builds of crypto/parsing code can be 10–50× slower and trigger spurious timeouts or redeliveries. Never inflate production timeouts just to absorb debug-build latency.
- **Make restart/persistence tests prove the data came from disk:** When testing that persisted state survives a restart, reopen the store without any bootstrap fixture that could silently refill the same data.

## 3. Report Verification Honestly

- **Missing services or credentials are coverage gaps, never passing tests.** If Docker, PostgreSQL, a broker, or a sibling runtime is absent in the current environment, report clearly which tests ran, which were skipped or failed due to missing environment dependencies, and what remains unverified.
- **Pair `cargo-nextest` with doctests:** `cargo nextest run` skips doctests. Always run `cargo test --doc --workspace --locked` alongside it.
- **Run with `--locked`:** Ensure tests validate the exact dependency graph committed in `Cargo.lock`.
- **Prune redundant tests thoughtfully:** Consolidate trivial or duplicate tests when doing so keeps coverage intact while reducing maintenance cost and CI time.
