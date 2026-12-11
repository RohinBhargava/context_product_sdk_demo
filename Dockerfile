FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -c requirements-tested.txt . && useradd --create-home demo && mkdir /state && chown demo /state
ENV DEMO_STATE_DIR=/state
USER demo
CMD ["uvicorn","hardened.app:app","--host","0.0.0.0","--port","8000"]
