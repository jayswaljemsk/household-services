"""Commands for setting up the app. See them all with `flask --help`."""

import os

import click
from flask import Flask, current_app

from . import seed
from .errors import ServiceError
from .extensions import db
from .models import User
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


@click.command("seed-demo")
@click.option("--reset", is_flag=True, help="Delete everything first.")
def seed_demo(reset):
    """Fill the database with fictional demo data."""
    db.create_all()
    if db.session.query(User).first() and not reset:
        raise click.ClickException("There is data already. Add --reset to delete and replace it.")
    if reset and current_app.config["PRODUCTION"] and not current_app.config["DEMO_MODE"]:
        raise click.ClickException("Refusing to reset a production site that is not a demo.")
    try:
        seed.reset_demo()
    except ServiceError as error:
        raise click.ClickException(str(error)) from error
    click.echo("Demo data is ready. Sign in with:")
    for email in seed.DEMO_LOGINS.values():
        click.echo(f"  {email}")
    click.echo("The password is the DEMO_PASSWORD in your .env file.")


@click.command("prepare-deploy")
def prepare_deploy():
    """Run on each deployment: create tables and the admin. A demo starts again from scratch,
    so its tables always match the code."""
    email, password = os.environ.get("ADMIN_EMAIL"), os.environ.get("ADMIN_PASSWORD")
    if current_app.config["DEMO_MODE"]:
        db.drop_all()
        db.create_all()
        seed.reset_demo()
        click.echo("Demo data added.")
    else:
        db.create_all()
    if email and password:
        _create_admin(email, password)
    click.echo("The database is ready.")


def register(app: Flask) -> None:
    for command in (init_db, create_admin, seed_demo, prepare_deploy):
        app.cli.add_command(command)
