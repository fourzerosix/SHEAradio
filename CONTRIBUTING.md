# Contributing to SHEAradio

```bash
git clone https://github.com/fourzerosix/SHEAradio.git && cd SHEAradio
make dev          # editable install with test extras
make check        # tests and self-test
shearadio --demo        # a make-believe planet: no network, no ffmpeg
```

- **A station is wrong or missing?** Fix it for everyone at https://www.radio-browser.info, not here. It arrives with the next update.
- **New stage?** Add a class to `shearadio/scenes.py` (or `radios.py` for a front panel) with a `name`, a `speaker` and a `draw(cx)`. Register clickable spots with
  `cx.click(x0, y0, x1, y1, action)`. Put it in `make_all()`. `tests/test_layout.py` will draw it at eleven window sizes.
- **New speaker?** One line in `SPEAKERS` in `shearadio/dsp.py`.
- Draw original designs: a generic 1930s cathedral is welcome, a copy of a particular maker's model or logo is not.
- Add a line to `CHANGELOG.md`. Releases are described in `RELEASING.md`.
