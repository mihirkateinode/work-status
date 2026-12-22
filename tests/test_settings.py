"""Settings (shared + personal) and credentials."""

import pytest

from work_status import paths
from work_status.credentials import load_credentials
from work_status.errors import ConfigError
from work_status.settings import load_settings


def write(path, text):
    path.write_text(text)
    return path


# ---- credentials ----------------------------------------------------------------------------

def test_credentials_from_environment_win(tmp_path):
    env_file = write(tmp_path / ".env", "REDMINE_URL=https://file\nREDMINE_API_KEY=filekey\n")
    env_file.chmod(0o600)
    assert load_credentials({"REDMINE_URL": "https://env/", "REDMINE_API_KEY": "envkey"}, env_file) == ("https://env", "envkey")
    assert load_credentials({}, env_file) == ("https://file", "filekey")


def test_missing_credentials_say_how_to_fix(tmp_path):
    with pytest.raises(ConfigError, match="scripts/install.sh"):
        load_credentials({}, tmp_path / "nope")


# ---- settings -------------------------------------------------------------------------------

def test_shared_settings_file_loads():
    s = load_settings(paths.SHARED_SETTINGS, "/nonexistent.toml")
    assert s.save is False and s.clipboard is True and s.day_end == "24:00"
    assert s.save_dir == str(paths.PROJECT_DIR / "reports")
    assert 61 == s.crawling_field_id and 3 in s.resolved and s.known_statuses >= {1, 2, 3, 5, 6, 12}


def test_personal_settings_change_only_the_keys_they_list(tmp_path):
    shared = write(tmp_path / "shared.toml", 'greeting = "Hello sir,"\nworkers = 4\n'
                   '[crawling_status.headings]\n"unknown" = "Needs review"\n"a" = "A"\n')
    personal = write(tmp_path / "me.toml", 'greeting = "Hello Ma\'am,"\nclipboard = false\n'
                     '[crawling_status.headings]\n"a" = "Mine"\n')
    s = load_settings(shared, personal)
    assert s.greeting == "Hello Ma'am," and s.clipboard is False and s.workers == 4
    assert s.crawling_headings == {"unknown": "Needs review", "a": "Mine"}   # tables merged key by key


def test_unknown_or_bad_setting_names_the_file(tmp_path):
    shared = write(tmp_path / "shared.toml", "workers = 4\n")
    with pytest.raises(ConfigError, match="unknown setting 'gretting' in .*me.toml"):
        load_settings(shared, write(tmp_path / "me.toml", 'gretting = "Hi"\n'))
    with pytest.raises(ConfigError, match="clipboard"):
        load_settings(shared, write(tmp_path / "bad.toml", 'clipboard = "no"\n'))
    with pytest.raises(ConfigError, match="statuses.new"):
        load_settings(shared, write(tmp_path / "ids.toml", '[statuses]\nnew = ["x"]\n'))


def test_relative_save_dir_is_inside_the_project(tmp_path):
    shared = write(tmp_path / "shared.toml", 'save_dir = "reports"\n')
    assert load_settings(shared, tmp_path / "none.toml").save_dir == str(paths.PROJECT_DIR / "reports")
