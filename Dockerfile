FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
COPY pyproject.toml uv.lock ./
COPY packages/smartfiles_ai ./packages/smartfiles_ai
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev
COPY app.py streamlit_app.py ./
COPY frontend ./frontend
COPY .streamlit ./.streamlit
COPY smartfiles ./smartfiles
COPY migrations ./migrations
COPY scripts ./scripts
COPY demo ./demo
RUN mkdir -p /state /keys/files /keys/catalog && chown 10001:10001 /state /keys/files /keys/catalog
USER 10001:10001
ENV SMARTFILES_INSTANCE_PATH=/state
EXPOSE 5000 8501
CMD [".venv/bin/waitress-serve", "--host=0.0.0.0", "--port=5000", "app:app"]
