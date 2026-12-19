# Dark Factory — Exposure

Team: independent-xiaoxiong (one human coordinator, three coding-agent seats).
Track: exposure (Dark Factory Hackathon, Starfield Labs × BAND).

## How to read this repository

- `FACTORY.md` — the factory: seats, design choices, costs, failure handling.
- `mandates/` — one generic mandate per seat, named after the seat.
- `room.json` — the full Band room export for the submitted run (3,684 messages via the Band Human API; 8 seat-issued test JWTs redacted, see FACTORY.md).
- `usage.json` — model/time/spend report (seats run OpenCode; token counts
  are not reported by the free-tier proxy and are not estimated).
- `stage-1/` … `stage-4/` — one complete, buildable service per completed stage.
  Each stage folder carries its own `Dockerfile`, `RUN.md` and source, and
  extends the previous stage's folder. Only completed stages are included.

The code under `stage-N/` was written by the seats in the Band room; the room
log and commit history are the evidence. The human coordinator dispatched each
stage's task once; 14 neutral infrastructure messages and mechanical
cleanup commits for stages 2-4 are disclosed in `FACTORY.md`.
