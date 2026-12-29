# ymdl

A local tool for building a music library from YouTube and copying it to a phone.
Runs entirely on your own machine — there is no server, no account, and nothing leaves
the laptop except the requests to YouTube itself.

Two halves:

- **`ymdl` CLI** — the downloader. You run it when you want files on disk.
- **web table** — a sortable, filterable list of the songs you want, so choosing and
  tagging them is not a shell exercise.

Both read the same SQLite library at `data/library.db`.

## Quickstart

```sh
make up         # installs, builds, and serves the table at http://127.0.0.1:8080
```

Add a song in the page and the server downloads it by itself. Each finished song has a
**Save** button, which saves the file on whatever device you are using, such as a phone on
your tailnet ([ADR 0010](docs/adr/0010-save-from-the-web-page.md)). `make sync` does the
same downloading from a terminal.

In Chrome, **Choose folder** picks your music folder once. Save then writes into it, the page
lists what it holds, and songs already there show as saved
([ADR 0011](docs/adr/0011-save-into-a-chosen-folder.md)).

Downloads land in `music/` as `Artist - Title.opus`, ready to copy to a phone.

Three ways to add songs, all in the table:

- **Search** YouTube Music by artist and title. These arrive correctly tagged, because
  the search returns artist, title and album as separate fields.
- **Paste links**, one per line. Playlist links expand into every song.
- **Import a file** of links you already keep somewhere.

The rest works from the CLI too, if you prefer it:

```sh
make            # list every target
make doctor     # verify ffmpeg, libopus, yt-dlp, disk, permissions
make find ARGS="artist song name"
make add ARGS="https://music.youtube.com/watch?v=..."
make list
```

The server binds loopback and has no authentication of any kind, because it is a tool for
the machine it runs on. `--host` can change that and warns you when it does.

## Reading the table

The **quality** column is the point of the whole project. Each downloaded song gets a bar
with a tick at 128 kbps, roughly where YouTube's best Opus stream lands. A bar that falls
well short of the tick turns red, because a small Opus file is the signature of audio that
was re-encoded rather than copied — which sounds worse and is otherwise invisible.

A row can also say **file gone**: the library thinks it downloaded that song but the file
is not on disk. The server fetches it again, as does `make sync`.

## Running it all the time

```sh
make deploy                 # run origin/main as a user service, library in ~/.local/share/ymdl
tailscale serve --bg 8080   # once: publish the page to your own devices
make live-doctor            # check it
```

The service starts at boot if lingering is on (`loginctl enable-linger`). yt-dlp updates daily
and is rolled back if a real download no longer works with it.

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
