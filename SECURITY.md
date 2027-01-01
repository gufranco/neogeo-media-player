# Security

Report a security problem in private through
[GitHub's security advisories](https://github.com/gufranco/neogeo-media-player/security/advisories/new),
never in a public issue. Say which version you ran, the exact command, and what
happened. If a file triggers the problem, describe the file and attach it only if you
may share it.

The baker reads video, audio and subtitle files through `ffmpeg` and its own
parsers, so a file that makes it run a command, write outside its build folder or
read a file it was not given is a security problem. So is a dependency or a build
image that is not the one pinned here. A film that bakes badly is an ordinary
[issue](https://github.com/gufranco/neogeo-media-player/issues).

Fixes go into the latest release. Older releases get none.
