# syntax=docker/dockerfile:1
#   docker build -t shearadio .
#   docker run -it --rm shearadio                      # the demo planet: no sound, no network needed
#   docker run -it --rm -e COLORTERM=truecolor -v shea:/home/shea/.local/share \
#       -v "$XDG_RUNTIME_DIR/pulse:/run/pulse" -e PULSE_SERVER=unix:/run/pulse/native \
#       shearadio --output pulse                       # the real thing, through the host's PulseAudio or PipeWire
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml setup.py setup.cfg README.md LICENSE NOTICE MANIFEST.in ./
COPY shearadio ./shearadio
RUN pip install --no-cache-dir build && python -m build --wheel --outdir /dist

FROM python:3.12-slim
LABEL org.opencontainers.image.title="SHEAradio" \
      org.opencontainers.image.description="All the world on one dial: a terminal radio named for Shea" \
      org.opencontainers.image.source="https://github.com/fourzerosix/SHEAradio" \
      org.opencontainers.image.licenses="GPL-3.0-only"
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg pulseaudio-utils ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 1000 shea && install -d -o shea /home/shea/.local/share
COPY --from=build /dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl tzdata && rm -f /tmp/*.whl
USER shea
ENV LANG=C.UTF-8 TERM=xterm-256color
ENTRYPOINT ["shearadio"]
CMD ["--demo", "--output", "none"]
