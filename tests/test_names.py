"""Defendant name matching between STAC and the FTP directory name, including the one-letter typo rule."""

# Third-party Imports
import pytest

# Local Imports
from ftp_to_stac import NAME_MATCH_EXACT, NAME_MATCH_FUZZY, NAME_MATCH_JOINED, describe_name_mismatch, name_match_kind, one_edit_apart

DIR_PREFIX = "53-2026-CF-000000-A000-XX "


@pytest.mark.parametrize("stac_name, dir_name, expected", [
    # Exact, as PCSO911 has always matched.
    ("SMITH, JOHN", DIR_PREFIX + "SMITH JOHN", NAME_MATCH_EXACT),
    ("SMITH, JOHN (ALERT)", DIR_PREFIX + "JOHN SMITH", NAME_MATCH_EXACT),
    ("SMITH, JOHN MICHAEL", "SMITH JOHN", NAME_MATCH_EXACT),
    # STAC has a word the directory lacks, with the case number on the end
    # as real directories have it. Its letters used to count as name words.
    ("SMITH, JOHN MICHAEL", "JOHN SMITH 53-2026-MM-000000-A000-XX", NAME_MATCH_EXACT),
    ("SMITH JONES, JOHN", DIR_PREFIX + "JOHN SMITH", NAME_MATCH_EXACT),
    # A directory with nothing but a case number has no name to match.
    ("SMITH, JOHN", "53-2026-CF-000000-A000-XX", None),
    # One letter changed, added, or missing in a word of four or more letters.
    ("SMITH, JOHN", DIR_PREFIX + "SMYTH JOHN", NAME_MATCH_FUZZY),
    ("SMITH, JOHN", "SMITH JOHNN", NAME_MATCH_FUZZY),
    ("GARCIA, MARIA", "GARCIA MARA", NAME_MATCH_FUZZY),
    ("JONES, MARY", "JONAS MARY", NAME_MATCH_FUZZY),
    # Different names.
    ("SMITH, JOHN", "JONES JOHN", None),
    # No word exact, so two typos cannot make a different person match.
    ("SMITH, JOHN", "SMYTH JAHN", None),
    # Short words must be exact.
    ("LI, AMY", "LU AMY", None),
    # Two neighbouring letters swapped is one slip, so it counts as one edit.
    ("GARCIA, MARIA", "GRACIA MARIA", NAME_MATCH_FUZZY),
    ("SMITH, JOHN MICHEAL", DIR_PREFIX + "JOHN MICHAEL SMITH", NAME_MATCH_FUZZY),
    # An apostrophe joins, never splits, whichever side leaves it out.
    ("SMITH, DE'ANNA", DIR_PREFIX + "DEANNA SMITH", NAME_MATCH_EXACT),
    ("O'BRIEN, JOHN", DIR_PREFIX + "JOHN OBRIEN", NAME_MATCH_EXACT),
    ("OBRIEN, JOHN", DIR_PREFIX + "JOHN O\u2019BRIEN", NAME_MATCH_EXACT),
    # A space typed inside a word, on either side, rejoins when both halves are right.
    ("SMITH, ANNMARIE", DIR_PREFIX + "ANN MARIE SMITH", NAME_MATCH_JOINED),
    ("SMITH, ANN MARIE", DIR_PREFIX + "ANNMARIE SMITH", NAME_MATCH_JOINED),
    # A split half spelled wrong does not rejoin.
    ("SMITH, ANNMARIE", DIR_PREFIX + "ANN MARIA SMITH", None),
    # A split plus a typo in another word is two loosenings: a person checks it.
    ("SMITH, ANNMARIE", DIR_PREFIX + "ANN MARIE SMYTH", None),
    # A STAC name made only of excluded tokens used to match anything.
    ("ALERT SO", "ANYONE AT ALL", None),
    ("", "SMITH JOHN", None),
])
def test_name_match_kind(stac_name: str, dir_name: str, expected: str | None) -> None:
    """Each pair matches exactly, fuzzily, or not at all, as listed."""
    assert name_match_kind(stac_name, dir_name) == expected


def test_each_partner_word_is_used_once() -> None:
    """Two typo'd words cannot both lean on the same word on the other side.

    MARIA and MARIO are each one letter off MARIE. Letting both use it would
    match; with each partner used once, MARIO has nothing left and ROBERT
    never matched, so neither direction passes.
    """
    assert name_match_kind("SMITH, MARIA MARIO", "SMITH MARIE ROBERT") is None


@pytest.mark.parametrize("first, second, expected", [
    ("SMITH", "SMYTH", True),
    ("SMITH", "SMITHE", True),
    ("SMITH", "SMIT", True),
    ("SMITH", "SMITH", False),
    ("SMITH", "SMYTHE", False),
    ("GARCIA", "GRACIA", True),
    ("SMITH", "SMIHT", True),
    # Swapped letters that are not neighbours are two edits.
    ("GARCIA", "GICRAA", False),
    # A swap plus a change is two edits.
    ("GARCIA", "GRACIO", False),
])
def test_one_edit_apart(first: str, second: str, expected: bool) -> None:
    """Exactly one change, insertion, or deletion counts; zero or two do not."""
    assert one_edit_apart(first, second) is expected
    assert one_edit_apart(second, first) is expected


def test_mismatch_description_counts_words_and_names_nobody() -> None:
    """The description gives counts a person can act on and no name words."""
    detail = describe_name_mismatch("JONES, MARY ANN", DIR_PREFIX + "SMITH MARY")
    assert detail == (
        "STAC row text present, STAC 3 name words (2 not in directory), "
        "directory 2 name words (1 not in STAC), 1 shared"
    )
    for word in ("JONES", "MARY", "ANN", "SMITH"):
        assert word not in detail


def test_mismatch_description_flags_an_empty_row() -> None:
    """An empty STAC row, the sign of a row read before it loaded, is called out."""
    assert describe_name_mismatch("  ", "SMITH JOHN").startswith("STAC row text empty, STAC 0 name words")


def test_name_debug_goes_to_the_screen_only(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Names go to the real console, never to sys.stdout, which main.py tees into the log."""
    import io
    import sys

    import ftp_to_stac

    screen = io.StringIO()
    monkeypatch.setattr(ftp_to_stac, "SHOW_NAME_DEBUG", True)
    monkeypatch.setattr(sys, "__stdout__", screen)

    ftp_to_stac.show_name_debug("SMITH, JOHN", DIR_PREFIX + "JOHN SMITH", NAME_MATCH_EXACT)

    assert "['JOHN', 'SMITH']" in screen.getvalue()
    assert "Result:    exact" in screen.getvalue()
    assert "SMITH" not in capsys.readouterr().out


def test_name_debug_is_silent_when_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the switch off nothing is written anywhere."""
    import io
    import sys

    import ftp_to_stac

    screen = io.StringIO()
    monkeypatch.setattr(ftp_to_stac, "SHOW_NAME_DEBUG", False)
    monkeypatch.setattr(sys, "__stdout__", screen)

    ftp_to_stac.show_name_debug("SMITH, JOHN", "JOHN SMITH", None)

    assert screen.getvalue() == ""
