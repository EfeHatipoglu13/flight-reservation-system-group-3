"""Entry point used by Gunicorn (see Dockerfile) and for local development:

    flask --app wsgi run --debug
"""
from flightapp import create_app

app = create_app()
