import json

import pytest

from config import config_path, load_or_create_config, set_root


def test_reads_config_saved_with_a_byte_order_mark(tmp_path, monkeypatch):
    """Windows PowerShell 5.1 saves UTF-8 files with a BOM."""
    monkeypatch.setenv("AI_FACTORY_HOME", str(tmp_path / "home"))
    config = load_or_create_config()
    data = json.loads(config_path().read_text(encoding="utf-8"))
    config_path().write_bytes(b"\xef\xbb\xbf" + json.dumps(data).encode("utf-8"))
    assert load_or_create_config().token == config.token


def test_root_option_is_saved_and_must_exist(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_FACTORY_HOME", str(tmp_path / "home"))
    code = tmp_path / "code"
    code.mkdir()
    set_root(load_or_create_config(), str(code))
    assert load_or_create_config().root == str(code.resolve())
    with pytest.raises(SystemExit, match="doesn't exist"):
        set_root(load_or_create_config(), str(tmp_path / "missing"))
    assert load_or_create_config().root == str(code.resolve())
