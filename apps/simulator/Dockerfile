FROM python:3.13-slim

WORKDIR /app
RUN pip install --no-cache-dir "httpx>=0.28"
COPY simulator.py .

CMD ["python", "-u", "simulator.py"]
