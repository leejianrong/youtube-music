# ADR 0001 — Store Opus, remuxed, never transcoded

Date: 2026-08-05
Status: accepted

## Context

The goal is the best audio quality this source can give, for files that will be copied to
an Android phone.

YouTube has no lossless option. What it actually serves for audio is:

| Stream | Codec | Bitrate | Notes |
|---|---|---|---|
| itag 251 | Opus in WebM | ~130–160 kbps VBR | Best perceptual quality available |
| itag 140 | AAC in M4A | 128 kbps CBR | Universally compatible |
| itag 141 | AAC | 256 kbps | Rare, limited content |

The obvious-looking move — download the best stream and convert it to MP3 320 — is
actively harmful. YouTube's stream has already discarded information; decoding and
re-encoding it discards more, on top of what is left. The result is a *larger* file that
sounds *worse* than its own source. There is no bitrate at which a second lossy encode
recovers anything.

## Decision

Download the best available audio stream and **remux** it into an Opus container, copying
the compressed stream without decoding it.

Mechanically, in `src/ymdl/adapters/ytdl.py`:

- `FORMAT_SELECTOR` prefers a native Opus stream: `bestaudio[acodec=opus]` first.
- `FFmpegExtractAudio` with `preferredcodec="opus"` then *copies* that stream, because the
  source codec already matches the target. No encoder runs. `preferredquality` is set but
  never consulted on this path.
- The later fallbacks in the selector exist for the rare video with no Opus audio at all.
  Those genuinely are transcoded, and the row records the real codec and bitrate so it is
  visible rather than silent.

Opus rather than AAC because it sounds better at a lower bitrate and Android plays it
natively.

## How it is enforced

`tests/integration/test_download_quality.py` downloads the reference source stream and the
pipeline output for the same video, then compares the **compressed audio packets** of each.
Copying a stream into a new container leaves every compressed byte untouched; re-encoding
always changes them.

Nothing else can catch this. A transcoded file plays perfectly, reports its codec as
`opus`, shows a plausible bitrate, and looks entirely normal in the table.

The test is marked `network` and deselected by default, so it never gates a push — a
YouTube-side change breaking it says nothing about this code.

**If that test fails, the fix is never to relax the assertion.**

### What it caught on its first real run

The guard immediately found a genuine transcode in the first version of this adapter, which
is worth recording because both mistakes are easy to repeat.

The adapter set `extractor_args: {"youtube": {"player_client": ["web", "android"]}}`,
reasoning that the web client was the one exposing Opus. The opposite was true: with that
override yt-dlp returned **no Opus formats at all**, so `FORMAT_SELECTOR` fell through to
itag 18 — a 360p progressive MP4 with roughly 96 kbps AAC audio — and `FFmpegExtractAudio`
then transcoded that AAC to Opus. Every download would have been a lossy re-encode of an
already-poor stream, at about 95 kbps instead of 129, with nothing in the interface
indicating it. Removing the override restored itag 251 at 128.6 kbps.

Lessons kept in the code:

- **Do not override `player_client`.** yt-dlp's client defaults are maintained against
  YouTube's changes; this project is not positioned to second-guess them. Noted in
  `base_options()`.
- **The reference download must use the same options as the adapter.** The first version of
  the test built its own option dict, so it was comparing two *different* streams — which
  is why it reported a difference it could not explain. `base_options()` is public
  precisely so both paths share it.
- **Compare compressed packets, not decoded PCM.** Opus stores its leading padding as
  `CodecDelay` in WebM and as pre-skip in Ogg, so a genuine copy can decode to a slightly
  different number of leading samples. A PCM comparison can therefore report a transcode
  that never happened.
- A `SUSPICIOUSLY_LOW_KBPS` warning now fires when an Opus result lands under 100 kbps,
  since that is the shape this failure leaves behind and the codec column alone reads as
  perfectly healthy.

## Consequences

- Files are `.opus`, roughly 3–5 MB per song, and play natively on Android.
- No quality knob is exposed, because there is no honest one to expose. "Higher quality"
  would mean re-encoding, which is strictly worse.
- Cover art needs an extra step: Opus embeds art as `METADATA_BLOCK_PICTURE`, which must
  be JPEG or PNG, so YouTube's WebP thumbnails go through `FFmpegThumbnailsConvertor`
  first. Dropping that step silently produces art-less files.
- `libopus` is not needed for the normal path (nothing is encoded) but is needed for the
  transcode fallback. `make doctor` warns if it is absent rather than failing.

## If the target device changes

This decision reverses for Apple. The Apple Music app cannot play Opus. On an iPhone:

1. Change `FORMAT_SELECTOR` to prefer `bestaudio[ext=m4a]` — native 128 kbps AAC.
2. Replace the `FFmpegExtractAudio` postprocessor with `FFmpegVideoRemuxer` targeting
   `m4a`, or drop the audio-extraction postprocessor entirely since the stream is already
   in an MP4 container.
3. Change `TARGET_SUFFIX` to `.m4a`.
4. Update the integration test's premise assertion from `codec == "opus"` to `"aac"`.

The principle is unchanged: take whatever stream the device can play natively, and copy it
rather than re-encode it. Only the stream choice moves.

## Rejected

- **MP3 320 for universal compatibility.** Generational loss for a compatibility problem
  Android does not have. If a specific dumb device ever needs it, generate an MP3 sidecar
  from the Opus archive copy for that device only — do not degrade the library.
- **Loudness normalisation on download.** Destructive and irreversible. ReplayGain tags
  achieve the same result non-destructively if it is ever wanted.
- **`--audio-quality 0` as a quality setting.** It reads like one but does nothing on the
  copy path. Leaving it in place is harmless; treating it as a knob is a misunderstanding.
