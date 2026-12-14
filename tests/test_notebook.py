"""Unit tests for the code cells of Cloud_Ex1.ipynb.

Cell map (index in the notebook JSON):
  1  Form parameters (name, sleeptime)      6  Read 1.txt
  2  Print time, sleep, print time          7  Append to 1.txt
  4  Date parameter                         8  Button that shows 1.txt
                                            9  Operation dropdown mirrored to a Text
                                           10  Student viewer / updater (students.txt)
Cells 3 (%%html) and 5 (shell-only) contain no Python logic.
"""
import time

import pytest

FORM, TIMER, DATE, READ, APPEND, BUTTON, OPERATION, STUDENTS = 1, 2, 4, 6, 7, 8, 9, 10


# 1 ------------------------------------------------------------------------
@pytest.mark.parametrize("cell, expected", [
    (FORM, {"name": "asasas", "sleeptime": 2}),
    (DATE, {"date_input": "2030-12-18"}),
])
def test_parameter_cells_define_expected_defaults(run_cell, capsys, cell, expected):
    ns = run_cell(cell)
    for key, value in expected.items():
        assert ns[key] == value
        assert type(ns[key]) is type(value)
    if cell == DATE:
        assert capsys.readouterr().out.strip() == "2030-12-18"


# 2 ------------------------------------------------------------------------
def test_timer_cell_sleeps_for_sleeptime_and_prints_time_twice(run_cell, capsys, monkeypatch):
    slept = []
    stamps = iter(["Mon Dec 14 10:00:00 2026", "Mon Dec 14 10:00:05 2026"])
    monkeypatch.setattr(time, "sleep", slept.append)
    monkeypatch.setattr(time, "ctime", lambda *a: next(stamps))

    run_cell(TIMER, sleeptime=5)

    assert slept == [5]
    assert capsys.readouterr().out.splitlines() == [
        "Mon Dec 14 10:00:00 2026", "Mon Dec 14 10:00:05 2026"]


# 3 ------------------------------------------------------------------------
@pytest.mark.parametrize("bad_value, error", [
    (-1, ValueError),     # negative duration
    ("2", TypeError),     # string from a mis-typed form field
    (None, TypeError),
])
def test_timer_cell_rejects_invalid_sleeptime(run_cell, bad_value, error):
    # Real time.sleep validates its argument before sleeping, so no delay occurs.
    with pytest.raises(error):
        run_cell(TIMER, sleeptime=bad_value)


# 4 ------------------------------------------------------------------------
@pytest.mark.parametrize("content, expected", [
    ("line one\nline two\n", ["line one\n", "line two\n"]),
    ("", []),                                  # edge case: empty file
    ("no trailing newline", ["no trailing newline"]),
])
def test_read_cell_prints_file_lines(run_cell, drive, capsys, content, expected):
    (drive / "1.txt").write_text(content)
    ns = run_cell(READ)
    assert ns["lines"] == expected
    assert capsys.readouterr().out.strip() == repr(expected)
    assert ns["file"].closed


# 5 ------------------------------------------------------------------------
@pytest.mark.parametrize("cell", [READ, STUDENTS])
def test_cells_raise_when_data_file_is_missing(run_cell, cell):
    with pytest.raises(FileNotFoundError):
        run_cell(cell)


# 6 ------------------------------------------------------------------------
def test_append_cell_appends_text_and_creates_missing_file(run_cell, drive):
    target = drive / "1.txt"

    run_cell(APPEND)                       # file does not exist yet
    assert target.read_text() == "Test Text"

    run_cell(APPEND)                       # appends, no newline separator
    assert target.read_text() == "Test TextTest Text"


# 7 ------------------------------------------------------------------------
def test_button_cell_prints_file_contents_on_click(run_cell, drive, fakes, capsys):
    (drive / "1.txt").write_text("hello from drive")
    ns = run_cell(BUTTON)

    fakes.display.assert_called_once_with(ns["button"], ns["output"])
    assert ns["button"].description == "Click Me!"
    assert capsys.readouterr().out == ""   # nothing happens before a click

    ns["button"].click()
    assert capsys.readouterr().out.strip() == "hello from drive"

    (drive / "1.txt").unlink()             # file removed between clicks
    with pytest.raises(FileNotFoundError):
        ns["button"].click()


# 8 ------------------------------------------------------------------------
def test_operation_dropdown_mirrors_selection_into_text(run_cell, fakes, capsys):
    ns = run_cell(OPERATION)
    w, txt1 = ns["w"], ns["txt1"]

    fakes.publish.css.assert_called_once()
    fakes.display_html.assert_called_once_with("<b>foo bar</b>", raw=True)
    assert w.options == ["Addition", "Multiplication", "Subtraction", "Division"]
    assert (w.value, txt1.value) == ("Addition", "1")

    w.value = "Division"
    assert txt1.value == "Division"
    assert "changed to Division" in capsys.readouterr().out

    # Re-selecting the same value fires no change event.
    txt1.value = "manual"
    w.value = "Division"
    assert txt1.value == "manual"

    # Non-"change" events skip the print, but the sync line sits outside the
    # `if` guard in the notebook, so txt1 is still overwritten with w.value.
    capsys.readouterr()
    ns["on_change"]({"type": "other", "name": "value", "new": "X"})
    assert capsys.readouterr().out == ""
    assert txt1.value == "Division"


# 9 ------------------------------------------------------------------------
def test_students_cell_parses_valid_lines_and_skips_malformed(run_cell, drive):
    (drive / "students.txt").write_text(
        "Dana Levi dana@mail.com Math,CS,Art http://a.io Friends\n"
        "\n"                                           # blank line
        "Only Three fields\n"                          # too few fields
        "Omar Haddad omar@mail.com Physics http://b.io\n"
    )
    ns = run_cell(STUDENTS)

    assert ns["students"] == {
        "Dana Levi": {"email": "dana@mail.com",
                      "courses": ["Math", "CS", "Art"], "link": "http://a.io"},
        "Omar Haddad": {"email": "omar@mail.com",
                        "courses": ["Physics"], "link": "http://b.io"},
    }
    assert ns["w"].options == ["", "Dana Levi", "Omar Haddad"]
    assert ns["w"].value == ""
    assert ns["form_box"].layout.display == "none"
    for field in ("fName", "lName", "email", "courses", "link"):
        assert ns[field].disabled is True
    assert ns["tvShow"].disabled is False


# 10 -----------------------------------------------------------------------
def test_students_cell_select_then_update_appends_record(run_cell, drive, fakes, capsys):
    path = drive / "students.txt"
    path.write_text("Dana Levi dana@mail.com Math,CS http://a.io\n")
    ns = run_cell(STUDENTS)

    # Select a student -> form is filled and shown.
    ns["w"].value = "Dana Levi"
    assert (ns["fName"].value, ns["lName"].value) == ("Dana", "Levi")
    assert ns["email"].value == "dana@mail.com"
    assert ns["courses"].value == "Math\nCS"
    assert ns["link"].value == "http://a.io"
    assert ns["form_box"].layout.display == "block"
    fakes.display.assert_called_with(ns["form_box"])
    assert ns["out"].clear_count == 1

    # Update -> a new record is appended and the form is hidden.
    ns["tvShow"].value = "  Friends  "
    ns["updateButton"].click()
    assert path.read_text().splitlines() == [
        "Dana Levi dana@mail.com Math,CS http://a.io",
        "Dana Levi dana@mail.com Math,CS http://a.io Friends",
    ]
    assert "Added: Dana Levi" in capsys.readouterr().out
    assert ns["form_box"].layout.display == "none"

    # Clearing the selection keeps the form hidden.
    ns["w"].value = "Dana Levi"
    ns["w"].value = ""
    assert ns["form_box"].layout.display == "none"
