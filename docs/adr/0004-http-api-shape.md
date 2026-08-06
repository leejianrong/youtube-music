# ADR 0004 — Shape of the HTTP API

Date: 2026-08-06
Status: accepted

## Context

The table needs a server. The question is how much of one, and how the CLI and the web
front end avoid becoming two programs that drift apart.

## Decisions

### The API is a translation layer, nothing more

Every endpoint turns a request into one `Library` call and turns the result back into
JSON. No endpoint decides anything: deduplication, status transitions, retry policy,
filename collisions and self-healing all stay in `library.py`.

This is what keeps `ymdl sync` and the web UI genuinely equivalent rather than two
implementations that agree by coincidence until they don't. It also means the API needed
almost no new tests for behaviour — the behaviour was already covered against the fakes.

### `get_library` is the seam

One FastAPI dependency yields a fully-wired `Library`. Tests override that single
dependency and get an in-memory database with fake adapters, so the entire API runs
in-process through `TestClient` with no server, no port, no network and no ffmpeg. All
of `tests/unit/test_api.py` therefore belongs in the fast layer.

Expensive construction — the database engine, the yt-dlp and ytmusicapi clients — happens
once in the app lifespan, not per request, because building the YouTube Music client is
slow enough to notice on every keystroke in a search box.

### Loopback by default, and no CORS

`ymdl serve` binds `127.0.0.1`. There is no authentication anywhere in this program, so
binding `0.0.0.0` would hand anyone on the network the ability to read the library and
delete files. `--host` can override it and prints a warning when it does.

CORS is off unless `--dev` is passed. In normal use the frontend is served by this same
app from the same origin, so cross-origin access buys nothing and only widens what a
malicious page in another tab can reach. `--dev` allows the Vite dev server's origin
during frontend work.

### No pagination, no server-side sorting, no server-side search

`GET /api/tracks` returns every row. A personal music library is hundreds of rows —
a few hundred kilobytes of JSON — which the browser sorts and filters instantly with
TanStack Table.

Server-side sorting and filtering would mean a query-parameter language, its parsing, its
validation and its tests, to solve a performance problem this project does not have. The
`status` and `pending` filters exist only because they are one-liners against methods
`Library` already had.

Revisit at roughly ten thousand rows, which is not a realistic library assembled by hand.

### Deleting a row keeps the file

`DELETE /api/tracks/{id}` removes the row and leaves the audio. `?delete_file=true` opts
into removing both.

Asymmetric on purpose: re-adding a URL costs a probe, whereas re-downloading costs
bandwidth, time and another hit against YouTube's rate limiting. The recoverable action is
the default and the unrecoverable one has to be asked for.

### Separate schemas from the table

`schemas.py` holds Pydantic models rather than serialising `Track` directly. A SQLModel
table doing double duty means every storage change is a breaking API change, and every
column added is disclosed by default.

It also lets the API return things that are not columns. `file_present` is the one that
matters: the table needs to show which `done` rows have lost their file and will be
quietly re-fetched, and that is a stat call rather than stored state.

### Partial success is reported, not raised

`POST /api/tracks` returns `added`, `duplicates` and `failed` lists. One dead video in a
paste of forty must not lose the other thirty-nine, so the request succeeds and the
response says what happened to each.

The exception is a payload with no URLs in it at all, which is a 422 — that is a mistake,
not a partial success, and reporting "added 0 songs" would hide it.

## Consequences

- The CLI and the web UI cannot drift, because neither owns any logic.
- The API test file is fast enough to live in the pre-push gate.
- A second user on the same machine, or access from a phone's browser, is not supported.
  That is consistent with the rest of the project: it is a local tool.

## Rejected

- **Serialising `Track` directly.** Less code today, a breaking change on every migration.
- **Server-side sorting and pagination.** Solving a problem this scale does not have.
- **A sync-trigger endpoint in this slice.** Downloads are long-running and need progress
  streaming to be usable from a browser; that is its own slice, and `make sync` already
  covers the need.
