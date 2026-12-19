# The factory

Three coding-agent seats in Band Desktop, coordinated through one room.
The human dispatches each stage's task once; after that the band works
hands-off until the coordinator seat posts the stage's final report.

## Seats

| Seat | Owns |
|---|---|
| `df-seat-builder` | Turning the handed specification into working code; commits with evidence |
| `df-seat-reviewer` | Independent checks against the specification; accept/reject verdicts with reproducible evidence |
| `df-seat-integrator` | Lead/coordinator: dispatching handoffs with the complete task, assembling verified pieces, docs, final report |

Each seat's generic mandate is in `mandates/`, named after the seat.
Harness: OpenCode for all three seats. Model: `localproxy/glm-4.7-flash`,
served by a local OpenAI-compatible proxy that fails over across free-tier
API providers (OpenRouter first, then Z.AI; keys held outside this
repository). Seats may share a harness and model; what differs is the mandate.

## How a stage runs

1. The human pastes the stage task and the complete spec into the room once,
   addressed to the lead seat. That dispatch is the only human input.
2. The lead adds every seat to the room before the first handoff, then
   delegates by `@handle`, pasting the complete task and spec into each
   handoff (never a pointer to another message).
3. The builder implements in `stage-N/`, runs the code, commits, and posts
   the full committed revision with run instructions and verification output.
4. The reviewer checks out that exact revision, runs it independently
   against the specification (edge cases and error paths included), and
   posts an accept or reject verdict with evidence. Rejections name the
   failing input and output; fixes come back through the room.
5. The integrator assembles only reviewer-accepted revisions, runs the
   result end to end following only the written instructions, and posts
   the stage's final report with the committed revision.
6. Only when a stage folder is final does the next stage's spec enter the
   room. The band copies the folder forward and extends the copy; earlier
   folders do not change afterwards.

## Design choices and what they cost

- **One room, one repository, all stages.** The room log is the evidence
  that the code came from the band; splitting rooms would fragment it.
  Cost: a long room, and delivery time counts any pause inside it.
- **Generic mandates, spec in the room.** Mandates describe how a seat
  works, never what the track needs, so another team could point this
  factory at a different problem. Cost: every handoff must carry the
  complete task, which makes handoffs long.
- **Free-tier models behind a failover proxy.** Zero model spend; the
  proxy retries rate-limited providers and fails over so a single
  provider's limit does not stall a seat. Cost: slower turns, variable
  model quality, and occasional long waits — measured below.
- **Standard-library-first services.** Each stage service prefers the
  language standard library and already-available dependencies, with a
  minimal `Dockerfile`, so a clean container build has few moving parts.
  Cost: more hand-written plumbing than a framework would need.
- **Evidence or it didn't happen.** Every handoff claim must cite a
  command that was run, its output, a file path, or a committed revision.
  Cost: more messages and more seat turns per stage.

## How the factory catches bad work

- The reviewer never trusts the builder's summary: it checks out the
  named revision and runs it itself, requirement by requirement.
- Run instructions are followed literally, as a stranger would; if they
  fail, that is a defect and the work is rejected.
- The integrator only accepts revisions the reviewer accepted with
  evidence; missing evidence sends the work back by `@handle`.
- A rejection must carry a reproducible failing case. The builder fixes
  the named defects, re-runs, and hands back with evidence of the fix.

## What we tried that failed

- Practice (toy) run first, in a separate room and repository, before
  the submitted run. It exposed provider rate limits (frequent HTTP 429
  from one free provider) and a second provider whose responses stalled
  for a full minute before failing over. The proxy order was changed to
  put the fastest provider first and drop the stalling one; a one-hop
  latency test after the change answered in about 2 seconds.
- Details and measured numbers are filled in as the submitted run
  progresses; see "Measured time and spend".

## Measured time and spend

- Model spend: $0 (free-tier APIs only).
- Seats run OpenCode, which `harness usage` does not read; model, time
  and spend are reported here instead.
- Stage timings and turn counts: recorded per stage as each stage's
  final report lands (see commit history and room log timestamps).

## Standing the factory up

1. Install Band Desktop and create three seats named as in `mandates/`,
   each with its mandate file as its standing instructions.
2. Point each seat's harness at a model provider (any OpenAI-compatible
   endpoint works; we used a local failover proxy over free-tier APIs).
3. Create one room, add all three seats, and dispatch the first stage's
   task and complete spec to the lead seat. Then leave the band alone.
