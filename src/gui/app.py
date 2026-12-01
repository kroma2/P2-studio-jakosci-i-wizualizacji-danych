"""Okno Tkinter/ttk: wczytanie CSV, profil i wybór kolumn.

Sesja jest polem tego obiektu. Moduł nie trzyma tabeli.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import pandas as pd

from src.charts import NAZWA_TYPU, build_figure
from src.gui.logic import (
    CHART_LABELS,
    DataFacts,
    chart_hint,
    chart_x_options,
    chart_y_options,
    coerce_hint,
    correlation_columns,
    describe_text,
    format_bounds,
    kind_from_label,
    load_error_message,
    median_hint,
    needs_two_axes,
    numeric_columns,
    parse_user_float,
    polish_count,
    preview_note,
    preview_table,
    profile_rows,
    summarize,
    text_column_note,
    text_columns,
)
from src.session import DataSession

PROFILE_COLUMNS = (
    ("kolumna", "Kolumna", 170, "w", True),
    ("typ", "Typ", 110, "w", False),
    ("braki", "Braki", 80, "e", False),
    ("braki_pct", "Braki %", 90, "e", False),
    ("unikalne", "Unikalne", 100, "e", False),
)


class StudioApp:
    """Okno studia danych.

    `session` wskazuje bieżący zbiór. Po błędnym pliku zostaje poprzednia sesja,
    a okno się nie zamyka. Listy kolumn budujemy od nowa przy każdym wczytaniu.
    """

    def __init__(self, *, show_dialogs: bool = True, visible: bool = True) -> None:
        self.show_dialogs = show_dialogs
        self.session: DataSession | None = None
        self.path: Path | None = None
        self.last_message = ""
        self.last_error: str | None = None
        self._coerce_hint_base = ""
        self._median_hint_base = ""

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Studio jakości i wizualizacji danych")
        self.root.geometry("1100x760+40+20")
        self.root.minsize(980, 640)

        self._init_vars()
        self._init_style()
        self._build()
        self._disable_until_load()
        self._set_status("Wczytaj plik CSV, żeby zobaczyć profil i wybrać kolumny.")
        self.root.bind("<Control-o>", self._on_open_shortcut)
        self.root.bind("<Control-O>", self._on_open_shortcut)
        if visible:
            self.root.deiconify()

    def run(self) -> None:
        """Pokaż okno i czekaj na użytkownika."""
        self.root.deiconify()
        self.root.mainloop()

    def choose_file(self) -> None:
        """Okno wyboru pliku. Anulowanie zostawia dotychczasowy zbiór."""
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="Wybierz plik CSV",
            initialdir=self._browse_dir(),
            filetypes=(
                ("Pliki CSV", "*.csv"),
                ("Wszystkie pliki", "*.*"),
            ),
        )
        if not selected:
            if self.session is None:
                self._set_status("Nie wybrano pliku. Wskaż CSV, żeby zobaczyć profil.")
            else:
                self._set_status("Nie wybrano pliku. Zostaje poprzedni zbiór.")
            return
        self.load_path(selected)

    def load_path(self, path: Path | str) -> bool:
        """Wczytaj CSV do nowej sesji. Przy błędzie okno i poprzednie dane zostają."""
        if not str(path).strip():
            self._alert_load_failure(
                "Nie podano ścieżki. Wybierz plik CSV. Aplikacja nadal działa."
            )
            return False

        file_path = Path(path)
        if file_path.is_dir():
            self._alert_load_failure(load_error_message(IsADirectoryError(str(file_path))))
            return False
        if not file_path.exists():
            self._alert_load_failure(load_error_message(FileNotFoundError(str(file_path))))
            return False

        try:
            session = DataSession.from_csv(file_path)
        except Exception as exc:
            self._alert_load_failure(load_error_message(exc))
            return False

        self.session = session
        self.path = file_path
        facts = self._show_session()
        self.root.title(f"Studio jakości i wizualizacji danych - {file_path.name}")
        self._set_status(
            f"Wczytano {file_path.name}: "
            f"{polish_count(facts.rows, 'wiersz', 'wiersze', 'wierszy')}, "
            f"{polish_count(facts.columns, 'kolumna', 'kolumny', 'kolumn')}. "
            "Profil i listy kolumn dotyczą tego zbioru."
        )
        return True

    def update_chart_choices(self) -> None:
        """Ustaw listy kolumn wykresu według rodzaju i aktualnej tabeli."""
        if self.session is None:
            return
        frame = self.session.current
        try:
            kind = kind_from_label(self.kind.get())
        except ValueError as exc:
            self._set_status(str(exc), error=True)
            return

        x_options = chart_x_options(frame, kind)
        y_options = chart_y_options(frame, kind)
        self._set_combo(self.column_x, x_options, self.column_x.get())
        self._set_combo(self.column_y, y_options, self.column_y.get())
        if needs_two_axes(kind):
            self._separate_axes(x_options, y_options)

        if kind == "correlation":
            options = correlation_columns(frame)
            self._set_list(self.corr_list, options)
            self._select_first(self.corr_list, 2)
            self._set_correlation_visible(True)
        else:
            self._set_list(self.corr_list, [])
            self._set_correlation_visible(False)
        self.chart_hint_var.set(chart_hint(frame, kind))

    def check_chart(self) -> str:
        """Sprawdź, czy zaznaczone kolumny nadają się do wybranego wykresu."""
        if self.session is None:
            return self._problem("Najpierw wczytaj plik CSV.")
        try:
            kind = kind_from_label(self.kind.get())
        except ValueError as exc:
            return self._problem(str(exc))

        if kind == "correlation":
            columns = self._selected(self.corr_list)
        elif needs_two_axes(kind):
            columns = [self.column_x.get().strip(), self.column_y.get().strip()]
        else:
            columns = [self.column_x.get().strip()]
        columns = [name for name in columns if name]

        needed = 2 if kind == "correlation" or needs_two_axes(kind) else 1
        if len(columns) < needed:
            return self._problem(
                f"{NAZWA_TYPU[kind]} nie ma kompletu kolumn. "
                "Wybierz je z list albo wczytaj zbiór, w którym takie kolumny są."
            )

        try:
            figure = build_figure(self.session.current, kind, columns)
        except ValueError as exc:
            return self._problem(str(exc))
        figure.clear()
        names = ", ".join(columns)
        return self._ok(f"Wybór jest poprawny. {NAZWA_TYPU[kind]} może użyć kolumn: {names}.")

    def check_range(self) -> str:
        """Policz rekordy poza zakresem. Tabeli nie zmienia."""
        ready = self._ready_numeric_column(self.range_column, "reguły zakresu")
        if ready is None:
            return self.last_message
        session, column = ready
        try:
            minimum = parse_user_float(self.range_min_var.get(), "Dolna granica")
            maximum = parse_user_float(self.range_max_var.get(), "Górna granica")
            mask = session.range_mask(column, minimum, maximum)
        except ValueError as exc:
            return self._problem(str(exc))
        count = polish_count(int(mask.sum()), "rekord", "rekordy", "rekordów")
        message = (
            f"Reguła zakresu dla {column} ({format_bounds(minimum, maximum)}): "
            f"{count} poza zakresem. Dane nie zostały zmienione."
        )
        self.range_hint_var.set(message)
        return self._ok(message)

    def check_iqr(self) -> str:
        """Opisz granice IQR. Tabeli nie zmienia."""
        ready = self._ready_numeric_column(self.iqr_column, "reguły IQR")
        if ready is None:
            return self.last_message
        session, column = ready
        try:
            factor = parse_user_float(
                self.iqr_factor_var.get(),
                "Współczynnik IQR",
                required=True,
                positive=True,
            )
            message = session.describe_iqr(column, float(factor))
        except ValueError as exc:
            return self._problem(str(exc))
        self.iqr_hint_var.set(message)
        return self._ok(message)

    def on_coerce_select(self, _event: object = None) -> None:
        """Pokaż, które kolumny tekstowe są zaznaczone."""
        self._show_list_selection(
            self.coerce_list,
            self.coerce_hint_var,
            self._coerce_hint_base,
            "Do zamiany na liczby",
        )

    def on_median_select(self, _event: object = None) -> None:
        """Pokaż, które kolumny liczbowe są zaznaczone do mediany."""
        self._show_list_selection(
            self.median_list,
            self.median_hint_var,
            self._median_hint_base,
            "Do uzupełnienia medianą",
        )

    def on_correlation_select(self, _event: object = None) -> None:
        """Dopisz zaznaczone kolumny do podpowiedzi korelacji."""
        if self.session is None:
            return
        base = chart_hint(self.session.current, "correlation")
        names = self._selected(self.corr_list)
        if not names:
            self.chart_hint_var.set(base)
            return
        self.chart_hint_var.set(base + " Zaznaczone: " + ", ".join(names) + ".")

    def reset(self) -> None:
        """Wyczyść sesję i kontrolki do stanu sprzed wczytania pliku."""
        self.session = None
        self.path = None
        self.root.title("Studio jakości i wizualizacji danych")
        self.kind.set(CHART_LABELS[0][1])
        for combo in (self.column_x, self.column_y, self.range_column, self.iqr_column):
            combo.set("")
            combo["values"] = ()
        self._clear_tree(self.profile_tree)
        self._clear_tree(self.preview_tree)
        self.preview_tree["columns"] = ()
        self._set_text(self.stats_text, "")
        for listing in (self.corr_list, self.coerce_list, self.median_list):
            self._set_list(listing, [])
        self._set_correlation_visible(False)
        self._restore_placeholders()
        self._coerce_hint_base = self.coerce_hint_var.get()
        self._median_hint_base = self.median_hint_var.get()
        self._disable_until_load()
        self._set_status("Wczytaj plik CSV, żeby zobaczyć profil i wybrać kolumny.")

    def on_range_column(self, _event: object = None) -> None:
        """Opisz wybraną kolumnę zakresu, zanim użytkownik poda granice."""
        self._describe_rule_column(
            self.range_column,
            self.range_hint_var,
            "Puste pole oznacza brak tej granicy. Tabela się nie zmieni.",
        )

    def on_iqr_column(self, _event: object = None) -> None:
        """Opisz wybraną kolumnę IQR."""
        self._describe_rule_column(
            self.iqr_column,
            self.iqr_hint_var,
            "Współczynnik 1.5 albo 1,5. Reguła tylko opisuje wartości odstające.",
        )

    def _init_vars(self) -> None:
        master = self.root
        self.path_var = tk.StringVar(master)
        self.rows_var = tk.StringVar(master)
        self.cols_var = tk.StringVar(master)
        self.dup_var = tk.StringVar(master)
        self.missing_var = tk.StringVar(master)
        self.types_var = tk.StringVar(master)
        self.note_var = tk.StringVar(master)
        self.preview_note_var = tk.StringVar(master)
        self.chart_hint_var = tk.StringVar(master)
        self.range_hint_var = tk.StringVar(master)
        self.iqr_hint_var = tk.StringVar(master)
        self.coerce_hint_var = tk.StringVar(master)
        self.median_hint_var = tk.StringVar(master)
        self.status_var = tk.StringVar(master)
        self.range_min_var = tk.StringVar(master)
        self.range_max_var = tk.StringVar(master)
        self.iqr_factor_var = tk.StringVar(master)
        self._restore_placeholders()

    def _restore_placeholders(self) -> None:
        self.path_var.set("Nie wczytano pliku")
        self.rows_var.set("Wiersze: —")
        self.cols_var.set("Kolumny: —")
        self.dup_var.set("Pełne duplikaty: —")
        self.missing_var.set("Braki: —")
        self.types_var.set("Liczbowe: —")
        self.note_var.set("Wczytaj CSV, żeby zobaczyć profil kolumn.")
        self.preview_note_var.set("Podgląd pojawi się po wczytaniu pliku.")
        self.chart_hint_var.set("Wczytaj CSV, żeby wybrać kolumny wykresu.")
        self.range_hint_var.set("Wybierz kolumnę liczbową. Puste pole oznacza brak tej granicy.")
        self.iqr_hint_var.set(
            "Współczynnik 1.5 albo 1,5. Reguła tylko opisuje wartości odstające."
        )
        self.coerce_hint_var.set("Wczytaj CSV, żeby zobaczyć kolumny tekstowe.")
        self.median_hint_var.set("Wczytaj CSV, żeby zobaczyć kolumny liczbowe.")
        self.range_min_var.set("")
        self.range_max_var.set("")
        self.iqr_factor_var.set("1.5")

    def _init_style(self) -> None:
        style = ttk.Style(self.root)
        style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"))
        style.configure("Hint.TLabel", font=("Segoe UI", 9), foreground="#334155")
        style.configure("Status.TLabel", font=("Segoe UI", 10), foreground="#1F2933")
        style.configure("StatusError.TLabel", font=("Segoe UI", 10), foreground="#9F1239")
        style.configure("Treeview", rowheight=24, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        style.configure("TLabelframe.Label", font=("Segoe UI", 10, "bold"))

    def _build(self) -> None:
        self._build_menu()
        self._build_header()
        self._build_summary()
        self._build_notebook()

    def _build_menu(self) -> None:
        menu = tk.Menu(self.root)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(
            label="Wczytaj CSV…",
            command=self.choose_file,
            accelerator="Ctrl+O",
        )
        file_menu.add_separator()
        file_menu.add_command(label="Zamknij", command=self.root.destroy)
        menu.add_cascade(label="Plik", menu=file_menu)
        self.root.configure(menu=menu)

    def _build_header(self) -> None:
        header = ttk.Frame(self.root, padding=(16, 12, 16, 6))
        header.pack(side="top", fill="x")
        header.columnconfigure(0, weight=1)
        ttk.Label(
            header,
            text="Studio jakości i wizualizacji danych",
            style="Title.TLabel",
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="Wczytaj CSV, zobacz profil i wybierz kolumny pasujące do reguły albo wykresu.",
            style="Hint.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        self.load_button = ttk.Button(header, text="Wczytaj CSV…", command=self.choose_file)
        self.load_button.grid(row=0, column=1, rowspan=2, padx=(16, 0))

    def _build_summary(self) -> None:
        box = ttk.LabelFrame(self.root, text="Aktualny zbiór", padding=(12, 8))
        box.pack(side="top", fill="x", padx=16, pady=(0, 8))
        box.columnconfigure(0, weight=1)
        self.path_label = ttk.Label(box, textvariable=self.path_var, wraplength=1000)
        self.path_label.grid(row=0, column=0, sticky="w")
        metrics = ttk.Frame(box)
        metrics.grid(row=1, column=0, sticky="w", pady=(6, 0))
        for variable in (
            self.rows_var,
            self.cols_var,
            self.dup_var,
            self.missing_var,
            self.types_var,
        ):
            ttk.Label(metrics, textvariable=variable).pack(side="left", padx=(0, 18))
        ttk.Separator(box, orient="horizontal").grid(row=2, column=0, sticky="ew", pady=(8, 6))
        self.status = ttk.Label(
            box,
            textvariable=self.status_var,
            style="Status.TLabel",
            anchor="w",
            justify="left",
            wraplength=1000,
        )
        self.status.grid(row=3, column=0, sticky="ew")

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(side="top", fill="both", expand=True, padx=16, pady=(0, 4))
        self._build_profile_tab()
        self._build_preview_tab()
        self._build_parameters_tab()
        self.notebook.select(self.profile_tab)

    def _build_profile_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.profile_tab = tab
        self.notebook.add(tab, text="Profil")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=3)
        tab.rowconfigure(2, weight=2)
        self.note_label = ttk.Label(
            tab,
            textvariable=self.note_var,
            style="Hint.TLabel",
            wraplength=1000,
            justify="left",
        )
        self.note_label.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        profile_box = ttk.LabelFrame(tab, text="Kolumny", padding=6)
        profile_box.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        self.profile_tree = self._mount_tree(profile_box, height=6, xscroll=False)
        self.profile_tree["columns"] = [item[0] for item in PROFILE_COLUMNS]
        for name, heading, width, anchor, stretch in PROFILE_COLUMNS:
            self.profile_tree.heading(name, text=heading, anchor=anchor)
            self.profile_tree.column(
                name,
                width=width,
                minwidth=70,
                anchor=anchor,
                stretch=stretch,
            )

        stats_box = ttk.LabelFrame(tab, text="Statystyki opisowe kolumn liczbowych", padding=6)
        stats_box.grid(row=2, column=0, sticky="nsew")
        self.stats_text = self._mount_text(stats_box, height=6)

    def _build_preview_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="Podgląd")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        ttk.Label(
            tab,
            textvariable=self.preview_note_var,
            style="Hint.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))
        preview_box = ttk.Frame(tab)
        preview_box.grid(row=1, column=0, sticky="nsew")
        self.preview_tree = self._mount_tree(preview_box, height=16, xscroll=True)

    def _build_parameters_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="Parametry")
        tab.columnconfigure(0, weight=1)
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(2, weight=1)
        self._build_chart_box(tab)
        self._build_range_box(tab)
        self._build_iqr_box(tab)
        self._build_coerce_box(tab)
        self._build_median_box(tab)

    def _build_chart_box(self, tab: ttk.Frame) -> None:
        box = ttk.LabelFrame(tab, text="Kolumny wykresu", padding=8)
        box.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        box.columnconfigure(1, weight=1)
        box.columnconfigure(3, weight=1)

        labels = [name for _, name in CHART_LABELS]
        self.kind = ttk.Combobox(box, values=labels, state="disabled")
        self.kind.set(labels[0])
        self.kind.bind("<<ComboboxSelected>>", lambda _event: self.update_chart_choices())
        self.column_x = ttk.Combobox(box, state="disabled")
        self.column_y = ttk.Combobox(box, state="disabled")

        ttk.Label(box, text="Rodzaj").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)
        self.kind.grid(row=0, column=1, columnspan=3, sticky="ew", pady=2)
        ttk.Label(box, text="Kolumna").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=2)
        self.column_x.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=2)
        ttk.Label(box, text="Druga kolumna").grid(row=1, column=2, sticky="w", padx=(0, 8), pady=2)
        self.column_y.grid(row=1, column=3, sticky="ew", pady=2)

        self.chart_button = ttk.Button(
            box,
            text="Sprawdź wybór kolumn",
            command=self.check_chart,
        )
        self.chart_button.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 2))

        self.corr_caption = ttk.Label(box, text="Kolumny korelacji", style="Hint.TLabel")
        self.corr_caption.grid(row=3, column=0, columnspan=4, sticky="w", pady=(8, 2))
        self.corr_holder = ttk.Frame(box)
        self.corr_holder.grid(row=4, column=0, columnspan=4, sticky="ew")
        self.corr_list = self._mount_list(self.corr_holder, height=4)
        self.corr_list.bind("<<ListboxSelect>>", self.on_correlation_select)
        self._set_correlation_visible(False)

        self.chart_hint = ttk.Label(
            box,
            textvariable=self.chart_hint_var,
            style="Hint.TLabel",
            wraplength=980,
            justify="left",
        )
        self.chart_hint.grid(row=5, column=0, columnspan=4, sticky="ew", pady=(6, 0))

    def _build_range_box(self, tab: ttk.Frame) -> None:
        box = ttk.LabelFrame(tab, text="Zakres poprawnych wartości", padding=8)
        box.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(0, 8))
        box.columnconfigure(1, weight=1)
        box.columnconfigure(3, weight=1)
        self.range_column = ttk.Combobox(box, state="disabled")
        self.range_column.bind("<<ComboboxSelected>>", self.on_range_column)
        self.range_min = ttk.Entry(box, textvariable=self.range_min_var, width=12)
        self.range_max = ttk.Entry(box, textvariable=self.range_max_var, width=12)
        self.range_button = ttk.Button(
            box,
            text="Policz rekordy poza zakresem",
            command=self.check_range,
        )
        ttk.Label(box, text="Kolumna").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.range_column.grid(row=0, column=1, columnspan=3, sticky="ew")
        ttk.Label(box, text="Dolna").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.range_min.grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=(6, 0))
        ttk.Label(box, text="Górna").grid(row=1, column=2, sticky="w", padx=(0, 8), pady=(6, 0))
        self.range_max.grid(row=1, column=3, sticky="ew", pady=(6, 0))
        self.range_button.grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Label(
            box,
            textvariable=self.range_hint_var,
            style="Hint.TLabel",
            wraplength=460,
            justify="left",
        ).grid(row=3, column=0, columnspan=4, sticky="ew", pady=(6, 0))

    def _build_iqr_box(self, tab: ttk.Frame) -> None:
        box = ttk.LabelFrame(tab, text="Wartości odstające IQR", padding=8)
        box.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(0, 8))
        box.columnconfigure(1, weight=1)
        self.iqr_column = ttk.Combobox(box, state="disabled")
        self.iqr_column.bind("<<ComboboxSelected>>", self.on_iqr_column)
        self.iqr_factor = ttk.Entry(box, textvariable=self.iqr_factor_var, width=12)
        self.iqr_button = ttk.Button(box, text="Opisz regułę IQR", command=self.check_iqr)
        ttk.Label(box, text="Kolumna").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.iqr_column.grid(row=0, column=1, sticky="ew")
        ttk.Label(box, text="Współczynnik").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.iqr_factor.grid(row=1, column=1, sticky="w", pady=(6, 0))
        self.iqr_button.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(
            box,
            textvariable=self.iqr_hint_var,
            style="Hint.TLabel",
            wraplength=460,
            justify="left",
        ).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))

    def _build_coerce_box(self, tab: ttk.Frame) -> None:
        box = ttk.LabelFrame(tab, text="Tekst do zamiany na liczby", padding=8)
        box.grid(row=2, column=0, sticky="nsew", padx=(0, 6))
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        holder = ttk.Frame(box)
        holder.grid(row=0, column=0, sticky="nsew")
        self.coerce_list = self._mount_list(holder, height=5)
        self.coerce_list.bind("<<ListboxSelect>>", self.on_coerce_select)
        ttk.Label(
            box,
            textvariable=self.coerce_hint_var,
            style="Hint.TLabel",
            wraplength=460,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", pady=(6, 0))

    def _build_median_box(self, tab: ttk.Frame) -> None:
        box = ttk.LabelFrame(tab, text="Kolumny liczbowe do mediany", padding=8)
        box.grid(row=2, column=1, sticky="nsew", padx=(6, 0))
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        holder = ttk.Frame(box)
        holder.grid(row=0, column=0, sticky="nsew")
        self.median_list = self._mount_list(holder, height=5)
        self.median_list.bind("<<ListboxSelect>>", self.on_median_select)
        ttk.Label(
            box,
            textvariable=self.median_hint_var,
            style="Hint.TLabel",
            wraplength=460,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", pady=(6, 0))

    def _mount_tree(self, parent: tk.Widget, *, height: int, xscroll: bool) -> ttk.Treeview:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        tree = ttk.Treeview(parent, show="headings", height=height, selectmode="browse")
        yscroll = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=yscroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        if xscroll:
            xscroll_bar = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
            tree.configure(xscrollcommand=xscroll_bar.set)
            xscroll_bar.grid(row=1, column=0, sticky="ew")
        tree.tag_configure("odd", background="#F7F9FB")
        tree.tag_configure("even", background="#FFFFFF")
        return tree

    def _mount_text(self, parent: tk.Widget, *, height: int) -> tk.Text:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        widget = tk.Text(
            parent,
            height=height,
            wrap="none",
            font=("Consolas", 10),
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            background="white",
        )
        yscroll = ttk.Scrollbar(parent, orient="vertical", command=widget.yview)
        xscroll = ttk.Scrollbar(parent, orient="horizontal", command=widget.xview)
        widget.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        widget.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        widget.bind("<Key>", lambda _event: "break")
        return widget

    def _mount_list(self, parent: tk.Widget, *, height: int) -> tk.Listbox:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        widget = tk.Listbox(
            parent,
            height=height,
            exportselection=False,
            selectmode="extended",
            activestyle="dotbox",
            font=("Segoe UI", 10),
            highlightthickness=1,
            highlightcolor="#3B6D8C",
        )
        scroll = ttk.Scrollbar(parent, orient="vertical", command=widget.yview)
        widget.configure(yscrollcommand=scroll.set)
        widget.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        return widget

    def _disable_until_load(self) -> None:
        self.kind.configure(state="disabled")
        self.column_x.configure(state="disabled")
        self.column_y.configure(state="disabled")
        self.range_column.configure(state="disabled")
        self.iqr_column.configure(state="disabled")
        for button in (self.chart_button, self.range_button, self.iqr_button):
            button.configure(state="disabled")
        for entry in (self.range_min, self.range_max, self.iqr_factor):
            entry.configure(state="disabled")
        for listing in (self.corr_list, self.coerce_list, self.median_list):
            listing.configure(state="disabled")

    def _show_session(self) -> DataFacts:
        if self.session is None:
            raise RuntimeError("Brak sesji do pokazania.")
        frame = self.session.current
        facts = summarize(frame)
        self._show_facts(facts)
        self._show_profile(frame)
        self._show_preview(frame)
        self._show_rule_columns(frame)
        self._enable_fixed_inputs(frame)
        self.update_chart_choices()
        return facts

    def _show_facts(self, facts: DataFacts) -> None:
        if self.path is None:
            self.path_var.set("Nie wczytano pliku")
        else:
            self.path_var.set(str(self.path))
        self.rows_var.set(f"Wiersze: {facts.rows}")
        self.cols_var.set(f"Kolumny: {facts.columns}")
        self.dup_var.set(f"Pełne duplikaty: {facts.duplicate_rows}")
        self.missing_var.set(
            "Braki: " + polish_count(facts.missing_cells, "komórka", "komórki", "komórek")
        )
        self.types_var.set(
            f"Liczbowe: {facts.numeric_count}, nieliczbowe: {facts.text_count}"
        )

    def _show_profile(self, frame: pd.DataFrame) -> None:
        if self.session is None:
            return
        self.note_var.set(text_column_note(frame))
        self._clear_tree(self.profile_tree)
        for index, row in enumerate(profile_rows(self.session.profile())):
            tag = "odd" if index % 2 else "even"
            self.profile_tree.insert("", "end", values=row, tags=(tag,))
        self._set_text(self.stats_text, describe_text(frame))

    def _show_preview(self, frame: pd.DataFrame) -> None:
        columns, rows = preview_table(frame)
        self.preview_note_var.set(preview_note(len(frame), len(rows)))
        identifiers = [f"c{index}" for index in range(len(columns))]
        self.preview_tree["columns"] = identifiers
        for identifier, name in zip(identifiers, columns):
            self.preview_tree.heading(identifier, text=name)
            width = max(90, min(180, 12 * len(name) + 28))
            self.preview_tree.column(
                identifier,
                width=width,
                minwidth=70,
                anchor="w",
                stretch=True,
            )
        self._clear_tree(self.preview_tree)
        for index, row in enumerate(rows):
            tag = "odd" if index % 2 else "even"
            self.preview_tree.insert("", "end", values=row, tags=(tag,))

    def _show_rule_columns(self, frame: pd.DataFrame) -> None:
        numbers = numeric_columns(frame)
        texts = text_columns(frame)
        self._set_combo(self.range_column, numbers, self.range_column.get())
        self._set_combo(self.iqr_column, numbers, self.iqr_column.get())
        self.range_min_var.set("")
        self.range_max_var.set("")
        self.iqr_factor_var.set("1.5")
        self._set_list(self.coerce_list, texts)
        self._set_list(self.median_list, numbers)
        self._coerce_hint_base = coerce_hint(frame)
        self._median_hint_base = median_hint(frame)
        self.coerce_hint_var.set(self._coerce_hint_base)
        self.median_hint_var.set(self._median_hint_base)
        self.on_range_column()
        self.on_iqr_column()

    def _enable_fixed_inputs(self, frame: pd.DataFrame) -> None:
        self.kind.configure(state="readonly")
        self.chart_button.configure(state="normal")
        has_numeric = bool(numeric_columns(frame))
        entry_state = "normal" if has_numeric else "disabled"
        button_state = "normal" if has_numeric else "disabled"
        for entry in (self.range_min, self.range_max, self.iqr_factor):
            entry.configure(state=entry_state)
        self.range_button.configure(state=button_state)
        self.iqr_button.configure(state=button_state)

    def _separate_axes(self, x_options: list[str], y_options: list[str]) -> None:
        """Gdy da się wybrać dwie różne kolumny, nie zostawiaj tej samej na obu osiach."""
        if self.column_y.get() != self.column_x.get():
            return
        for candidate in y_options:
            if candidate != self.column_x.get():
                self.column_y.set(candidate)
                return
        for candidate in x_options:
            if candidate != self.column_y.get():
                self.column_x.set(candidate)
                return

    def _set_combo(self, combo: ttk.Combobox, values: list[str], preferred: str) -> None:
        combo["values"] = tuple(values)
        if not values:
            combo.set("")
            combo.configure(state="disabled")
            return
        combo.configure(state="readonly")
        if preferred in values:
            combo.set(preferred)
            return
        combo.set(values[0])

    def _set_list(self, widget: tk.Listbox, values: list[str]) -> None:
        widget.configure(state="normal")
        widget.delete(0, "end")
        for value in values:
            widget.insert("end", value)
        widget.selection_clear(0, "end")
        if not values:
            widget.configure(state="disabled")

    def _select_first(self, widget: tk.Listbox, count: int) -> None:
        if str(widget.cget("state")) == "disabled":
            return
        widget.selection_clear(0, "end")
        for index in range(min(count, widget.size())):
            widget.selection_set(index)

    def _set_correlation_visible(self, visible: bool) -> None:
        if visible:
            self.corr_caption.grid()
            self.corr_holder.grid()
            return
        self.corr_caption.grid_remove()
        self.corr_holder.grid_remove()

    def _ready_numeric_column(
        self,
        combo: ttk.Combobox,
        purpose: str,
    ) -> tuple[DataSession, str] | None:
        if self.session is None:
            self._problem("Najpierw wczytaj plik CSV.")
            return None
        column = combo.get().strip()
        if not column:
            self._problem(f"Wybierz kolumnę liczbową do {purpose}.")
            return None
        frame = self.session.current
        if column not in frame.columns:
            self._problem(
                f"Kolumna {column} nie jest w aktualnym zbiorze. Wybierz ją ponownie z listy."
            )
            return None
        if column not in numeric_columns(frame):
            self._problem(
                f"Kolumna {column} nie jest liczbowa. "
                f"Do {purpose} wybierz kolumnę z listy."
            )
            return None
        return self.session, column

    def _describe_rule_column(
        self,
        combo: ttk.Combobox,
        variable: tk.StringVar,
        suffix: str,
    ) -> None:
        if self.session is None:
            return
        name = combo.get().strip()
        frame = self.session.current
        if not name or name not in frame.columns:
            variable.set(suffix)
            return
        missing = int(frame[name].isna().sum())
        variable.set(f"{name}: typ {frame[name].dtype}, braki {missing}. {suffix}")

    def _show_list_selection(
        self,
        widget: tk.Listbox,
        variable: tk.StringVar,
        base: str,
        label: str,
    ) -> None:
        names = self._selected(widget)
        if not names:
            variable.set(base)
            return
        variable.set(f"{label}: {', '.join(names)}.")

    def _selected(self, widget: tk.Listbox) -> list[str]:
        return [str(widget.get(index)) for index in widget.curselection()]

    def _set_text(self, widget: tk.Text, content: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)

    def _clear_tree(self, tree: ttk.Treeview) -> None:
        children = tree.get_children()
        if children:
            tree.delete(*children)

    def _set_status(self, message: str, *, error: bool = False) -> None:
        self.last_message = message
        self.last_error = message if error else None
        self.status_var.set(message)
        self.status.configure(style="StatusError.TLabel" if error else "Status.TLabel")

    def _ok(self, message: str) -> str:
        self._set_status(message)
        return message

    def _problem(self, message: str) -> str:
        self._set_status(message, error=True)
        return message

    def _alert_load_failure(self, message: str) -> None:
        self._set_status(message, error=True)
        if not self.show_dialogs:
            return
        from tkinter import messagebox

        messagebox.showerror("Nie wczytano pliku", message, parent=self.root)

    def _browse_dir(self) -> str:
        if self.path is not None and self.path.parent.exists():
            return str(self.path.parent)
        return str(Path(__file__).resolve().parents[2])

    def _on_open_shortcut(self, _event: object) -> str:
        self.choose_file()
        return "break"
