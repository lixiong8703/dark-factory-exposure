# Dark Factory — Exposure

Team: independent-xiaoxiong (one human coordinator, three coding-agent seats).
Track: exposure (Dark Factory Hackathon, Starfield Labs × BAND).

## How to read this repository

- `FACTORY.md` — the factory: seats, design choices, costs, failure handling.
- `mandates/` — one generic mandate per seat, named after the seat.
- `room.json` — the full Band room download for the submitted run (added at the end).
- `usage.json` — model usage report (added at the end; seats run OpenCode, so
  model/time/spend are also reported in `FACTORY.md`).
- `stage-1/` … `stage-4/` — one complete, buildable service per completed stage.
  Each stage folder carries its own `Dockerfile`, `RUN.md` and source, and
  extends the previous stage's folder. Only completed stages are included.

The code under `stage-N/` was written by the seats in the Band room; the room
log and commit history are the evidence. The human coordinator dispatched each
stage's task once and did not steer the run.
