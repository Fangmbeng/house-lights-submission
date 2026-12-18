# Grading image. The verifier runs as root so that every submitted process gets its own identity.
FROM python:3.12-slim-bookworm@sha256:93ab4b7fa528b25124c97bcc755415e60eb671a86b4dbe0328df2fe2d1c1193d
RUN useradd --create-home --uid 10001 --shell /bin/bash agent \
    && mkdir -p /work/candidate /logs/verifier \
    && chmod 0755 /logs/verifier
WORKDIR /work/candidate
CMD ["sleep", "infinity"]
