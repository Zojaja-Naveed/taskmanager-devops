FROM python:3.12-slim

WORKDIR /app

# Dependencies first: this layer is reused until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Do not run the app as root.
RUN useradd --uid 1000 --no-create-home appuser
USER 1000

EXPOSE 5000

# One worker keeps memory low and the metrics in one process; threads handle
# several requests at the same time.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "8", "--timeout", "60", "--access-logfile", "-", "--no-control-socket", "app:create_app()"]
