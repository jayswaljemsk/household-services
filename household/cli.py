"""Commands for setting up the app. See them all with `flask --help`."""

import os

import click
from flask import Flask

from .errors import ServiceError
from .extensions import db
from .services import accounts


def _create_admin(email: str, password: str) -> None:
    if len(password) < 10:
        raise click.ClickException("The admin password needs at least 10 characters.")
    try:
        accounts.save_admin(email, password)
    except ServiceError as error:
        raise click.ClickException(str(error)) from error
    click.echo(f"Admin ready: {email}")


@click.command("init-db")
def init_db():
    """Create any tables that do not exist yet."""
    db.create_all()
    click.echo("Tables are ready.")


@click.command("create-admin")
def create_admin():
    """Create the admin from ADMIN_EMAIL and ADMIN_PASSWORD, or ask for them."""
    db.create_all()
    email = os.environ.get("ADMIN_EMAIL") or click.prompt("Admin email")
    password = os.environ.get("ADMIN_PASSWORD") or click.prompt(
        "Admin password", hide_input=True, confirmation_prompt=True
    )
    _create_admin(email, password)


def register(app: Flask) -> None:
    for command in (init_db, create_admin):
        app.cli.add_command(command)
