# The public page: every visitor gets a private network, no key and no database are needed, live AI is off.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --create-home --uid 1000 foretell
USER foretell
ENV FORETELL_FRAME_HOST=https://huggingface.co
EXPOSE 7860
CMD ["foretell", "serve", "--public", "--host", "0.0.0.0", "--port", "7860", "--data", "/home/foretell/data"]
