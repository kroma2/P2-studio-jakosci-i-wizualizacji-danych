"""Czyste funkcje okna: profil, poprawne kolumny i komunikaty.

Nie tworzą widżetów i nie trzymają sesji.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Integral, Real

import pandas as pd

from src.charts import (
    KINDS,
    MAX_BAR_LEVELS,
    MAX_CORRELATION_COLUMNS,
    NAZWA_TYPU,
    PAIR,
    SINGLE,
)

PREVIEW_LIMIT = 25

CHART_LABELS: tuple[tuple[str, str], ...] = tuple(
    (kind, NAZWA_TYPU[kind]) for kind in KINDS
)


@dataclass(frozen=True)
class DataFacts:
    """Liczby pokazywane nad kartami, liczone z aktualnej tabeli."""

    rows: int
    columns: int
    duplicate_rows: int
    missing_cells: int
    numeric_count: int
    text_count: int


def polish_count(count: int, one: str, few: str, many: str) -> str:
    """Polska odmiana: 1 wiersz, 2 wiersze, 5 wierszy, 12 wierszy."""
    number = int(count)
    if number == 1:
        word = one
    elif 10 <= number % 100 <= 20:
        word = many
    elif number % 10 in (2, 3, 4):
        word = few
    else:
        word = many
    return f"{number} {word}"


def kind_from_label(label: str) -> str:
    """Zamień nazwę z listy rodzaju wykresu na klucz używany w kodzie."""
    for kind, name in CHART_LABELS:
        if name == label:
            return kind
    choices = ", ".join(name for _, name in CHART_LABELS)
    raise ValueError(f"Nieznany rodzaj wykresu: {label}. Wybierz: {choices}.")


def summarize(frame: pd.DataFrame) -> DataFacts:
    """Podsumowanie zbioru do paska nad kartami."""
    numeric = numeric_columns(frame)
    return DataFacts(
        rows=int(len(frame)),
        columns=int(len(frame.columns)),
        duplicate_rows=int(frame.duplicated().sum()),
        missing_cells=int(frame.isna().sum().sum()),
        numeric_count=len(numeric),
        text_count=int(len(frame.columns)) - len(numeric),
    )


def profile_rows(profile: pd.DataFrame) -> list[tuple[str, str, str, str, str]]:
    """Wiersze tabeli profilu: nazwa, typ, braki, procent, unikalne."""
    rows: list[tuple[str, str, str, str, str]] = []
    for name, row in profile.iterrows():
        rows.append(
            (
                str(name),
                str(row["dtype"]),
                str(int(row["missing"])),
                f"{float(row['missing_pct']):.2f}",
                str(int(row["unique"])),
            )
        )
    return rows


def describe_text(frame: pd.DataFrame) -> str:
    """Statystyki opisowe tylko kolumn, które już są liczbowe."""
    numeric = frame.select_dtypes(include="number")
    if numeric.empty:
        return (
            "Brak kolumn liczbowych.\n"
            "Statystyki opisowe pojawią się, gdy w zbiorze będą liczby."
        )
    return numeric.describe().round(4).to_string()


def preview_table(
    frame: pd.DataFrame,
    limit: int = PREVIEW_LIMIT,
) -> tuple[list[str], list[list[str]]]:
    """Nagłówki i pierwsze wiersze podglądu, już jako tekst do tabeli."""
    columns = _names(frame)
    rows: list[list[str]] = []
    for record in frame.head(limit).itertuples(index=False, name=None):
        rows.append([cell_text(value) for value in record])
    return columns, rows


def preview_note(total: int, shown: int) -> str:
    """Jedno zdanie nad podglądem."""
    word = "wiersza" if int(total) == 1 else "wierszy"
    return f"Podgląd: {int(shown)} z {int(total)} {word}."


def text_column_note(frame: pd.DataFrame) -> str:
    """Zdanie pod profilem o kolumnach, których nie ma na listach liczbowych."""
    names = text_columns(frame)
    if not names:
        return "Wszystkie kolumny mają typ liczbowy i mogą wejść do reguł liczbowych."
    return (
        "Kolumny nieliczbowe: "
        + _short_list(names)
        + ". Nie ma ich przy histogramie, wykresie punktowym, pudełkowym, "
        "korelacji, medianie ani IQR."
    )


def numeric_columns(frame: pd.DataFrame) -> list[str]:
    """Kolumny o typie liczbowym, także stałe. Do mediany, zakresu i IQR."""
    return [name for name in _names(frame) if _is_numeric(frame, name)]


def text_columns(frame: pd.DataFrame) -> list[str]:
    """Kolumny, które nie są liczbowe. Do zamiany tekstu na liczby."""
    return [name for name in _names(frame) if not _is_numeric(frame, name)]


def chart_x_options(frame: pd.DataFrame, kind: str) -> list[str]:
    """Kolumny, które mogą być pierwszą osią albo jedyną kolumną wykresu."""
    _require_kind(kind)
    if kind == "correlation":
        return []
    if kind == "bar":
        return _bar_x(frame)
    return _varying_numeric(frame)


def chart_y_options(frame: pd.DataFrame, kind: str) -> list[str]:
    """Druga oś. Pusta, gdy wykres używa jednej kolumny albo listy korelacji."""
    _require_kind(kind)
    if kind in SINGLE or kind == "correlation":
        return []
    return _varying_numeric(frame)


def correlation_columns(frame: pd.DataFrame) -> list[str]:
    """Kolumny liczbowe, które naprawdę się zmieniają."""
    return _varying_numeric(frame)


def chart_hint(frame: pd.DataFrame, kind: str) -> str:
    """Krótka podpowiedź, dlaczego lista kolumn wygląda tak, a nie inaczej."""
    _require_kind(kind)
    title = NAZWA_TYPU[kind]
    if kind == "correlation":
        options = correlation_columns(frame)
        if len(options) < 2:
            return (
                f"{title} potrzebuje co najmniej dwóch kolumn liczbowych "
                "z różnymi wartościami. W tym zbiorze tyle ich nie ma."
            )
        return (
            f"{title}: zaznacz co najmniej dwie kolumny liczbowe, "
            f"najwyżej {MAX_CORRELATION_COLUMNS}. "
            "Współczynnik nie jest przyczyną."
        )

    x_options = chart_x_options(frame, kind)
    y_options = chart_y_options(frame, kind)
    if kind in SINGLE:
        if not x_options:
            return (
                f"{title} używa jednej kolumny liczbowej, która ma co najmniej "
                "dwie różne wartości. W tym zbiorze takiej kolumny nie ma."
            )
        skipped = [name for name in _names(frame) if name not in set(x_options)]
        text = (
            f"{title}: wybierz jedną kolumnę liczbową. "
            f"Dostępne: {', '.join(x_options)}."
        )
        if skipped:
            text += " Pominięte: " + _short_list(skipped) + "."
        return text
    if kind == "bar":
        if not x_options or not y_options:
            return (
                "Wykres słupkowy potrzebuje osi X (liczba albo kategoria o niewielu poziomach) "
                "oraz liczbowej osi Y. W tym zbiorze brakuje którejś z nich."
            )
        return (
            "Oś X jest liczbowa albo krótka kategoria. Oś Y jest liczbowa. "
            "Wybierz dwie różne kolumny."
        )
    if len(x_options) < 2:
        return (
            "Wykres punktowy potrzebuje dwóch różnych kolumn liczbowych. "
            "W tym zbiorze jest za mało takich kolumn."
        )
    return (
        "Wykres punktowy: wybierz dwie różne kolumny liczbowe. "
        "Współwystępowanie nie oznacza przyczyny."
    )


def coerce_hint(frame: pd.DataFrame) -> str:
    """Podpowiedź przy liście kolumn tekstowych."""
    names = text_columns(frame)
    if not names:
        return "Wszystkie kolumny są liczbowe. Nie ma tekstu do zamiany na liczby."
    return (
        "Te kolumny nie są liczbowe: "
        + _short_list(names)
        + ". Zaznacz te, które chcesz później zamienić na liczby."
    )


def median_hint(frame: pd.DataFrame) -> str:
    """Podpowiedź przy liście kolumn, które mediana może uzupełnić."""
    numbers = numeric_columns(frame)
    if not numbers:
        return "Brak kolumn liczbowych. Mediana nie ma czego uzupełnić."
    gaps = []
    for name in numbers:
        missing = int(frame[name].isna().sum())
        if missing:
            gaps.append(f"{name} ({missing})")
    if not gaps:
        return "Kolumny liczbowe nie mają braków. Nie ma czego uzupełniać medianą."
    return (
        "Braki w kolumnach liczbowych: "
        + _short_list(gaps)
        + ". Zaznacz te, które chcesz uzupełnić medianą."
    )


def format_bounds(minimum: float | None, maximum: float | None) -> str:
    """Zakres do zdania o regule."""
    if minimum is None and maximum is None:
        return "bez granic"
    if minimum is None:
        return f"do {maximum:g}"
    if maximum is None:
        return f"od {minimum:g}"
    return f"od {minimum:g} do {maximum:g}"


def parse_user_float(
    raw: str,
    label: str,
    *,
    required: bool = False,
    positive: bool = False,
) -> float | None:
    """Liczba z pola tekstowego. Przyjmuje kropkę i przecinek."""
    text = raw.strip().replace(",", ".")
    if not text:
        if required:
            raise ValueError(f"{label} jest puste. Wpisz liczbę, np. 1.5.")
        return None
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"{label} musi być liczbą. Wpisz np. 1.5 albo 1,5.") from None
    if not math.isfinite(value):
        raise ValueError(f"{label} musi być zwykłą liczbą. Wpisz np. 1.5.")
    if positive and value <= 0:
        raise ValueError(f"{label} musi być dodatnie. Wpisz np. 1.5.")
    return value


def load_error_message(exc: BaseException) -> str:
    """Komunikat po nieudanym wczytaniu. Mówi, co poprawić, i że okno zostaje."""
    if isinstance(exc, UnicodeError):
        return (
            "Nie udało się odczytać kodowania pliku. "
            "Zapisz CSV jako UTF-8 i wczytaj go ponownie. "
            "Aplikacja nadal działa."
        )
    if isinstance(exc, pd.errors.EmptyDataError):
        return (
            "Plik jest pusty. Wybierz CSV, w którym jest nagłówek i co najmniej jeden wiersz. "
            "Aplikacja nadal działa."
        )
    if isinstance(exc, pd.errors.ParserError):
        return (
            "Nie udało się rozdzielić wierszy CSV. "
            "Sprawdź, czy plik używa przecinka albo średnika i czy wiersze mają tyle samo pól. "
            "Aplikacja nadal działa."
        )
    if isinstance(exc, PermissionError):
        return (
            "Brak dostępu do pliku. Zamknij go w innym programie i wczytaj ponownie. "
            "Aplikacja nadal działa."
        )
    if isinstance(exc, FileNotFoundError):
        return "Nie ma takiego pliku. Wybierz CSV jeszcze raz. Aplikacja nadal działa."
    if isinstance(exc, IsADirectoryError):
        return "To jest folder, nie plik CSV. Wskaż plik. Aplikacja nadal działa."
    if isinstance(exc, OSError):
        detail = exc.strerror or "błąd odczytu"
        return (
            f"Nie można otworzyć pliku ({detail}). "
            "Sprawdź, czy plik istnieje i czy masz do niego dostęp. "
            "Aplikacja nadal działa."
        )
    if isinstance(exc, ValueError):
        text = str(exc).strip() or "Plik nie zawiera danych."
        if not text.endswith("."):
            text += "."
        return f"{text} Wybierz CSV z nagłówkiem i wierszami. Aplikacja nadal działa."
    return (
        "Tego pliku nie udało się wczytać jako CSV. "
        "Użyj pliku tekstowego z przecinkiem albo średnikiem. "
        "Aplikacja nadal działa."
    )


def save_error_message(exc: BaseException) -> str:
    """Komunikat po nieudanym zapisie. Mówi, co poprawić, i że zbiór zostaje."""
    if isinstance(exc, IsADirectoryError):
        return (
            "To jest folder, nie plik. Wybierz nazwę pliku. "
            "Zbiór w oknie zostaje."
        )
    if isinstance(exc, PermissionError):
        return (
            "Brak uprawnień do zapisu. Zamknij plik w innym programie "
            "albo wybierz inne miejsce. Zbiór w oknie zostaje."
        )
    if isinstance(exc, OSError):
        detail = exc.strerror or "błąd zapisu"
        return (
            f"Nie udało się zapisać pliku ({detail}). "
            "Wybierz inną ścieżkę. Zbiór w oknie zostaje."
        )
    return (
        "Nie udało się zapisać pliku. Wybierz inną ścieżkę. "
        "Zbiór w oknie zostaje."
    )


def cell_text(value: object) -> str:
    """Jedna komórka podglądu. Brak zostaje pustym miejscem."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return str(value)
    try:
        if bool(pd.isna(value)):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, Integral):
        return str(int(value))
    if isinstance(value, Real):
        number = float(value)
        if number.is_integer():
            return str(int(number))
        return f"{number:.6g}"
    return str(value)


def _names(frame: pd.DataFrame) -> list[str]:
    return [str(name) for name in frame.columns]


def _is_numeric(frame: pd.DataFrame, column: str) -> bool:
    return bool(pd.api.types.is_numeric_dtype(frame[column]))


def _varying(frame: pd.DataFrame, column: str) -> bool:
    return int(frame[column].nunique(dropna=True)) >= 2


def _varying_numeric(frame: pd.DataFrame) -> list[str]:
    return [name for name in numeric_columns(frame) if _varying(frame, name)]


def _bar_x(frame: pd.DataFrame) -> list[str]:
    options: list[str] = []
    for name in _names(frame):
        levels = int(frame[name].nunique(dropna=True))
        if levels < 2:
            continue
        if _is_numeric(frame, name) or levels <= MAX_BAR_LEVELS:
            options.append(name)
    return options


def _require_kind(kind: str) -> None:
    if kind not in KINDS:
        choices = ", ".join(NAZWA_TYPU[item] for item in KINDS)
        raise ValueError(f"Nieznany rodzaj wykresu. Wybierz: {choices}.")


def _short_list(names: list[str], limit: int = 6) -> str:
    if len(names) <= limit:
        return ", ".join(names)
    head = ", ".join(names[:limit])
    return f"{head} i {len(names) - limit} innych"


def needs_two_axes(kind: str) -> bool:
    """Czy wykres punktowy albo słupkowy chce dwóch różnych kolumn."""
    return kind in PAIR
