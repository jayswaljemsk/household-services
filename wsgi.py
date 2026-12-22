"""Entry point used by `flask run` and by the production host."""

from household import create_app

app = create_app()
