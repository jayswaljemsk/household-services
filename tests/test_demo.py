"""The demo data, the setup commands and the protections for a public demo."""

from household.services import accounts


def test_create_admin_reads_the_environment(app, monkeypatch):
    runner = app.test_cli_runner()
    monkeypatch.setenv("ADMIN_EMAIL", "owner@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", "short")
    assert runner.invoke(args=["create-admin"]).exit_code == 1
    monkeypatch.setenv("ADMIN_PASSWORD", "a much longer one")
    result = runner.invoke(args=["create-admin"])
    assert result.exit_code == 0
    assert "a much longer one" not in result.output
    assert accounts.find_by_email("owner@example.com").is_admin
