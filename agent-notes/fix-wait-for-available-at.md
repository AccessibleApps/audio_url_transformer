# Goal

YouTube links played through the Mongoose MOO (`executables/audio_transform` -> `AudioURLTransformer.transform`) got 403 from googlevideo since about 2026-11-28. Make `transform()` return a URL that can actually be fetched.

# State

- `youtube_dl_transformer` now waits until the chosen format's `available_at`, capped at `max_available_at_wait` (10 s), before returning its URL. Formats without `available_at`, or with one in the past, return at once, as before.
- 3 new tests in `tests/test_transform_compat.py` use a fake clock. Before the fix: 2 fail (no wait, and no cap attribute). After: the full suite passes, 41 tests.

# Decisions and why

- Wait inside `transform()` instead of returning headers or proxying: yt-dlp's own downloader does the same, and on 2026-11-29 the same URL fetched about 6 s after extraction worked with no extra headers (206 ranged, 200 whole file, 200 with `range=`). Fetched immediately it got 403.
- Capped wait: a wrong or far-future `available_at` must not hang the caller (the MOO waits on `exec()`).
- Kept in `youtube_dl_transformer`, so Vine, the other yt-dlp path, gets the same treatment. `transform_twitter` and `resolve_info` are unchanged.

# Surprises

- Earlier theories were wrong: missing headers and the `ip=` lock. Fetching through corsair on the server's own IP also got 403. The only difference between yt-dlp working and the bare URL failing was the 4 s "Sleeping ... as required by the site".

# Next step

After merge: on mongoose.world, `uv sync --script` `executables/audio_transform.py` so it picks up the new commit. Then play one YouTube link in the MOO and check that it plays.
