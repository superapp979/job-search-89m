# Job Search 89M — образ: Python + Chromium (печать писем в PDF). Код и данные не внутри образа:
# docker-compose.yml подключает папку программы целиком, поэтому ключи, резюме и база остаются у вас в папке.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium fonts-dejavu-core fonts-liberation tzdata ca-certificates \
 && rm -rf /var/lib/apt/lists/*

ENV TZ=Europe/Berlin \
    PYTHONUNBUFFERED=1 \
    IN_DOCKER=1 \
    HOST=0.0.0.0 \
    PORT=8765 \
    CHROME_PATH=/usr/bin/chromium

WORKDIR /app
EXPOSE 8765
CMD ["python", "server.py", "--no-browser"]
