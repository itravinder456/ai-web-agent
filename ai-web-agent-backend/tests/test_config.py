import pytest

from app import config


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ("LOCAL_DEV", "GROQ_SECRET_KEY", "GROQ_MODEL", "AWS_SECRET_NAME", "AWS_ROLE_ARN"):
        monkeypatch.delenv(key, raising=False)


def test_load_config_local_dev_succeeds_with_required_key(monkeypatch):
    monkeypatch.setenv("LOCAL_DEV", "true")
    monkeypatch.setenv("GROQ_SECRET_KEY", "gsk_test")

    config.load_config()  # should not raise


def test_load_config_local_dev_raises_when_key_missing(monkeypatch):
    monkeypatch.setenv("LOCAL_DEV", "true")

    with pytest.raises(RuntimeError, match="GROQ_SECRET_KEY"):
        config.load_config()


def test_load_config_raises_when_aws_secret_name_missing(monkeypatch):
    with pytest.raises(RuntimeError, match="AWS_SECRET_NAME"):
        config.load_config()


def test_get_returns_value_when_present(monkeypatch):
    monkeypatch.setenv("SOME_KEY", "some_value")

    assert config.get("SOME_KEY") == "some_value"


def test_get_returns_default_when_missing():
    assert config.get("MISSING_KEY", "fallback") == "fallback"


def test_get_raises_when_missing_and_no_default(monkeypatch):
    monkeypatch.delenv("DEFINITELY_MISSING_KEY", raising=False)

    with pytest.raises(RuntimeError, match="DEFINITELY_MISSING_KEY"):
        config.get("DEFINITELY_MISSING_KEY")
