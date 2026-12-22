FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --gid 10001 agent \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin agent

WORKDIR /app
RUN chown 10001:10001 /app

USER 10001:10001

CMD ["python3", "-c", "import os; print('uid=', os.getuid(), 'gid=', os.getgid())"]
