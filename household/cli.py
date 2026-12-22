"""Commands for setting up the app. See them all with `flask --help`."""

import click
from flask import Flask

from .extensions import db


@click.command("init-db")
def init_db():
    """Create any tables that do not exist yet."""
    db.create_all()
    click.echo("Tables are ready.")


def register(app: Flask) -> None:
    for command in (init_db,):
        app.cli.add_command(command)
