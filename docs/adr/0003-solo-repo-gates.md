# ADR 0003 — Which gates a solo, local-only project actually gets

Date: 2026-08-05
Status: accepted

## Context

The dev playbook this project follows assumes a team and a production environment. This
project has neither: one developer, one laptop, nothing deployed. Adopting every gate
wholesale would produce ceremony that protects nothing; adopting none would leave real
regressions to find by hand.

The distinction that matters is whether a gate catches something a single developer
actually gets wrong.

## Decision

### Adopted

- **Layered tests.** `tests/unit` (no network, no ffmpeg, no sleeping, ~1s) and
  `tests/integration` (real YouTube, opt-in twice: `network` marker plus
  `YMDL_NETWORK_TESTS=1`). The split is the load-bearing part — see below.
- **Pre-push hook** running `make check`, mirroring the cheap CI jobs exactly.
- **CI** with four parallel jobs, frozen lockfile installs, caching, cancel-in-progress.
- **Protected `main`:** no direct pushes, PR required, linear history, no force-push.
- **Dependency-injection seams** with in-memory fakes for all three external boundaries.
- **Injected clock and sleep**, so no test depends on wall-clock timing.
- **ADRs**, because the Opus decision in particular looks wrong to anyone who has not
  thought it through, and would otherwise get "fixed" into an MP3 converter.
- **`make doctor`**, which is this project's real observability: nearly every failure here
  is environmental, not logical.
- **Secrets ignored and absent.** A cookies export is a session credential;
  `cookies.txt` is gitignored and `--cookies-from-browser` avoids writing one at all.

### Deliberately not adopted

- **Required approving reviews.** There is no second reviewer. Protection is set to zero
  required approvals, so PRs are still required and CI still gates, but the author can
  merge their own green work. `enforce_admins` is off for the same reason — otherwise the
  only developer would be locked out of their own repository.
- **Gated deploy shipping a validated SHA.** Nothing is deployed. The artefact is audio
  files on a laptop.
- **A published docs site.** README plus these ADRs is the right size. A Zensical site
  with a PR build-check would be more infrastructure than content.
- **Testcontainers for integration deps.** SQLite is a file. There is no service to
  provision, and `tmp_path` already gives per-test isolation.
- **Worktree pooling.** One developer, one branch at a time.

## Why the test split is the important part

`tests/integration` can go red for reasons that have nothing to do with this code: YouTube
changing an extractor, a throttled connection, a video going private. If those tests gated
a push, the gate would start producing failures with no bug behind them, `--no-verify`
would become habit, and the gate would then be protecting nothing at all.

So the fast layer is the gate, and it is kept genuinely fast and genuinely hermetic. The
network layer is a tool you reach for deliberately — most importantly to verify the
no-transcode guarantee in ADR 0001, which nothing else can check.

## Revisit if

A second person joins (turn on required reviews), or a hosted component appears (add a
gated deploy).
