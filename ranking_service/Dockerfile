FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages/smartfiles_ai ./packages/smartfiles_ai
RUN pip install --no-cache-dir uv && uv sync --frozen --only-group ranking
COPY ranking_service ./ranking_service
RUN mkdir /state && chown 10001:10001 /state
USER 10001:10001
ENV RANKING_DB=/state/predictions.sqlite3 RANKING_MODEL=/model.json
EXPOSE 8010
CMD [".venv/bin/uvicorn", "ranking_service.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8010"]
