FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# run as a normal user, not as root
RUN useradd --create-home appuser
USER appuser

EXPOSE 5000
# --preload: the app (and its random secret key) is created once and shared by the 3 workers
CMD ["gunicorn", "--preload", "--bind", "0.0.0.0:5000", "--workers", "3", "--access-logfile", "-", "wsgi:app"]
