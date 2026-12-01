# Studio jakości i wizualizacji danych

Aplikacja prowadzi od pliku CSV przez profil i czyszczenie do wykresu w oknie oraz zapisu wyniku. Każda operacja zostawia ślad: ile rekordów ruszyła, jakie miała parametry i kiedy została wykonana. Wartość odstająca jest najpierw liczona albo oznaczana. Znika z tabeli dopiero po osobnym przycisku.

Autor: Jakub.

## Wymagania

- Python 3.10 lub nowszy
- pakiety z `requirements.txt`: pandas, matplotlib, seaborn, pytest
- Tkinter jest w standardowej bibliotece Pythona

## Instalacja i uruchomienie

W katalogu projektu:

```text
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Testy:

```text
python -m pytest
```

Ostatnie uruchomienie: 35 testów, wszystkie zaliczone.

## Co potrafi okno

1. **Wczytaj CSV** (przycisk albo Ctrl+O). Pandas sam rozpoznaje przecinek i średnik. Pusty plik, zły wiersz, złe kodowanie albo anulowanie wyboru nie zamyka okna i nie kasuje poprzedniego zbioru.
2. **Profil** pokazuje typ, braki, procent braków, liczbę unikalnych wartości i statystyki opisowe kolumn liczbowych.
3. **Podgląd** pokazuje pierwsze 25 wierszy.
4. **Czyszczenie**
   - usuwa tylko pełne duplikaty, identyczne we wszystkich kolumnach;
   - zamienia nieliczbowy tekst (`brak`, `?`, `error`) na braki w zaznaczonych kolumnach, bez ruszania liczb, które już tam były;
   - uzupełnia braki medianą w zaznaczonych kolumnach liczbowych;
   - albo usuwa wiersze z brakiem w zaznaczeniu. To druga strategia braków.
5. **Parametry**
   - liczy rekordy poza podanym zakresem i, osobnym przyciskiem, może je usunąć;
   - opisuje regułę IQR. **Oznacz w tabeli** dodaje kolumnę `nazwa_odstajaca` z zerami i jedynkami, wiersze zostają. **Usuń te wiersze** kasuje je dopiero na żądanie.
6. **Wykres** rysuje histogram, wykres punktowy, pudełkowy, słupkowy albo korelację. Zły typ kolumny, kolumna stała i zbyt wiele kategorii są odrzucane z komunikatem. Poprzedni rysunek jest usuwany przed nowym.
7. **Plik** zapisuje oczyszczony CSV, raport zmian oraz wykres jako PNG, PDF albo SVG.
8. **Przywróć dane surowe** wraca do wczytanego pliku bez ponownego startu programu. Dziennik pamięta cofnięte operacje.

Stan sesji siedzi w obiekcie okna. Surowe dane i aktualna tabela są osobnymi kopiami.

## Reguły jakości

Zakres i IQR tylko wskazują rekordy. Brak w komórce nie jest liczony jako wartość poza zakresem ani jako odstająca. Usunięcie jest osobną decyzją i wpisuje się do dziennika razem z granicami albo współczynnikiem.

Oznaczenie IQR nie jest wyrokiem, że liczba jest błędem. W zbiorze mieszkań skrajny dochód albo wiek może być prawdziwy. Dlatego domyślna obsługa to kolumna znaczników, a nie kasowanie.

Korelacja i nachylenie wykresu opisują współwystępowanie w tej tabeli. Tytuł wykresu i podpis pod rysunkiem mówią wprost, że to nie jest przyczyna.

Ta sama sekwencja operacji daje tę samą tabelę. Czas w dzienniku jest momentem kliknięcia, więc dwa raporty mogą różnić się godziną.

## Dane testowe

| Plik | Co w nim jest | Oczekiwany wynik |
| --- | --- | --- |
| `dane/przecinek.csv` | 5 wierszy, przecinek, jeden pełny duplikat, pusty `wynik` i tekst `brak` | Po usunięciu duplikatu, zamianie tekstu na braki i medianie w `wynik`: 4 wiersze, `wynik` = 1, 2, 2, 3. Kolumny `nazwa` i `inna` bez przeliczenia. |
| `dane/srednik.csv` | 4 wiersze, średnik, kolumny `miasto` i `wynik` | Dwie kolumny. Histogram bierze `wynik`. `miasto` jest odrzucane jako nieliczbowe. |
| `dane/zakres.csv` | 7 pomiarów, w tym `-5` i `100` | Zakres od 0 do 10 wskazuje 2 rekordy i nic nie kasuje, dopóki nie ma osobnej decyzji. IQR oznacza skrajne wartości w `pomiar_odstajaca` i zostawia wszystkie wiersze. |

Większy zbiór z zajęć to `california_housing_projekt2.csv`. Raport przed/po i `cleaned.csv` z laboratorium 6 są w `outputs/lab6`. Wykresy przed/po z laboratorium 7 są w `outputs/lab7`.

`outputs/lab9` jest przykładem z małego pliku `dane/przecinek.csv`: oczyszczony CSV, raport zmian oraz wykresy PNG, PDF i SVG.

## Raport testów

Macierz z instrukcji jest pokryta automatycznie.

| Przypadek | Dowód |
| --- | --- |
| CSV z przecinkiem i średnikiem | `tests/test_czyszczenie.py` wczytuje oba małe pliki i sprawdza liczbę kolumn. |
| Braki liczbowe i tekstowe | Ten sam plik: tekst `brak` staje się brakiem, mediana uzupełnia dwie komórki, raport ma liczbę zmian. Druga ścieżka usuwa wiersze z brakiem. |
| Duplikaty | Usuwany jest jeden pełny duplikat. Wiersz różniący się którąkolwiek kolumną zostaje. |
| Wartość poza zakresem | `range_mask` znajduje `-5` i `100`, dziennik jest pusty. Dopiero `drop_outside_range` usuwa te dwa wiersze. |
| Stała lub nienumeryczna kolumna | Wykres punktowy z jedną kolumną, kolumna tekstowa i kolumna stała są odrzucane. Test GUI podstawia `miasto` pod histogram. |
| Eksport | CSV wczytuje się ponownie do tej samej tabeli. PNG zaczyna się od sygnatury PNG, PDF od `%PDF`, SVG zawiera znacznik `svg`. Zapis do folderu albo nieistniejącej ścieżki zostawia tabelę w oknie. |

Osobno sprawdzane są: profil, odświeżenie kontrolek po zmianie pliku, brak zmiennych globalnych, czytelne osie i tytuły oraz to, że wniosek o korelacji nie nazywa jej przyczyną.

## Znane ograniczenia

- Podgląd pokazuje 25 pierwszych wierszy, profil liczy cały plik.
- Wykres słupkowy przyjmuje najwyżej 12 poziomów kategorii, korelacja najwyżej 12 kolumn.
- Plik powinien być tekstowym CSV w UTF-8. Separator wykrywa silnik Pythona w pandas.
- W oknie jest jeden zbiór naraz.
- Kolumna znacznika nazywa się `nazwa_odstajaca`. Jeśli taka nazwa jest już w pliku źródłowym, oznaczenie jej nie nadpisze.
- Przywrócenie danych surowych cofa tabelę, nie kasuje dziennika.

## Źródła i narzędzia

- pandas.read_csv, User Guide pandas (braki, duplikaty): https://pandas.pydata.org/docs/
- osadzanie wykresu w Tkinter: https://matplotlib.org/stable/gallery/user_interfaces/embedding_in_tk_sgskip.html
- seaborn: https://seaborn.pydata.org/tutorial.html
- instrukcja projektu: `projekt-2-dane.pdf`
- część kodu powstała w Cursorze z modelem Grok; na obronie trzeba umieć wyjaśnić wskazany fragment i wprowadzić w nim zmianę
