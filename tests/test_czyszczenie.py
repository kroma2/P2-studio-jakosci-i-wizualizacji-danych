from pathlib import Path

import pandas as pd

from src.session import DataSession, outlier_flag_name

DANE = Path(__file__).resolve().parents[1] / "dane"


def steps(session: DataSession) -> None:
    session.drop_exact_duplicates()
    session.coerce_to_numeric(["wynik"])
    session.fill_numeric_median(["wynik"])


def trace(session: DataSession) -> list[tuple[str, int, int, int]]:
    return [
        (entry.operation, entry.affected, entry.rows_before, entry.rows_after)
        for entry in session.audit_log
    ]


def test_comma_and_semicolon_files_load_expected_shapes() -> None:
    comma = DataSession.from_csv(DANE / "przecinek.csv")
    assert list(comma.current.columns) == ["nazwa", "wynik", "inna"]
    assert len(comma.current) == 5
    assert int(comma.current.duplicated().sum()) == 1

    semicolon = DataSession.from_csv(DANE / "srednik.csv")
    assert list(semicolon.current.columns) == ["miasto", "wynik"]
    assert len(semicolon.current) == 4
    assert int(semicolon.current["wynik"].sum()) == 15


def test_missing_strategies_touch_only_the_chosen_column_and_repeat() -> None:
    first = DataSession.from_csv(DANE / "przecinek.csv")
    second = DataSession.from_csv(DANE / "przecinek.csv")
    steps(first)
    steps(second)

    assert first.current["wynik"].tolist() == [1.0, 2.0, 2.0, 3.0]
    assert first.current["inna"].tolist() == [5, 7, 8, 6]
    assert first.current["nazwa"].tolist() == ["A", "B", "C", "D"]
    assert int(first.current["wynik"].isna().sum()) == 0
    pd.testing.assert_frame_equal(first.current, second.current)
    assert trace(first) == trace(second)
    assert trace(first) == [
        ("drop_exact_duplicates", 1, 5, 4),
        ("coerce_to_numeric", 1, 4, 4),
        ("fill_numeric_median", 2, 4, 4),
    ]


def test_drop_missing_is_the_second_strategy_and_keeps_other_columns() -> None:
    session = DataSession.from_csv(DANE / "przecinek.csv")
    session.drop_exact_duplicates()
    session.coerce_to_numeric(["wynik"])
    removed = session.drop_rows_with_missing(["wynik"])
    assert removed == 2
    assert session.current["wynik"].tolist() == [1.0, 3.0]
    assert session.current["inna"].tolist() == [5, 6]
    assert session.current["nazwa"].tolist() == ["A", "D"]
    assert session.audit_log[-1].rows_before == 4
    assert session.audit_log[-1].rows_after == 2


def test_range_stays_until_the_user_drops_rows() -> None:
    session = DataSession.from_csv(DANE / "zakres.csv")
    before = session.current.copy()
    mask = session.range_mask("pomiar", 0, 10)
    assert int(mask.sum()) == 2
    pd.testing.assert_frame_equal(before, session.current)
    assert session.audit_log == []

    removed = session.drop_outside_range("pomiar", 0, 10)
    assert removed == 2
    assert session.current["pomiar"].tolist() == [1, 2, 3, 4, 5]
    assert session.current["obok"].tolist() == ["a", "b", "c", "d", "e"]
    assert "pomiar" in session.audit_log[-1].message
    assert session.audit_log[-1].affected == 2


def test_iqr_mark_keeps_rows_and_drop_removes_only_flagged_ones() -> None:
    session = DataSession.from_csv(DANE / "zakres.csv")
    mask = session.iqr_mask("pomiar", 1.5)
    flagged = int(mask.sum())
    assert flagged >= 1
    count = session.mark_iqr_outliers("pomiar", 1.5)
    flag = outlier_flag_name("pomiar")
    assert count == flagged
    assert len(session.current) == 7
    assert int(session.current[flag].sum()) == flagged
    assert session.current["obok"].tolist() == ["a", "b", "c", "d", "e", "f", "g"]

    fresh = DataSession.from_csv(DANE / "zakres.csv")
    removed = fresh.drop_iqr_outliers("pomiar", 1.5)
    assert removed == flagged
    assert len(fresh.current) == 7 - flagged
    kept = session.current.loc[session.current[flag] == 0, "obok"].tolist()
    assert fresh.current["obok"].tolist() == kept


def test_restore_returns_the_raw_table_and_the_report_names_each_step() -> None:
    session = DataSession.from_csv(DANE / "przecinek.csv")
    raw = session.raw.copy()
    steps(session)
    session.reset()
    pd.testing.assert_frame_equal(session.current, raw)
    report = session.audit_report("przecinek.csv")
    assert "Plik: przecinek.csv" in report
    assert "Wiersze surowe: 5" in report
    assert "Wiersze aktualne: 5" in report
    assert "Usunięto dokładne duplikaty: 1" in report
    assert "Przywrócono dane do stanu początkowego." in report
    assert "parametry:" in report


def test_median_of_an_empty_numeric_column_fills_nothing() -> None:
    session = DataSession(
        pd.DataFrame({"wynik": [float("nan"), float("nan")], "inna": [1.0, 2.0]})
    )
    filled = session.fill_numeric_median(["wynik"])
    assert filled == 0
    assert session.current["wynik"].isna().all()
    assert session.current["inna"].tolist() == [1, 2]
    assert session.audit_log[-1].affected == 0
