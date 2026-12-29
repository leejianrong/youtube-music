# ymdl — agent brief

Local-only tool that builds a music library from YouTube as Opus files, for copying to an
Android phone by hand. Python 3.13, uv, SQLite. No accounts. It also runs as a service on this machine, reached over Tailscale.

## Build status — trust the code over this file

All three slices are **done and verified**. `make up` installs, builds and serves the
table at http://127.0.0.1:8080. 177 Python fast tests plus 7 network tests, 36 frontend
tests, mypy strict clean, svelte-check clean, ruff clean, `make doctor` green.

Verified by use, not only by assertion: the no-transcode guarantee against real YouTube,
the API against a running server, and the table driven in a real browser through sorting,
filtering, search, inline editing and selection.

The server downloads added songs itself (`worker.py`), and each finished song has a Save
button for the phone (ADR 0010), which can write into a chosen folder (ADR 0011). `make sync` still works. What is planned next is in
`docs/SLICES.md`.

If this section disagrees with the code, the code is right — fix this section.

## Commands

| Command | What it does |
|---|---|
| `make` | List every target |
| `make check` | **The gate.** ruff + mypy + pytest + svelte-check + vitest |
| `make test` | Fast layer only (~1s, no network, no ffmpeg) |
| `make test-all` | Adds the tests that hit YouTube — slow, opt-in, never in the gate |
| `make doctor` | Environment check (ffmpeg, libopus, yt-dlp age, disk, permissions) |
| `make add ARGS="<url>"` | Add songs |
| `make sync` | Download everything pending |
| `make up` | **The one command.** Installs, builds the table, serves on :8080 |
| `make serve` | API only, no frontend rebuild |
| `make web-dev` | Vite on :5173 with hot reload (run `make api-dev` alongside) |
| `make hooks` | Install the pre-push gate (do this once per clone) |

## The running service

`make deploy` puts `origin/main` into service; ask Jian first. It runs from
`~/.local/share/ymdl/app` with the library in `~/.local/share/ymdl/{music,data}`, on port
8080, so run a development server elsewhere (`make serve ARGS="--port 8081"`). That library
is real: never point tests or experiments at it. `make live-doctor` checks it.

## Standing rules

**Never transcode.** Do not add `--audio-format mp3`, do not change
`preferredcodec` away from `"opus"`, and do not "improve quality" by raising a bitrate.
YouTube's source is ~130–160 kbps Opus; re-encoding it produces a larger file that sounds
worse. `FORMAT_SELECTOR` and the postprocessor list in `src/ymdl/adapters/ytdl.py` are
load-bearing — read `docs/adr/0001-opus-remux-never-transcode.md` before touching either.
`tests/integration/test_download_quality.py` fails if this breaks; if it goes red, the fix
is never to relax the assertion.

**Nothing slow in the fast layer.** `tests/unit` must never touch the network, ffmpeg, or
`time.sleep`. Anything that does belongs in `tests/integration` behind the `network`
marker. The fast gate must stay around a second, because a gate people bypass protects
nothing.

**Go through the seams.** External contact happens only via the three Protocols in
`src/ymdl/ports.py` (`Downloader`, `MusicSearch`, `Tagger`) and their adapters in
`src/ymdl/adapters/`. New code must not import `yt_dlp`, `ytmusicapi` or `mutagen`
outside that package. If a test needs to monkeypatch internals, the seam is wrong — fix
the seam, not the test.

**Every bug becomes a test first.** Reproduce it as a failing unit test, then fix it.

**The API decides nothing.** `api.py` translates a request into one `Library` call and
translates the result back. Any logic added there instead of in `library.py` is logic the
CLI silently does not get. `get_library` is the dependency seam; tests override it and
must never reach into `app.state`.

**Tests never touch the real library.** An autouse fixture in `tests/conftest.py` points
`YMDL_ROOT` at a temp directory for every test. Do not remove it — a `TestClient` used as
a context manager runs the app lifespan, which opened `data/library.db` in the working
tree before that guard existed.

**Frontend logic goes in `web/src/lib/*.ts`, not in components.** Sorting, filtering and
formatting are pure functions precisely so they are tested without a browser or a mounted
component (ADR 0005). Logic written inside a `.svelte` file is logic the gate cannot
reach. `web/src/lib/types.ts` mirrors `schemas.py` by hand — change one, change the other.

**Branch per slice, PR only.** `main` is protected: no direct pushes, linear history
required. Work on a branch, push, open a PR, merge when CI is green.

## Layout

```
src/ymdl/
  ports.py        the three Protocols + TrackMeta/DownloadResult — the seam
  library.py      all the decision-making: dedup, status, healing, retries
  models.py       the single Track table
  urls.py         video-id canonicalisation (the dedup key)
  naming.py       filesystem-safe filenames + collision handling
  metadata.py     title/artist/album heuristics (pure functions)
  retry.py        backoff as arithmetic — computes delays, never sleeps
  doctor.py       environment checks
  worker.py       runs a sync in the background while the server is up
  config.py       the composition root: Settings + open_library()
  cli.py          Typer commands
  api.py          FastAPI: a translation layer over Library, no logic of its own
  schemas.py      Pydantic wire shapes, deliberately not the Track table
  adapters/       the ONLY place that imports yt_dlp / ytmusicapi / mutagen
tests/
  unit/           no network, no ffmpeg, no sleeping
  integration/    real YouTube; needs YMDL_NETWORK_TESTS=1
  fakes/          in-memory implementations of the three Protocols
web/
  src/lib/table.ts    sort/filter/search as PURE FUNCTIONS — the tested part
  src/lib/format.ts   duration, filesize — pure
  src/lib/api.ts      typed client; mirrors schemas.py
  src/routes/+page.svelte   the table itself
  src/lib/components/Meter.svelte  the bitrate meter (ADR 0001 made visible)
  build/          npm run build output, served by FastAPI. gitignored
```

## Conventions

- **Injected clock.** `Library` takes `now: Clock`. Never call `datetime.now()` in
  library code — tests use a `FakeClock`.
- **Injected sleep.** `Library` takes `sleep`. Tests assert the delays that *would* be
  waited via `RecordingSleep` instead of waiting them.
- **`status` is a plain `str` column** holding `StrEnum` values. Deliberate: a SQLAlchemy
  `Enum` column would store the member *name* (`PENDING`) instead of the value
  (`pending`), and every comparison against `Status` would quietly stop matching.
- **`filepath` is relative** to the music directory, so moving the library does not
  invalidate rows.
- **Environment variables:** `YMDL_ROOT`, `YMDL_MUSIC_DIR`, `YMDL_DB`,
  `YMDL_COOKIES_FROM_BROWSER`, `YMDL_NETWORK_TESTS`, `YMDL_TEST_VIDEO_ID`.

## Traps

- A cookies export is a live session credential. `cookies.txt` is gitignored — keep it
  that way, and prefer `--cookies-from-browser` which never writes one.
- `data/` and `music/` are gitignored. Never commit either.
- yt-dlp goes stale fast; a sudden extraction failure across all videos usually means it
  needs `make upgrade-ytdlp`, not a code change. `make doctor` warns past 90 days.
- Do not use `git checkout -- <file>` or `git restore <file>` to undo a mutation test.
  Both overwrite the working tree from the index and silently discard uncommitted work
  that never entered the object database. Commit or stash first, or apply the mutation as
  a patch and reverse exactly it with `git apply -R`.
