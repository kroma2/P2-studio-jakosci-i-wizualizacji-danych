import matplotlib

matplotlib.use("Agg", force=True)

from pathlib import Path

import pandas as pd
import pytest

from src.charts import NAZWA_TYPU
from src.gui.app import StudioApp
from src.session import DataSession


@pytest.fixture(scope="module")
def _window():
    # Jedno okno na cały moduł: kolejne Tk() pod pytestem na Windowsie
    # gubi bibliotekę Tcl i rzuca tcl_findLibrary.
    window = StudioApp(show_dialogs=False, visible=False)
    try:
        yield window
    finally:
        window.root.destroy()


@pytest.fixture
def app(_window):
    _window.reset()
    yield _window


def combo_values(combo) -> list[str]:
    raw = combo.cget("values")
    if isinstance(raw, str):
        return [str(item) for item in combo.tk.splitlist(raw)]
    return [str(item) for item in raw]


def tree_rows(tree) -> list[tuple[str, ...]]:
    rows = []
    for item in tree.get_children():
        rows.append(tuple(str(value) for value in tree.item(item, "values")))
    return rows


def headings(tree) -> list[str]:
    return [str(tree.heading(column)["text"]) for column in tree["columns"]]


def write_profile_csv(path: Path) -> None:
    path.write_text("nazwa,wynik\nA,1\nA,1\nB,\nC,3\n", encoding="utf-8")


def write_other_csv(path: Path) -> None:
    path.write_text("miasto;wynik\nA;1\nB;2\nC;4\nD;8\n", encoding="utf-8")


def test_bad_file_before_any_load_leaves_the_window_open(app, tmp_path: Path) -> None:
    empty = tmp_path / "pusty.csv"
    empty.write_text("", encoding="utf-8")
    assert app.session is None
    assert app.load_path(empty) is False
    assert app.session is None
    assert app.root.winfo_exists() == 1
    assert str(app.kind.cget("state")) == "disabled"
    assert app.last_error is not None
    assert "Aplikacja nadal działa" in app.last_error


def test_bad_file_does_not_replace_a_loaded_dataset(app, tmp_path: Path) -> None:
    good = tmp_path / "dobre.csv"
    good.write_text("a,b\n1,2\n4,5\n", encoding="utf-8")
    assert app.load_path(good) is True
    kept = app.session
    columns_before = combo_values(app.column_x)

    empty = tmp_path / "pusty.csv"
    empty.write_text("", encoding="utf-8")
    header = tmp_path / "naglowek.csv"
    header.write_text("a,b\n", encoding="utf-8")
    binary = tmp_path / "binarny.csv"
    binary.write_bytes(b"\xff\xfe\x00\x01\x80")

    for path in (empty, header, binary, tmp_path / "nie_ma.csv", tmp_path):
        assert app.load_path(path) is False
        assert app.root.winfo_exists() == 1
        assert app.session is kept
        assert app.last_error is not None
        assert "Aplikacja nadal działa" in app.last_error
        assert combo_values(app.column_x) == columns_before
        assert app.path == good


def test_profile_preview_and_column_lists_follow_the_file(app, tmp_path: Path) -> None:
    path = tmp_path / "profil.csv"
    write_profile_csv(path)
    assert app.load_path(path) is True

    rows = tree_rows(app.profile_tree)
    assert [row[0] for row in rows] == ["nazwa", "wynik"]
    wynik = rows[1]
    assert wynik[2] == "1"
    assert wynik[3] == "25.00"
    assert wynik[4] == "2"
    assert "nazwa" in app.note_var.get()
    assert app.rows_var.get() == "Wiersze: 4"
    assert app.cols_var.get() == "Kolumny: 2"
    assert app.dup_var.get() == "Pełne duplikaty: 1"
    assert app.missing_var.get() == "Braki: 1 komórka"
    assert app.types_var.get() == "Liczbowe: 1, nieliczbowe: 1"
    assert "wynik" in app.stats_text.get("1.0", "end")
    assert "nazwa" not in app.stats_text.get("1.0", "end")

    assert headings(app.preview_tree) == ["nazwa", "wynik"]
    preview = tree_rows(app.preview_tree)
    assert preview[0] == ("A", "1")
    assert preview[2] == ("B", "")
    assert "4" in app.preview_note_var.get()

    assert combo_values(app.column_x) == ["wynik"]
    assert "nazwa" in app.chart_hint_var.get()
    assert list(app.coerce_list.get(0, "end")) == ["nazwa"]
    assert list(app.median_list.get(0, "end")) == ["wynik"]
    assert "4 wiersze" in app.last_message
    assert "2 kolumny" in app.last_message


def test_controls_refresh_when_the_dataset_changes(app, tmp_path: Path) -> None:
    first = tmp_path / "pierwszy.csv"
    first.write_text("dochod,wiek\n1,20\n2,30\n2,30\n4,40\n", encoding="utf-8")
    second = tmp_path / "drugi.csv"
    write_other_csv(second)

    assert app.load_path(first) is True
    assert set(combo_values(app.column_x)) == {"dochod", "wiek"}
    app.range_min_var.set("0")
    app.range_max_var.set("10")
    app.iqr_factor_var.set("3")

    assert app.load_path(second) is True
    assert [row[0] for row in tree_rows(app.profile_tree)] == ["miasto", "wynik"]
    assert headings(app.preview_tree) == ["miasto", "wynik"]
    assert combo_values(app.column_x) == ["wynik"]
    assert "dochod" not in combo_values(app.column_x)
    assert "dochod" not in combo_values(app.column_y)
    assert str(app.column_y.cget("state")) == "disabled"
    assert app.dup_var.get() == "Pełne duplikaty: 0"
    assert app.types_var.get() == "Liczbowe: 1, nieliczbowe: 1"
    assert second.name in app.path_var.get()
    assert first.name not in app.path_var.get()
    assert second.name in app.root.title()
    assert app.range_min_var.get() == ""
    assert app.range_max_var.get() == ""
    assert app.iqr_factor_var.get() == "1.5"
    assert "miasto" in app.note_var.get()
    assert list(app.coerce_list.get(0, "end")) == ["miasto"]

    app.kind.set(NAZWA_TYPU["bar"])
    app.update_chart_choices()
    assert "miasto" in combo_values(app.column_x)
    assert combo_values(app.column_y) == ["wynik"]
    message = app.check_chart()
    assert "Wybór jest poprawny" in message
    assert "miasto" in message and "wynik" in message

    app.kind.set(NAZWA_TYPU["correlation"])
    app.update_chart_choices()
    assert list(app.corr_list.get(0, "end")) == ["wynik"]
    assert "miasto" not in app.corr_list.get(0, "end")
    assert "dwóch" in app.chart_hint_var.get()

    assert app.load_path(first) is True
    assert [row[0] for row in tree_rows(app.profile_tree)] == ["dochod", "wiek"]
    assert set(app.corr_list.get(0, "end")) == {"dochod", "wiek"}
    assert "miasto" not in app.corr_list.get(0, "end")
    app.kind.set(NAZWA_TYPU["histogram"])
    app.update_chart_choices()
    assert set(combo_values(app.column_x)) == {"dochod", "wiek"}
    assert "miasto" not in combo_values(app.column_x)


def test_chart_kind_filters_columns_and_selection_is_visible(app, tmp_path: Path) -> None:
    path = tmp_path / "mix.csv"
    lines = ["krotka,liczba,stala"]
    for index in range(6):
        label = "a" if index % 2 == 0 else "b"
        lines.append(f"{label},{index},5")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert app.load_path(path) is True

    assert combo_values(app.column_x) == ["liczba"]
    assert "stala" not in combo_values(app.column_x)
    assert "krotka" not in combo_values(app.column_x)

    app.kind.set(NAZWA_TYPU["scatter"])
    app.update_chart_choices()
    assert str(app.column_y.cget("state")) == "readonly"
    assert "za mało" in app.chart_hint_var.get()

    app.kind.set(NAZWA_TYPU["bar"])
    app.update_chart_choices()
    assert "krotka" in combo_values(app.column_x)
    assert "stala" not in combo_values(app.column_x)
    assert combo_values(app.column_y) == ["liczba"]

    assert list(app.coerce_list.get(0, "end")) == ["krotka"]
    assert list(app.median_list.get(0, "end")) == ["liczba", "stala"]
    app.coerce_list.selection_set(0)
    app.on_coerce_select()
    assert app.coerce_hint_var.get() == "Do zamiany na liczby: krotka."


def test_parameter_checks_do_not_change_the_table(app, tmp_path: Path) -> None:
    path = tmp_path / "profil.csv"
    write_profile_csv(path)
    assert app.load_path(path) is True
    before = app.session.current.copy()
    audits = len(app.session.audit_log)

    app.range_min_var.set("0")
    app.range_max_var.set("2")
    message = app.check_range()
    assert message == (
        "Reguła zakresu dla wynik (od 0 do 2): 1 rekord poza zakresem. "
        "Dane nie zostały zmienione."
    )
    app.iqr_factor_var.set("1,5")
    iqr = app.check_iqr()
    assert "IQR" in iqr
    assert "nie zostały zmienione" in iqr
    chart = app.check_chart()
    assert "Wybór jest poprawny" in chart
    assert "wynik" in chart

    app.range_min_var.set("9")
    app.range_max_var.set("1")
    assert "Dolna granica" in app.check_range()
    app.iqr_factor_var.set("0")
    assert "dodatnie" in app.check_iqr()
    app.iqr_factor_var.set("x")
    assert "liczbą" in app.check_iqr()

    app.kind.set(NAZWA_TYPU["scatter"])
    app.update_chart_choices()
    app.column_x.set("wynik")
    app.column_y.set("wynik")
    assert "ta sama kolumna" in app.check_chart() or "za mało" in app.check_chart()

    pd.testing.assert_frame_equal(before, app.session.current)
    assert len(app.session.audit_log) == audits
    assert app.root.winfo_exists() == 1


def test_choose_file_loads_and_cancel_keeps_rows(app, tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "a.csv"
    path.write_text("a,b\n1,2\n3,5\n", encoding="utf-8")
    monkeypatch.setattr(
        "src.gui.app.filedialog.askopenfilename",
        lambda **_kwargs: str(path),
    )
    app.choose_file()
    assert list(app.session.current.columns) == ["a", "b"]
    assert len(app.session.current) == 2

    monkeypatch.setattr("src.gui.app.filedialog.askopenfilename", lambda **_kwargs: "")
    app.choose_file()
    assert len(app.session.current) == 2
    assert "Nie wybrano pliku" in app.last_message
    assert app.last_error is None


def test_unexpected_reader_error_does_not_destroy_the_window(app, tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "x.csv"
    path.write_text("a\n1\n", encoding="utf-8")

    def boom(_path: Path) -> DataSession:
        raise RuntimeError("disk")

    monkeypatch.setattr(DataSession, "from_csv", boom)
    assert app.load_path(path) is False
    assert app.root.winfo_exists() == 1
    assert app.session is None
    assert app.last_error is not None
    assert "Aplikacja nadal działa" in app.last_error


def test_session_lives_on_the_window_not_the_module(app, tmp_path: Path) -> None:
    import src.gui.app as module

    path = tmp_path / "a.csv"
    path.write_text("a,b\n1,2\n3,4\n", encoding="utf-8")
    assert app.load_path(path) is True
    for value in vars(module).values():
        assert not isinstance(value, DataSession)
    assert isinstance(app.session, DataSession)


def test_reference_housing_file_filters_text_columns(app) -> None:
    housing = Path(__file__).resolve().parents[1] / "california_housing_projekt2.csv"
    if not housing.exists():
        pytest.skip("Brak pliku referencyjnego.")
    assert app.load_path(housing) is True
    assert app.root.winfo_exists() == 1
    assert len(app.session.current) > 1000
    assert app.rows_var.get() == f"Wiersze: {len(app.session.current)}"
    names = [row[0] for row in tree_rows(app.profile_tree)]
    assert names[0] == "MedInc"
    assert "AveRooms" in names
    assert "MedInc" not in combo_values(app.column_x)
    assert "AveRooms" in combo_values(app.column_x)
    assert "MedInc" in app.note_var.get()
    assert "MedInc" in app.chart_hint_var.get()
    assert "MedInc" in app.coerce_list.get(0, "end")
    assert "AveRooms" in app.median_list.get(0, "end")
    assert "AveRooms" not in app.coerce_list.get(0, "end")
