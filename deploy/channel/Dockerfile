FROM python:3.12-slim
WORKDIR /app
COPY src ./src
COPY dashboard ./dashboard
COPY scripts/channel_web.py ./scripts/channel_web.py
ENV PYTHONPATH=/app/src CHANNEL_WEB_HOST=0.0.0.0 CHANNEL_WEB_PORT=8765
EXPOSE 8765
HEALTHCHECK CMD python3 -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8765/healthz')"
CMD ["python3","scripts/channel_web.py"]
