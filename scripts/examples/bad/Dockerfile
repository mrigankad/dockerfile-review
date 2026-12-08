FROM python:latest
ARG NPM_TOKEN=abc123
ENV DATABASE_PASSWORD=hunter2-prod
WORKDIR /app
COPY . .
COPY .env /app/.env
RUN apt-get update && apt-get install -y build-essential curl
RUN pip install requests flask
RUN curl -fsSL https://example.test/install.sh | sh
RUN chmod -R 777 /app
ADD https://example.test/tool.tgz /opt/
CMD gunicorn app:app -b 0.0.0.0:8080
USER root
