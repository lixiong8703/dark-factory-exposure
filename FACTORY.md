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
API providers (final order Z.AI, then NVIDIA, then OpenRouter; keys held
outside this repository). What actually served the seats changed during
the run; see the disclosure section below. Seats may share a harness and model; what differs is the mandate.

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
- The submitted run then hit the same class of problems at larger scale;
  see the disclosure section below for the full account.

## Measured time and spend

- Model spend: $0 (free-tier APIs only).
- Seats run OpenCode, which `harness usage` does not read; model, time
  and spend are reported here instead.
- Submitted run wall clock: first dispatch 2026-12-19 07:00 UTC, last
  room message 20:08 UTC (about 13.1 hours for four stages, including
  outage and restart time). Dispatches: stage 1 07:00, stage 2 12:33,
  stage 3 17:07, stage 4 18:36 UTC.
- Room volume: 3,684 messages (108 text, 788 task, 1,392 tool calls,
  1,391 tool results, 5 other). Per seat tool calls: integrator 572,
  builder 445, reviewer 375.
- Token counts are not available: OpenCode seats behind a free-tier
  proxy do not report usage to us, and we do not invent numbers.
  `usage.json` records model, time and the $0 spend.

## Disclosure: what actually happened in the submitted run

We report the run as it happened, including the parts that cost us points.
Everything below is verifiable in `room.json` (3,684 messages exported via
the Band Human API; 8 test JWTs issued by the seats' own stage service
during auth tests were replaced with `[REDACTED-TEST-JWT]`, and credential
pattern scans for API keys, GitHub/AWS tokens, bearer tokens, private keys
and URL passwords found nothing else).

### Human input after dispatch

The design is one dispatch per stage, then hands-off. The room shows
18 human text messages: the 4 stage dispatches, plus **14 additional
neutral infrastructure messages** (restart notifications, a notice about
an invalid progress-tool loop, and "continue as dispatched" prompts after
reconnects). None contained design decisions, accept/reject judgements or
specification content. Two further infrastructure messages failed to send
during a Band outage (HTTP 500) and never reached the room. We disclose
the 14 delivered messages because hands-off was the design intent and the
room log shows them.

### Infrastructure failures

- **Six full service restarts** on 2026-12-19 (08:17, 10:16, 12:12, 14:20,
  16:04 and 18:03 UTC). Each took down the local stack (model proxy,
  bridge, seat runtime); seats reconnected but in-flight turns were lost.
  A one-command restore script was written mid-run and used afterwards.
- **Band service errors**: from 13:49 UTC the Band service returned
  502/503 responses for about 40 minutes and seats sat in "Reconnecting".
- **Seat tool loops**: builder and integrator each fell into repeated
  invalid progress-tool / working-directory loops and had to be
  interrupted via the seat runtime. The reviewer also spent time confused
  about its working directory during the stage-1 re-review, and its
  stage-2 verification ran about an hour without a verdict before being
  interrupted.

### Model proxy: mapping and failover, as it really ran

- Initial order (OpenRouter first, then Z.AI) did not survive contact:
  OpenRouter's free daily limit was exhausted (HTTP 429), Z.AI
  `glm-4.7-flash` returned frequent 1305 overload 429s, and an NVIDIA
  Kimi endpoint timed out at 60 s.
- Order became **Z.AI -> NVIDIA -> OpenRouter**. Requests for
  `glm-4.7-flash` were **mapped to `glm-4.5-flash`** (measured ~10 s
  responses). The proxy serialises requests behind one lock (Z.AI
  concurrency limit 1), backs off 5/15/30 s on Z.AI 429s, and caps
  `max_tokens` at 4096.
- NVIDIA defaults churned: `llama-3.3-70b` reached end-of-life (HTTP 410)
  and was replaced by `nemotron-3-ultra-550b-a55b` (first chunk measured
  4.9-11.6 s), later degraded; `llama-3.1-70b` also returned EOL 410.
  Twice (16:23-16:30 and 16:49-16:56 UTC) all three providers were down
  at once. Model spend remained **$0** throughout; the cost was time.

### Where our own process fell short

- **Summary handoff (stage 1).** The integrator's first handoff to the
  builder was a summary of the spec, not the complete task text our design
  requires in every handoff. The builder could read the original dispatch
  in the room, but the handoff itself did not meet our own standard.
- **Missing reviewer verdict (stage 1).** The reviewer completed an
  independent check (its own API tests passed: health, login, teams,
  deployments, export) and opened a fix task the builder worked on. The
  follow-up re-review of the authentication system never produced a
  verdict in the room; the 12:12 UTC restart interrupted it, and the
  integrator then integrated stage 1 itself. Stage 1 was integrated
  **without a recorded reviewer accept verdict on the final revision**.
- **Coordinator cleanup commits (stages 2-4).** Seat-produced code was
  verified runnable, but finalisation repeatedly stalled on folder
  hygiene: virtual environments, database files, logs and test files left
  in the stage folders, plus integrator loops. The human coordinator
  performed mechanical cleanup only (deleting venv/db/log/test/cache
  artifacts, no code changes), re-verified each stage in a clean venv
  (`/health`, `/_test/export`, `/dashboard` all 200), and committed
  stages 2, 3 and 4 (commits 939052b, 463a8a2, b7fccbb). The code is the
  seats'; the cleanup and those three commits are the coordinator's, and
  the commit messages say so.
- **Nested working copies.** Builder work happened in per-seat nested
  repositories containing virtual environments, databases and caches;
  integration excluded `.git/`, `venv/`, `*.db` and `__pycache__/`
  explicitly. The submitted folders contain only the cleaned result.

### Verification limits

Docker could not be run on the coordinator's machine (sandbox blocked
container namespaces), so every stage was verified by an equivalent local
route: a fresh Python virtual environment, `pip install` from the stage's
`requirements.txt`, then live HTTP checks (stage 1: `/health` and
`/_test/export` 200; stages 2-4: `/health`, `/_test/export` and
`/dashboard` 200). Each stage folder's `Dockerfile` is therefore
**present but not build-verified by us**; the venv route is the
verification we can stand behind.

## Standing the factory up

1. Install Band Desktop and create three seats named as in `mandates/`,
   each with its mandate file as its standing instructions.
2. Point each seat's harness at a model provider (any OpenAI-compatible
   endpoint works; we used a local failover proxy over free-tier APIs).
3. Create one room, add all three seats, and dispatch the first stage's
   task and complete spec to the lead seat. Then leave the band alone.
