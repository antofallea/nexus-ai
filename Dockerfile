FROM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS console
WORKDIR /work/dashboard
COPY dashboard/package*.json ./
RUN npm ci
COPY dashboard/ ./
RUN npm run build

FROM rust:1-bookworm@sha256:06c6f058ead65e977c85a8efe6896e543d0785db44c185831733b58ec74084cd AS native
WORKDIR /work
COPY native native
COPY scripts/native.sh scripts/native.sh
RUN scripts/native.sh

FROM python:3.12-slim-bookworm@sha256:98cf8a2fa29362c1e5e12f3dd2f8c664a983f97a1cb73b6f068ce8c10ff80fc2 AS wheels
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates
WORKDIR /work
COPY pyproject.toml constraints.txt LICENSE README.md ./
COPY src/ src/
COPY --from=console /work/src/nexus_ai/static src/nexus_ai/static
RUN pip wheel --no-cache-dir --wheel-dir=/wheels -c constraints.txt '.[rpc]'

FROM python:3.12-slim-bookworm@sha256:98cf8a2fa29362c1e5e12f3dd2f8c664a983f97a1cb73b6f068ce8c10ff80fc2
WORKDIR /app
COPY --from=native /work/build/*.so ./
RUN --mount=type=bind,from=wheels,source=/wheels,target=/wheels pip install --no-deps --no-index /wheels/*.whl && mkdir /state && chown 10001:10001 /state
ENV NEXUS_SELECTOR=/app/libselect.so NEXUS_SIMILARITY=/app/libsim.so NEXUS_STATE=/state/memory PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"]
CMD ["nexus","serve","--host","0.0.0.0"]
