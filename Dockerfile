FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[postgres]" \
    && useradd --create-home foretell \
    && mkdir -p /data /keys/finders /keys/others && chown -R foretell /data /keys
USER foretell
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=3s --timeout=3s --start-period=60s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["foretell", "serve", "--host", "0.0.0.0", "--data", "/data"]
