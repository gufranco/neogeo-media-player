# Contributing

## Report a problem

Open an [issue](https://github.com/gufranco/neogeo-media-player/issues) with the version, the
exact command, and what you saw,
plus the console or emulator it happened on. A phone video of the screen helps. Report a
security problem through [SECURITY.md](SECURITY.md).

## Set up

You need Docker, [uv](https://docs.astral.sh/uv/) and `ffmpeg`.

```bash
git clone --recurse-submodules https://github.com/gufranco/neogeo-media-player.git
cd neogeo-media-player
make hooks
uv --project tools run python tools/scripts/fetch_clips.py
```

## Send a change

1. Read [AGENTS.md](AGENTS.md), the rules every change follows, and
   [FAMILY.md](FAMILY.md), the standard all members of the family share.
2. Say whether you ran the change on an AES or an MVS board. An emulator does not
   show every fault a board does.
3. Add a test that fails without your change. Coverage stays at 100%.
4. Run the gates in [AGENTS.md](AGENTS.md). The commit hook runs them too.
5. Write the commit subject as a
   [Conventional Commit](https://www.conventionalcommits.org/), such as
   `fix(sound): keep the last sample`. Releases are made from these subjects.

Never add a film, a ROM or a BIOS to the repository.
