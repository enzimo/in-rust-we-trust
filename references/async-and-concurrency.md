# Async, Concurrency, I/O, and Process Supervision

Common production failure modes in async Rust services—and the patterns that prevent them.

## 1. Spawned Tasks Do Not Start in Spawn Order

On a multi-threaded Tokio runtime, calling `tokio::spawn` in a loop does not guarantee the spawned tasks begin executing in arrival order (the LIFO slot and work-stealing scheduler reorder them). Taking a fair lock *inside* each spawned task orders by first poll, not by arrival.

**Pattern:** If requests must execute sequentially in arrival order, establish the order in the single reader task *before* spawning—for example, chain a `tokio::sync::oneshot` from the previous request to the next, and treat a dropped sender as completion so panics or cancellations never stall the queue. Test this with a busy worker task competing on a multi-threaded runtime so reordering is actually triggered.

## 2. Client `flush()` Does Not Prove Server Processing

In many async network clients (including `async-nats`), `subscribe`, `unsubscribe`, and `publish` enqueue commands for a background writer task, and `flush()` resolves as soon as bytes are written to the local socket—not after the server has processed them.
- **Do not** assume another connection can immediately observe a subscription or unsubscription after `flush()`. Prove server processing with a round-trip request/reply on the same connection when ordering across connections matters.
- **Always bound shutdown flushes** with `tokio::time::timeout` so an unreachable server or infinite reconnect loop cannot hang graceful shutdown indefinitely.

## 3. Blocking Storage & Cancellation Safety

- Never hold a `std::sync::MutexGuard` across `.await` (`clippy::await_holding_lock` catches this).
- Never call blocking filesystem (`std::fs`) or blocking database drivers directly on Tokio worker threads; use `tokio::fs` or `tokio::task::spawn_blocking`.
- **When cancelling an async waiter around blocking DB work:** cancelling a future does not stop a running blocking operation on another thread, and reusing a connection prematurely corrupts state. Prefer a dedicated OS thread that owns the database connection and transactions, fed by a bounded `mpsc` channel. Before running each queued command, check `command.reply.is_closed()` to skip already-cancelled waiters while letting active work finish cleanly on the same owner thread.

## 4. Bounded Stream and Frame Reading

Calling `BufRead::read_until` or `AsyncBufReadExt::read_line` on an untrusted stream without a byte cap lets a peer send endless bytes without a newline and exhaust memory.

**Pattern:** Read through `tokio::io::AsyncReadExt::take(remaining_limit + 1)` into a reusable partial buffer preserved across `tokio::select!` cancellations. Distinguish clean EOF (`Ok(None)`) from an empty line (`Ok(Some(Vec::new()))`), and fail immediately as soon as the buffer exceeds the limit—even before a newline arrives.

## 5. Supervising Child Processes Cleanly

- **A command finishes when both the process exits and stdout/stderr pipes close** (or when cancelled/timed out). Killing a process group on direct-child exit alone breaks commands that intentionally spawn background helpers; waiting only on pipes without checking direct-child exit hangs if a grandchild inherits stdout.
- **Follow the entire process group** through grace period and `SIGKILL` escalation on cancellation, protocol error, or lost caller.
- **Release concurrency permits only after cleanup succeeds.** If process cleanup fails, stop admitting replacement work rather than leaking capacity or spawning duplicate workers.
- **Read process metadata before reaping** (for example, recording PID/start ticks before `wait()` reaps the child) so short-lived processes never race against inspection.
