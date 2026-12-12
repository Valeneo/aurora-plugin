# Contributing

Thanks for helping. Aurora is small on purpose, so focused changes are easiest to merge.

## Setup

```sh
git clone https://github.com/Valeneo/aurora-plugin.git && cd aurora-plugin
./install.sh            # Linux; see the README for Windows and macOS
.venv/bin/python tests/test_classify.py
```

## Reporting a naming bug

Open an issue with:
- the file's path relative to the library folder (you can change the title, but keep the shape:
  brackets, dots, numbers, folder levels),
- what Aurora showed, and what you expected.

A fix should come with a new case in `tests/test_classify.py`.

## Pull requests

- Keep one change per pull request, and say how you tested it (OS, VLC version, file type).
- Run the tests before pushing.
- Never commit media files, your `~/.config/aurora` data, or real library listings.
