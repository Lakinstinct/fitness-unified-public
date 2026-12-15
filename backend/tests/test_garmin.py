"""Garmin Connect: the pieces that can be checked without his account.

No test here signs in to Garmin. What is checked is that the command refuses to
run without credentials rather than crashing, that the default window is what it
says, and that the token cache sits under the data directory.
"""

from __future__ import annotations

from datetime import date, timedelta

from app.modules.integrations import garmin
from app.scripts import garmin_import


def test_the_command_refuses_without_credentials(monkeypatch, capsys):
    monkeypatch.delenv("GARMIN_EMAIL", raising=False)
    monkeypatch.delenv("GARMIN_PASSWORD", raising=False)
    assert garmin_import.main(["--user", "lakshan"]) == 2
    said = capsys.readouterr().err
    assert "GARMIN_EMAIL" in said
    assert "not stored" in said


def test_the_default_window_is_the_last_thirty_days():
    assert garmin.default_since() == date.today() - timedelta(days=30)
    assert garmin.default_since(7) == date.today() - timedelta(days=7)


def test_the_token_cache_lives_under_the_data_directory(monkeypatch, tmp_path):
    monkeypatch.setenv("FU_DATA_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        path = garmin.token_dir()
        assert path == tmp_path / "garmin"
        assert path.is_dir()
    finally:
        get_settings.cache_clear()


def test_a_missing_client_is_reported_as_unavailable(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def refuse(name, *args, **kwargs):
        if name == "garminconnect":
            raise ImportError("not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse)
    try:
        garmin._client_module()
    except garmin.GarminUnavailable as problem:
        assert "garminconnect" in str(problem)
    else:  # pragma: no cover - the import must fail for this test to mean anything
        raise AssertionError("a missing client should be reported, not ignored")
