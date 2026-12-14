# Static ffmpeg (libx264), digest-pinned multi-arch build. Copying the static
# binary avoids apt's ffmpeg, which drags the Mesa/glib/mbedtls stack and its
# unreachable CRITICAL CVEs into the image. video_writer.py only needs headless
# libx264 encoding from stdin.
FROM ghcr.io/salk-harnessing-plants-initiative/mwader-static-ffmpeg:8.1.2@sha256:33f770f812cbfc3de96c547157fc9faf8bd95a36481753439ffa761045167585 AS ffmpeg

# Base image digest-pinned to match sibling services (bloommcp, bloomcli)
FROM python:3.11-slim@sha256:673719e071ecf27434fd2635bbd8d00f49f4fdd81f243143438a42ced8bedf60

WORKDIR /app

# ffmpeg is required by video_writer.py (H.264 encoding of scan frames)
COPY --from=ffmpeg /ffmpeg /usr/local/bin/ffmpeg

# uv pinned by digest, matching bloommcp and bloomcli
COPY --from=ghcr.io/astral-sh/uv:0.11@sha256:77280f2f771df71f90786c314fe1bbc1e023feac652969bbf139c280babf2eb7 /uv /uvx /bin/

# Install the versions uv.lock pins, so an upstream release never changes the image unreviewed.
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project \
    | uv pip install --system --no-cache --require-hashes -r /dev/stdin

COPY . .

# Run as a non-root system user, matching bloommcp
RUN addgroup --system bloom && adduser --system --ingroup bloom bloom \
    && chown -R bloom:bloom /app \
    && mkdir -p /var/log/bloom-mail && chown bloom:bloom /var/log/bloom-mail
USER bloom

EXPOSE 5100

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "5100"]
