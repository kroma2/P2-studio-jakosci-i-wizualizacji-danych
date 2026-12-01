import ast
from pathlib import Path

import matplotlib

matplotlib.use("Agg", force=True)

import pandas as pd

from src.gui.logic import (
    chart_hint,
    chart_x_options,
    chart_y_options,
    correlation_columns,
    format_bounds,
    kind_from_label,
    load_error_message,
    median_hint,
    numeric_columns,
    parse_user_float,
    polish_count,
    profile_rows,
    summarize,
    text_columns,
)
from src.session import DataSession


def mixed_frame() -> pd.DataFrame:
    rows = 20
    return pd.DataFrame(
        {
            "stala": [1] * rows,
            "liczba": list(range(rows)),
            "krotka": ["a", "b"] * (rows // 2),
            "dluga": [f"k{i}" for i in range(rows)],
        }
    )


def test_chart_lists_keep_only_fitting_columns() -> None:
    frame = mixed_frame()
    assert chart_x_options(frame, "histogram") == ["liczba"]
    assert chart_y_options(frame, "histogram") == []
    assert chart_x_options(frame, "box") == ["liczba"]
    assert "krotka" in chart_x_options(frame, "bar")
    assert "liczba" in chart_x_options(frame, "bar")
    assert "dluga" not in chart_x_options(frame, "bar")
    assert "stala" not in chart_x_options(frame, "bar")
    assert chart_y_options(frame, "bar") == ["liczba"]
    assert correlation_columns(frame) == ["liczba"]
    assert numeric_columns(frame) == ["stala", "liczba"]
    assert text_columns(frame) == ["krotka", "dluga"]
    assert "Pominięte" in chart_hint(frame, "histogram")
    assert "krotka" in chart_hint(frame, "histogram")


def test_profile_rows_and_summary_use_the_session_profile() -> None:
    session = DataSession(
        pd.DataFrame({"nazwa": ["A", "A", "B", "C"], "wynik": [1, 1, None, 3]})
    )
    rows = profile_rows(session.profile())
    assert rows[0][0] == "nazwa"
    assert rows[0][2] == "0"
    assert rows[0][4] == "3"
    assert rows[1][0] == "wynik"
    assert rows[1][2] == "1"
    assert rows[1][3] == "25.00"
    assert rows[1][4] == "2"
    facts = summarize(session.current)
    assert facts.rows == 4
    assert facts.columns == 2
    assert facts.duplicate_rows == 1
    assert facts.missing_cells == 1
    assert facts.numeric_count == 1
    assert facts.text_count == 1


def test_load_messages_tell_what_to_fix_and_that_the_app_stays_open() -> None:
    samples = [
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"),
        pd.errors.EmptyDataError("empty"),
        pd.errors.ParserError("bad"),
        PermissionError(13, "odmowa", "plik.csv"),
        FileNotFoundError("plik.csv"),
        IsADirectoryError("katalog"),
        OSError("dysk"),
        ValueError("Plik nie zawiera danych."),
        RuntimeError("disk"),
    ]
    for exc in samples:
        message = load_error_message(exc)
        assert "Aplikacja nadal działa" in message
    assert "UTF-8" in load_error_message(samples[0])
    assert "przecink" in load_error_message(samples[2])
    assert "wiersz" in load_error_message(samples[7])


def test_user_numbers_accept_a_comma_and_reject_empty_or_text() -> None:
    assert parse_user_float(" 1,5 ", "Współczynnik") == 1.5
    assert parse_user_float("", "Dolna granica") is None
    assert format_bounds(0, 2) == "od 0 do 2"
    assert format_bounds(None, 10) == "do 10"
    try:
        parse_user_float("abc", "Dolna granica")
    except ValueError as exc:
        assert "liczbą" in str(exc)
    else:
        raise AssertionError("Tekst powinien zostać odrzucony.")
    try:
        parse_user_float("0", "Współczynnik IQR", required=True, positive=True)
    except ValueError as exc:
        assert "dodatnie" in str(exc)
    else:
        raise AssertionError("Zero powinno zostać odrzucone.")


def test_polish_counts_and_chart_labels() -> None:
    assert polish_count(1, "wiersz", "wiersze", "wierszy") == "1 wiersz"
    assert polish_count(2, "wiersz", "wiersze", "wierszy") == "2 wiersze"
    assert polish_count(5, "wiersz", "wiersze", "wierszy") == "5 wierszy"
    assert polish_count(12, "kolumna", "kolumny", "kolumn") == "12 kolumn"
    assert polish_count(22, "kolumna", "kolumny", "kolumn") == "22 kolumny"
    assert kind_from_label("Histogram") == "histogram"
    assert kind_from_label("Korelacja") == "correlation"
    try:
        kind_from_label("Koło")
    except ValueError as exc:
        assert "Histogram" in str(exc)
    else:
        raise AssertionError("Nieznany rodzaj powinien zostać odrzucony.")


def test_median_hint_names_only_numeric_gaps() -> None:
    frame = pd.DataFrame({"opis": ["a", None, "b"], "wynik": [1.0, None, 3.0]})
    hint = median_hint(frame)
    assert "wynik" in hint
    assert "opis" not in hint


def test_gui_sources_have_no_global_keyword() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "gui"
    for path in root.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert not any(isinstance(node, (ast.Global, ast.Nonlocal)) for node in ast.walk(tree))
