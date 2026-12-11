FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python scripts/get_fonts.py || true
RUN chown -R nobody /app
USER nobody
CMD ["sh","-c","uvicorn server:api --host 0.0.0.0 --port ${PORT:-8000}"]
