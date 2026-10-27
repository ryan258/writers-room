# state.md - Session and Persistence Rules

## 1. Web Session State
- **Rule:** The web server keeps in-process session records keyed by session ID in `web/app.py`.
- **Constraint:** Session records and `app.state.loop` are process-local. Active threads do not survive restarts, but saved session state is recovered from atomic checkpoints upon startup as inactive sessions.

## 2. Runtime Ownership
- **Rule:** `web/app.py` owns websocket connections and session lifecycle. `lib/session.py` owns conversation history, scoring, and transcript assembly.
- **Constraint:** Route handlers should coordinate the session, not implement story logic themselves.

## 3. Persistent Outputs
- **Rule:** Durable state is file-based.
- **Constraint:** Custom agents are stored in `agents/`, transcripts in `transcripts/`, recovery checkpoints in `transcripts/.checkpoints/`, and one-off historical notes belong in `docs/archive/`.

## 4. Mutation Locality
- **Rule:** Each module owns one slice of mutable state.
- **Constraint:** `lib/story_state.py` mutates story progression, `lib/session.py` mutates session transcripts and scores, `lib/checkpoints.py` validates and writes atomic recovery state, and `web/app.py` mutates connection/session metadata.

## 5. Restart Semantics
- **Rule:** In-memory execution state is disposable; accepted contributions are durably checkpointed.
- **Constraint:** Checkpoints in `transcripts/.checkpoints/` preserve completed turns, scores, and story state without credentials. On restart, sessions are discovered as inactive; continuation is explicit and starts a new round without replaying interrupted provider requests.
