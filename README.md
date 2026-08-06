# ymdl

A local tool for building a music library from YouTube and copying it to a phone.
Runs entirely on your own machine — there is no server, no account, and nothing leaves
the laptop except the requests to YouTube itself.

Two halves:

- **`ymdl` CLI** — the downloader. You run it when you want files on disk.
- **web API and table** — a sortable, filterable table of the songs you want, so adding
  and tagging them is not a shell exercise. The API is built; the table is next.

Both read the same SQLite library at `data/library.db`.

## Quickstart

```sh
make            # list every target
make doctor     # verify ffmpeg, libopus, yt-dlp, disk, permissions
make add ARGS="https://music.youtube.com/watch?v=..."
make sync       # download everything not yet downloaded

make serve      # web API on http://127.0.0.1:8080, browsable docs at /docs
```

Downloads land in `music/` as `Artist - Title.opus`.

The server binds loopback and has no authentication of any kind, because it is a tool for
the machine it runs on. `--host` can change that and warns you when it does.

## Audio quality

YouTube has no lossless audio. The best stream available is Opus at roughly 130–160 kbps
VBR, and this tool's central rule is that it **never re-encodes** that stream — it remuxes
it into a `.opus` container byte-for-byte.

Transcoding to MP3 320 would produce a *larger* file that sounds *worse*, because you pay
generational loss on top of what YouTube already discarded. Opus is chosen over the
128 kbps AAC alternative because it sounds better at a lower bitrate and Android plays it
natively. There is a test that fails if a code change ever breaks the no-re-encode
guarantee; see [ADR 0001](docs/adr/0001-opus-remux-never-transcode.md).

If you switch to an iPhone, this decision reverses — Apple's music app cannot play Opus.
The ADR records what to change.

## Requirements

`ffmpeg` (with libopus), `uv`, Python 3.13, and Node 24 for the web UI slice.
`make doctor` tells you what's missing.

## Development

`make check` is the fast gate — lint, format, types, and the no-infra test layer. It runs
on pre-push (`make hooks` to install) and in CI. The slow tests that talk to YouTube live
in `tests/integration` and are opt-in:

```sh
YMDL_NETWORK_TESTS=1 make test-all
```

Conventions, commands, and the standing rules an agent should follow are in
[CLAUDE.md](CLAUDE.md). Decisions worth not re-litigating are in [docs/adr](docs/adr).

## Licence

MIT. You are responsible for having the right to download whatever you point it at.
