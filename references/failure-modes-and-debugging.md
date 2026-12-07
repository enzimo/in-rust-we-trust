# Failure Modes, Transactional State, and Debugging Discipline

## 1. Replicate First, Fix Root Causes

- Never guess a fix from an error message or web search alone. Reproduce the exact failure with a focused test or probe first.
- Do not mask an unexplained failure behind a fallback path. If a secondary fallback is genuinely required by architecture, keep it explicit, emit structured warning logs with correlation identifiers, and test both the primary path and the warning path.
- If a fix triggers unexpected secondary failures, stop and trace the causal chain instead of patching symptoms one by one.

## 2. Fail Closed and Keep Failures Observable

- Never collapse a storage error, worker crash, or invalid config reload into an "unknown" or stale cached permission. On a failed reload of security/policy data, clear stale cached rules and refuse requests until repaired.
- Use structured `tracing` events with stable event names and identifiers (`event = "..."`, error codes, backend names) so production incidents can be diagnosed from logs without leaking secrets.
- Map upstream error enums exhaustively in a single conversion function so adding a new upstream error kind fails compilation instead of silently misclassifying a timeout as a conflict or "already exists."

## 3. Transactional and Persistence Invariants

- **Persist admission before acknowledgement, and results before publication.** Record ambiguous crash/timeout outcomes explicitly (`outcome_unknown`) rather than blindly replaying side effects.
- **Read related state in one snapshot:** Separate queries for an item and its parent/revocation state can mix committed transactions. Use one bounded SQL query or transaction snapshot.
- **Do not let reconnect create replacement storage:** Only initial startup may initialize a new database schema/table. Reconnect must validate the existing schema and report storage unavailable if tables disappeared.
- **Locking missing rows in PostgreSQL:** `SELECT ... FOR UPDATE` cannot lock a row that does not exist yet. Insert a provisional row inside the transaction before taking the row lock, and roll back cleanly on failure.
- **Order-independent caches:** When concurrent readers update a short-lived cache, timestamp entries *before* starting I/O and refuse to let a slower older read overwrite a newer completed entry.

## 4. Maintain a Living `GOTCHAS.md`

Every time a non-obvious bug, upstream crate quirk, or concurrency race is fixed, record a short entry in `GOTCHAS.md` with four fields:
1. **What was observed** (concrete symptom)
2. **Root cause** (why it actually happened)
3. **Current approach** (the fix and design invariant)
4. **Prevention** (the exact test or lint that prevents regression)

Keep entries clean of real secrets, hostnames, emails, or personal data.
