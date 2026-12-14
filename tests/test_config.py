import pytest

from djlib.config import Rules, load_rules


def test_defaults_when_no_file():
    assert load_rules(None) == Rules()


def test_overrides_and_lowercases(tmp_path):
    path = tmp_path / "rules.toml"
    path.write_text('own_edit_terms = ["DJ Example"]\nskip_dirs = ["_Archive"]\nmix_minutes = 20\n')
    rules = load_rules(path)
    assert rules.own_edit_terms == ("dj example",)
    assert rules.skip_dirs == ("_Archive",)
    assert rules.mix_minutes == 20.0
    assert rules.sound_max_seconds == Rules().sound_max_seconds


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('not_a_rule = ["x"]', "Unknown rule"),
        ("own_edit_terms = 3", "list of strings"),
        ("mix_minutes = -1", "positive number"),
        ("mix_minutes = true", "positive number"),
        ('mix_minutes = "15"', "positive number"),
    ],
)
def test_rejects_bad_rules(tmp_path, text, message):
    path = tmp_path / "rules.toml"
    path.write_text(text)
    with pytest.raises(ValueError, match=message):
        load_rules(path)
