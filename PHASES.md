# Project Phases — Demo Game Server

A roadmap for building an authoritative real-time multiplayer server for 2D player
movement. The server is written in Python using only generic libraries (`asyncio`,
`socket`, `struct`, `json`, `math`, `dataclasses`, `logging`, `typing`) — no
ready-made game server or networking frameworks.

The goal is **learning**, not shipping. Each phase is small, testable, and builds
on the previous one. Write the code manually, run the validation step, then review
before moving on.

---

## How to use this document

1. Work on **one phase at a time**. Do not start the next phase until the current
   one passes its validation.
2. Keep each phase's changes small and reviewable.
3. When something behaves unexpectedly, reproduce it deterministically before
   changing code.
4. Update the **Status** column and the protocol reference at the bottom of this
   file as you go.
5. Tests are required only for deterministic logic (world, movement, codec). The
   network layer is validated manually with a test client.

---

## Locked design decisions

| Decision | Choice | Notes |
|---|---|---|
| Tick rate | **20 TPS** | Fixed timestep, `dt = 1 / 20 = 0.05 s` |
| Transport | **TCP** | Ordered/reliable; length-prefixed framing required |
| World | **Bounded plane** | `800 x 600`, coordinates clamped to `[0, W] x [0, H]` |
| Authority | **Server authoritative** | Clients send inputs; server owns positions |
| State sync | **Full snapshots, broadcast to all** | Correct and simple for small player counts |
| Input model | **Held direction** (latest input wins) | Client sends current direction; server applies it every tick |
| Serialization | **JSON first**, binary later | JSON for debuggability; `struct` as an optimization experiment |
| Concurrency | **Single-threaded asyncio** | No threads unless profiling proves otherwise |
| Persistence | **None** | Out of scope |

Other constants to agree on early:

- `SERVER_HOST = "localhost"`, `SERVER_PORT = 8000`
- `MAX_PLAYERS = 32`
- Player speed: `150` units/second
- Player name: 1–24 printable characters, trimmed
- Idle timeout: `10 s` without any message
- Max framed message size: `64 KiB` (reject anything larger)

---

## Phase overview

| Phase | Name | Status |
|---|---|---|
| 0 | Project scaffold | ✅ Complete |
| 1 | TCP framing + echo server | ✅ Complete |
| 2 | Message protocol (JSON) | 🔄 Next |
| 3 | Client sessions + JOIN/LEAVE | ⬜ Not started |
| 4 | World model (bounded 2D plane) | ⬜ Not started |
| 5 | Authoritative tick loop | ⬜ Not started |
| 6 | Server-authoritative movement | ⬜ Not started |
| 7 | State broadcast | ⬜ Not started |
| 8 | Multi-client hardening | ⬜ Not started |
| 9 | Optimization experiments | ⬜ Not started |
| 10 | Documentation + demo client | ⬜ Not started |

---

## Phase 0 — Project scaffold ✅

**Goal:** an empty but intentional project that runs.

### Tasks

- [x] Create the package layout:
  ```
  server/
    __init__.py
    __main__.py
    config.py
    net/
    protocol/
    session/
    world/
    game/
    utils/
  tests/
  README.md
  ```
- [x] `server/config.py` with `TPS`, `DT`, `WORLD_W`, `WORLD_H`, `MAX_PLAYERS`,
      `SERVER_HOST`, `SERVER_PORT`.
- [x] Logging helper in `server/utils/logging.py`.
- [x] `python -m server` runs without third-party dependencies.
- [x] `README.md` states the goal, constraints, run command, and protocol notes.

### Done when

- `python3 -m server` executes without import errors.
- No dependencies outside the standard library.
- The README explains how to run the project.

### Pitfalls

- Adding frameworks or "just one helper library" too early.
- Building directories with no purpose. Only create modules you will fill in.

---

## Phase 1 — TCP framing + echo server ✅

**Goal:** reliably exchange discrete messages over a TCP byte stream.

TCP does not preserve message boundaries. A `send()` may arrive split across
multiple reads, or several sends may arrive together. Every message therefore
needs a **length prefix**.

### Wire format (locked)

```
+----------------+------------------------+
| 4-byte length  |  length bytes payload  |
| big-endian u32 |  (UTF-8 JSON, later)   |
+----------------+------------------------+
```

### Tasks

- [x] `server/net/framing.py`:
  - [x] `encode_length_prefixed(payload: bytes) -> bytes`
  - [x] `async def read_length_prefixed(reader: StreamReader) -> bytes`
  - [x] Use `struct.pack(">I", n)` / `struct.unpack(">I", ...)`.
  - [x] Use `reader.readexactly(n)`, never `reader.read(n)` for framing.
- [x] `server/net/server.py`:
  - [x] `asyncio.start_server(...)` with one handler task per client.
  - [x] Read a frame, echo it back, repeat.
  - [x] Handle `asyncio.IncompleteReadError` / `EOFError` (peer closed).
  - [x] Handle `BrokenPipeError` / `ConnectionResetError` (write to dead peer).
  - [x] Catch unexpected exceptions with `logger.exception`.
  - [x] Close the writer in `finally` and `await writer.wait_closed()`.
- [x] Wire the server into `server/__main__.py`.
- [x] Manual test client: connect, send a framed message, read the framed echo.

### Validation

```bash
# terminal 1
python3 -m server

# terminal 2
python3 tmp/test_echo.py
# expected: Echo: b'hello'
```

### Done when

- A framed message is echoed byte-for-byte.
- Client connect/disconnect is logged.
- Closing the client does not leave the server task hanging.
- Two clients can connect at the same time and both get echoes.

### Pitfalls

- `reader.read(4)` returning fewer than 4 bytes → always use `readexactly`.
- Mixing endianness between client and server.
- Forgetting to `await writer.drain()` after writes.
- Not closing the writer on error → leaked sockets/tasks.
- External processes may probe `localhost:8000` and show up in logs as short-lived
  connections. That is not a bug in the server. Identify probes with `ss -tnp`
  while the server is running, or ignore them during development.

> Note: `asyncio.start_server()` has no `reuse_address` argument. If restarting
> the server produces `EADDRINUSE`, wait a moment or create a socket manually,
> set `SO_REUSEADDR`, bind, and pass it via `sock=...`.

---

## Phase 2 — Message protocol (JSON) 🔄 NEXT

**Goal:** replace raw bytes with typed, validated messages.

### Message envelope

Every payload is a UTF-8 JSON object with a `type` field:

```json
{ "type": "MOVE", "seq": 12, "dx": 1, "dy": 0 }
```

Start with this minimal set (add fields only when a phase needs them):

| Type | Direction | Fields | Purpose |
|---|---|---|---|
| `PING` | C→S | `type` | Liveness / round-trip test |
| `PONG` | S→C | `type` | Reply to `PING` |
| `JOIN` | C→S | `type`, `name` | Request to join |
| `JOIN_ACK` | S→C | `type`, `player_id`, `tick`, `world` | Accept; assign identity |
| `JOIN_REJECT` | S→C | `type`, `reason` | Refuse (full, invalid name) |
| `MOVE` | C→S | `type`, `seq`, `dx`, `dy` | Current held direction |
| `STATE` | S→C | `type`, `tick`, `players` | Full world snapshot |
| `LEAVE` | S→C | `type`, `player_id`, `reason` | Player left |

`MOVE` carries the **current direction**, not a one-shot impulse. `dx` and `dy`
are each in `{-1, 0, 1}`. Sending `{"dx": 0, "dy": 0}` means "stop".

### Tasks

- [ ] `server/protocol/messages.py`: message type constants (or an enum) and
      required-field definitions. Keep it declarative and boring.
- [ ] `server/protocol/codec.py`:
  - [ ] `encode_message(msg: dict) -> bytes` → compact JSON
        (`separators=(",", ":")`), UTF-8.
  - [ ] `decode_message(payload: bytes) -> dict`:
        - decode UTF-8 (catch `UnicodeDecodeError`);
        - parse JSON (catch `json.JSONDecodeError`);
        - require a JSON object with a string `type`;
        - reject unknown types;
        - validate required fields per type;
        - raise a single `ProtocolError` with a clear reason.
- [ ] Add `MAX_MESSAGE_BYTES = 64 * 1024` and enforce it in the framing layer
      *before* allocating/reading the payload. Reject oversized frames and close
      the connection.
- [ ] Add a `PING` → `PONG` handler in `server/net/server.py`.
- [ ] Keep raw echo available behind a flag only if it helps debugging; otherwise
      remove it.
- [ ] Unit tests in `tests/test_codec.py`:
  - [ ] encode → decode round-trip;
  - [ ] invalid JSON rejected;
  - [ ] missing `type` rejected;
  - [ ] unknown type rejected;
  - [ ] missing required field rejected;
  - [ ] non-object payload rejected.

### Validation

- Test client sends `{"type":"PING"}` and receives `{"type":"PONG"}`.
- Sending `not json` closes the connection with a logged protocol error, and the
  server keeps running.
- Oversized length prefix is rejected without allocating a huge buffer.
- `python3 -m unittest discover -s tests -v` passes.

### Done when

- Messages are encoded/decoded through one codec module.
- Malformed input never crashes the server or any other client.
- Unknown fields are ignored (forward compatibility); missing required fields are
  rejected.

### Pitfalls

- Trusting `len(payload)` from the client without an upper bound.
- Catching broad exceptions inside the codec so errors silently pass.
- Letting message parsing and business logic bleed into the socket handler.
- Sending `NaN`/`Infinity`: Python's `json` accepts them by default on decode,
  but they are invalid JSON and break other clients. Reject them (`parse_constant`)
  or use `allow_nan=False` on encode.
- Using `eval` or `pickle` for untrusted data. Never.

---

## Phase 3 — Client sessions + JOIN/LEAVE

**Goal:** give each connection an identity and a lifecycle.

### Tasks

- [ ] `server/session/session.py`: `@dataclass` for a client session:
  - `player_id: str`
  - `name: str`
  - `writer: StreamWriter`
  - `tick_joined: int`
  - `last_heard: float` (monotonic)
  - `last_move_seq: int`
  - `dx: int`, `dy: int` (current held direction)
  - `closing: bool`
- [ ] `server/session/registry.py`: add/get/remove sessions by `player_id`,
      iterate safely, enforce `MAX_PLAYERS`.
- [ ] Player IDs: `uuid.uuid4().hex[:8]` is fine (collision risk negligible for a
      demo). Never reuse IDs of disconnected players.
- [ ] Handle `JOIN`:
  - validate name (trim, length 1–24, printable);
  - reject when full (`JOIN_REJECT`, reason `"server_full"`);
  - create the session, register it, send `JOIN_ACK`;
  - send an immediate `STATE` so the client can render without waiting a tick;
  - log the join with id and name.
- [ ] Handle disconnect / protocol error:
  - mark the session closing, remove it from the registry;
  - remove its player from the world (Phase 4);
  - optionally broadcast `LEAVE`;
  - close the writer exactly once.
- [ ] Send helper: `async def send_message(session, msg)` that encodes and writes
      the **entire frame in a single `writer.write()` call**, then `await drain()`.
      This prevents frame interleaving between the broadcast task and the
      connection handler.
- [ ] Reject a second `JOIN` on the same connection.
- [ ] Reject `MOVE` before `JOIN`.

### Validation

- Two clients join, get different IDs, and both see themselves in `STATE`.
- A third client is rejected when `MAX_PLAYERS` is reached (temporarily lower
  `MAX_PLAYERS` to 2 for the test).
- Invalid names are rejected with a reason.
- Client disconnect removes the session and its state within one tick.

### Done when

- Sessions are the single place that owns per-client state.
- No session leaks after repeated join/disconnect cycles.
- A malformed or unexpected message from one client cannot affect another.

### Pitfalls

- Registering the session before validation succeeds.
- Forgetting to remove the session on *every* exit path (`finally`).
- Two tasks writing partial frames to the same writer concurrently.
- Treating the TCP peer address as a player identity — it changes across
  reconnects and can be shared behind NAT.

---

## Phase 4 — World model (bounded 2D plane)

**Goal:** pure game state that can be tested without any networking.

### Tasks

- [ ] `server/world/entity.py`:
  ```python
  @dataclass(slots=True)
  class Player:
      id: str
      name: str
      x: float
      y: float
      dx: int = 0
      dy: int = 0
  ```
- [ ] `server/world/world.py`:
  - [ ] `spawn(player_id, name, x, y) -> Player`
  - [ ] `despawn(player_id) -> Player | None`
  - [ ] `get(player_id) -> Player | None`
  - [ ] `players() -> Iterable[Player]` (iterate in stable order)
  - [ ] `snapshot() -> list[dict]` with only wire-safe fields
        (`id`, `name`, `x`, `y`), sorted by `id`.
  - [ ] bounds constants and `clamp_position(x, y) -> tuple[float, float]`.
- [ ] Spawn positions: center of the world, or slightly randomized within a safe
      margin. If randomized, seed the RNG for reproducible tests.
- [ ] Keep bounds enforcement in the world/simulation layer, not in the codec.
- [ ] No collision, no physics engine, no spatial index yet.
- [ ] Unit tests:
  - [ ] spawn/despawn/get;
  - [ ] snapshot contains no internal fields;
  - [ ] clamping at every edge and corner.

### Done when

- The world can be created, mutated, and snapshotted in a unit test with no
  sockets involved.
- Positions can never be outside `[0, WORLD_W] x [0, WORLD_H]`.

### Pitfalls

- Mixing JSON/dicts into the live game state. Keep wire conversion at the edge.
- Iterating a dict while modifying it.
- Letting entity positions become `NaN`/`inf` (reject non-finite input early).

---

## Phase 5 — Authoritative tick loop

**Goal:** a fixed-timestep heartbeat that owns simulation and broadcasting.

### Tasks

- [ ] `server/game/loop.py`: a `GameLoop` class owning:
  - the `World`;
  - the `SessionRegistry`;
  - a tick counter (`int`, starts at 0);
  - a `running` flag;
  - the asyncio task handle.
- [ ] `async def run()`:
  ```
  next_tick = loop.time()
  while running:
      now = loop.time()
      if now < next_tick:
          await asyncio.sleep(next_tick - now)
          continue

      dt = DT                      # fixed, never measured
      apply_inputs()
      simulate(dt)
      broadcast_state()
      tick += 1
      next_tick += DT

      if loop.time() - next_tick > 5 * DT:
          log warning: loop is falling behind; resync next_tick = loop.time()
  ```
- [ ] Use `asyncio.get_running_loop().time()` (monotonic). Never use
      `time.time()` for scheduling.
- [ ] Never call `time.sleep()` inside async code.
- [ ] Input handoff: client handler updates the session's current `dx/dy`
      (`last_move_seq` guards stale updates); the tick reads sessions and applies
      the held direction. The tick does not wait for input packets.
- [ ] Start the loop when the server starts; stop it cleanly on shutdown.
- [ ] Log a warning when simulation takes longer than `DT` (measure the tick
      duration, not wall-clock drift).
- [ ] Keep `simulate()` pure: given the same world + inputs + `dt`, the result is
      identical. No randomness, no wall clock, no I/O.

### Validation

- With one client connected and idle, `STATE.tick` increases by 1 every ~50 ms.
- Over 10 seconds, roughly 200 ticks occur (allow a small margin).
- Temporarily add a `time.sleep(0.2)` inside `simulate()` (not `asyncio.sleep`)
  to observe the "falling behind" warning, then remove it.
- Without clients, the server still ticks and logs no errors.

### Done when

- Simulation rate is independent of network traffic.
- The loop survives a slow client and does not drift unboundedly.
- Tick count is the authoritative clock for the simulation.

### Pitfalls

- `next_tick = now + DT` (accumulates drift) instead of `next_tick += DT`.
- Variable `dt` from wall clock → non-deterministic, hard-to-debug movement.
- `await`-ing slow I/O (broadcasts) inside the simulation step.
- Busy-looping with `sleep(0)`.
- Blocking calls (`time.sleep`, file I/O, CPU-heavy work) in the event loop.

---

## Phase 6 — Server-authoritative movement

**Goal:** real-time movement driven by client input, validated and clamped by the
server.

### Tasks

- [ ] Constant `PLAYER_SPEED = 150.0` (units/second) in `server/config.py`.
- [ ] In `simulate(dt)` for each player:
  - [ ] read the held `dx/dy`;
  - [ ] normalize diagonals so diagonal speed equals axis speed:
        `length = math.hypot(dx, dy)`; if `length > 0`, divide by it;
  - [ ] `x += dx * PLAYER_SPEED * dt`, same for `y`;
  - [ ] clamp to world bounds;
  - [ ] reject non-finite coordinates.
- [ ] Validate `MOVE` on receipt:
  - [ ] `dx` and `dy` are integers in `{-1, 0, 1}`;
  - [ ] `seq` is a non-negative integer, strictly increasing per session
        (ignore stale/duplicate updates);
  - [ ] reject the message (or close the connection after repeated abuse) if
        invalid — never coerce silently.
- [ ] Decide and document edge behavior: position is clamped exactly to the
      boundary; the player can continue sliding along it.
- [ ] Unit tests:
  - [ ] moving one axis for exactly 1 second travels `PLAYER_SPEED` units;
  - [ ] diagonal travel over 1 second is also `PLAYER_SPEED` units (within
        floating-point tolerance);
  - [ ] holding a direction into a wall never leaves bounds;
  - [ ] invalid `dx/dy` is rejected.

### Validation

- Client sends `{"type":"MOVE","seq":1,"dx":1,"dy":0}` and stops sending.
  The player moves right at ~150 units/s and stops at the right wall.
- Sending `{"dx":0,"dy":0}` stops the player on the next tick.
- A client cannot teleport by sending large or fractional values.

### Done when

- The client never sends positions, only direction.
- Movement is smooth at 20 TPS and independent of message frequency.
- Bounds hold under every input sequence tested.

### Pitfalls

- Moving per received packet instead of per tick → speed depends on packet rate.
- Forgetting diagonal normalization → diagonal movement is ~41% faster.
- Applying input before validating it.
- Accumulating float error by clamping with `>` instead of `min/max`.
- Treating `bool` as an int (`isinstance(True, int)` is `True` in Python). Validate
  with `type(v) is int` or an explicit `isinstance(v, bool)` rejection.

---

## Phase 7 — State broadcast

**Goal:** every client receives a consistent view of the world every tick.

### Tasks

- [ ] `server/game/snapshot.py` (or a method on `GameLoop`):
      build a `STATE` message:
  ```json
  {
    "type": "STATE",
    "tick": 1234,
    "players": [
      {"id": "a1b2c3d4", "name": "alice", "x": 412.5, "y": 300.0}
    ]
  }
  ```
- [ ] Broadcast after each simulation step, once per tick.
- [ ] Send `STATE` immediately after `JOIN_ACK` (the client should not wait up to
      50 ms to render).
- [ ] Sort players by `id` for a stable, diff-friendly order.
- [ ] Round positions to 2 decimal places to reduce payload size (document it).
- [ ] On send failure, mark the session closing and remove it after the loop; do
      not let one broken socket abort the broadcast to others.
- [ ] Never serialize internal/session fields.
- [ ] Log per-tick payload size at DEBUG level; useful baseline before Phase 9.
- [ ] Keep broadcast sequential initially. Revisit concurrency only in Phase 8.

### Validation

- With two clients, both see both players moving.
- A late joiner's first `STATE` includes all existing players.
- Killing one client does not stop updates to the other.
- `STATE.tick` increases exactly once per snapshot.
- Payload size for N players is recorded in the log.

### Done when

- All connected clients converge to the same positions, given the same tick.
- A joining client renders the world immediately.
- A broken connection cannot stall the tick loop.

### Pitfalls

- Sending state before simulation within the same tick (clients see stale data).
- Building JSON inside the simulation; keep serialization at the network edge.
- Awaiting slow writes serially while the loop falls behind (acceptable at this
  scale, but note it and fix in Phase 8).
- Sending floats with excessive precision (bandwidth waste).
- Including password/session data or internal attributes in snapshots.

---

## Phase 8 — Multi-client hardening

**Goal:** behave correctly under load, disconnects, and misbehaving clients.

### Tasks

- [ ] **Idle timeout**: disconnect a client that sends nothing for `10 s`.
      Update `last_heard` on every valid message, including `MOVE` and `PING`.
- [ ] **Protocol errors**: count per-session errors; close after 3 violations
      (malformed JSON, unknown type, invalid fields).
- [ ] **Slow clients / backpressure**: introduce a bounded per-session outbound
      queue and a dedicated writer task, so the tick loop never blocks on
      `drain()`. If the queue is full, disconnect the client (a real-time client
      that cannot keep up is better dropped than allowed to lag the server).
- [ ] **Concurrent writes**: with a writer task, all writes to one socket happen
      in one place. Confirm no other task calls `writer.write()` directly.
- [ ] **Graceful shutdown** on `SIGINT`/`SIGTERM`:
  - stop accepting connections;
  - stop the tick loop;
  - send `LEAVE` (best effort);
  - close all writers;
  - cancel remaining tasks and await them with `return_exceptions=True`.
- [ ] **Structured logging**: connections, joins, leaves, errors, tick overruns.
      Avoid logging every `MOVE` in normal operation.
- [ ] **Metrics to log periodically** (every few seconds):
      tick count, players online, average tick duration, max tick duration,
      bytes sent per second.
- [ ] **Stress script** in `scripts/`:
  - spawn N bots (start with 10, then 30);
  - each joins and moves on a fixed pattern;
  - randomly disconnect and reconnect;
  - run for 60 s with no server crash and no memory/session growth.
- [ ] **Fuzz-ish checks**: random bytes, huge length prefix, partial frames,
      JSON arrays instead of objects, `NaN`, duplicate `JOIN`, `MOVE` before
      `JOIN`, 0-byte payloads.
- [ ] Unit/integration tests where practical:
  - [ ] session registry add/remove under repeated cycles;
  - [ ] timeout logic with a fake clock;
  - [ ] world state remains valid after mixed connect/disconnect.

### Validation

- 30 bots for 60 s: tick rate stays ~20 TPS, no unhandled exceptions.
- Bots that stop reading do not slow down the tick loop.
- `Ctrl+C` shuts down within ~1 s and closes all sockets.
- After the run, the registry is empty and the process exits cleanly.
- No `Task was destroyed but it is pending` warnings.

### Done when

- The server is stable under abuse and disconnects.
- One client cannot degrade the experience of others.
- Shutdown is clean and repeatable.

### Pitfalls

- Unbounded outbound queues → memory growth under a slow client.
- Cancelling tasks without awaiting them → warnings and leaked resources.
- Logging inside the hot loop → log spam and latency.
- Unbounded per-session error counts, or closing on the first trivial error with
  no diagnostic log.
- Relying on `writer.is_closing()` as a liveness check; it is not.

---

## Phase 9 — Optimization experiments

**Goal:** understand the tradeoffs by measuring, not by guessing.

Each item is an independent experiment. Do them in order of interest, keep the
previous version working, and record the measured result (payload bytes, CPU,
complexity) in a short note.

### 9a. Binary serialization with `struct`

- Define a fixed binary layout for `STATE` and `MOVE`.
- Pack the header (`type`, `tick`, count) and fixed-size player records.
- Compare bytes/message and encode/decode time against JSON.
- Document the layout precisely; binary protocols need versioning discipline.

### 9b. Delta snapshots

- Track the last tick each client acknowledged/received.
- Send spawns, despawns, and changed fields instead of the full world.
- Requires a baseline full snapshot on join and a reliable ordering model (TCP
  gives you ordering, which simplifies this).
- Compare bandwidth for 2, 10, and 30 players.

### 9c. Area-of-interest (grid)

- Bucket players into grid cells (cell size ≥ typical view radius).
- Broadcast only entities in the client's cell plus neighbors.
- Measure CPU cost of bucketing vs bandwidth saved. Not worth it at 32 players;
  learn why and when it becomes necessary.

### 9d. UDP experiment

- Build a parallel transport path with UDP:
  - sequence numbers and a small jitter buffer;
  - reliability only for critical messages (join/leave), not state;
  - drop stale snapshots instead of queueing them.
- Compare behavior under simulated packet loss and latency (`tc netem` or a
  local proxy). Do not replace TCP until the comparison is understood.

### 9e. Client prediction and reconciliation (stretch)

- Client predicts its own movement locally from the same input + `dt`.
- Server keeps an input history per player and acknowledges the last processed
  `seq` in `STATE`.
- Client replays unacknowledged inputs and corrects its position.
- Requires tick/sequence discipline and careful handling of clock differences.
- This is the most valuable "modern game server" concept in the list; keep it
  last so the authoritative baseline is solid first.

### Done when

- At least two experiments (9a and one of 9b/9d) are implemented and measured.
- The README or a `NOTES.md` records the measured tradeoffs and what you learned.

---

## Phase 10 — Documentation + demo client

**Goal:** make the project understandable and demonstrable.

### Tasks

- [ ] `docs/protocol.md`: framing, every message with fields and examples,
      versioning notes, and the error/close policy.
- [ ] `docs/architecture.md`: module responsibilities, the tick loop diagram,
      threading/concurrency model, and state ownership.
- [ ] `NOTES.md`: lessons learned, bugs found, benchmark results, and open
      questions.
- [ ] Minimal interactive client (stdlib only):
  - [ ] terminal/curses client, or a simple Tkinter window;
  - [ ] arrow keys/WASD send held direction, release sends `0,0`;
  - [ ] renders positions from `STATE`;
  - [ ] reconnects on disconnect.
- [ ] Move the throwaway test client from `tmp/` to `scripts/` (or delete it).
- [ ] Update `README.md`: how to run the server, the bot script, and the client;
      what the demo shows.
- [ ] Final pass: remove dead code, ensure `python3 -m unittest discover -s tests`
      passes, confirm no third-party imports.
- [ ] Tag a final state in git (if the repo is under version control).

### Done when

- A new reader can run and understand the project from the docs alone.
- The demo client demonstrates real-time movement with two or more players.
- The protocol doc matches the code exactly.

---

## Engineering rules (apply in every phase)

1. **Server is authoritative.** Clients send intent (direction), never truth
   (positions).
2. **Framing is mandatory.** No message boundary assumptions, ever.
3. **Validate at the edge.** Network input is untrusted: types, ranges, sizes,
   finiteness.
4. **Fixed timestep.** Simulation uses `DT`, not measured wall time.
5. **No blocking calls** in the event loop.
6. **One owner per piece of state.** Sessions own connections; the world owns
   entities; the loop owns ticks.
7. **Clean lifecycle.** Every connection has exactly one close path; every task
   is awaited.
8. **Measure before optimizing.** Record baseline numbers in Phase 7/8 before
   Phase 9.
9. **Small steps.** One phase, one validation, one review.
10. **Document decisions** (especially protocol and timing) as you make them.

---

## Appendix A — Tick loop sketch

```
start
  tick = 0
  next_tick = now()
  while running:
      if now() < next_tick:
          sleep(next_tick - now())
          continue

      dt = DT
      for each session: apply held direction to its player
      clamp / simulate(dt)
      snapshot = world.snapshot()
      send STATE(snapshot, tick) to all sessions
      tick += 1
      next_tick += DT

      if now() - next_tick > 5 * DT:
          warn "loop behind"
          next_tick = now()
```

Key properties:

- simulation frequency is independent of packet arrival;
- input is state, not a queue of impulses;
- the server never waits for any client;
- `tick` is the canonical simulation clock.

---

## Appendix B — Protocol reference (living document)

Update this table whenever a message changes.

### Framing

```
4-byte big-endian unsigned length N, followed by N bytes of UTF-8 JSON.
N <= 65536.
```

### Messages

| Type | Direction | Fields | Notes |
|---|---|---|---|
| `PING` | C→S | `type` | Any time after connect |
| `PONG` | S→C | `type` | Reply |
| `JOIN` | C→S | `type`, `name` | Once per connection |
| `JOIN_ACK` | S→C | `type`, `player_id`, `tick`, `world` | `world = {"w":800,"h":600}` |
| `JOIN_REJECT` | S→C | `type`, `reason` | Then server closes |
| `MOVE` | C→S | `type`, `seq`, `dx`, `dy` | Held direction, `dx/dy ∈ {-1,0,1}` |
| `STATE` | S→C | `type`, `tick`, `players` | Full snapshot |
| `LEAVE` | S→C | `type`, `player_id`, `reason` | Player removed |

### Errors and closing

| Situation | Server behavior |
|---|---|
| Invalid JSON / unknown type / missing field | log, count strike, close after 3 |
| Oversized frame | log, close immediately |
| `MOVE` before `JOIN` | log, close |
| Duplicate `JOIN` | log, close |
| No messages for 10 s | close, reason `timeout` |
| Client disconnects | remove session and entity, no error |

---

## Appendix C — Debugging checklist

- Server won't bind: another process owns the port (`ss -ltnp | grep 8000`).
- Client hangs: check framing on both sides; use `readexactly`.
- Positions jump: input applied per packet, or variable `dt`.
- Players drift: `next_tick = now + DT` instead of `+= DT`.
- One client freezes others: blocking write/queue; add the outbound queue.
- Session leak: missing removal in `finally`; inspect the registry size.
- Tick overruns: log simulation duration, reduce per-tick work.
- Unexpected connections in logs: external port probes; verify with `ss -tnp`.
- Frame interleaving/garbage: more than one task writing partial frames to the
  same socket.
- Tests: `python3 -m unittest discover -s tests -v`.
