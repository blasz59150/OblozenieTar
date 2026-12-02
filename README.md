# OblozenieTar

Desktopowy generator arkuszy obłożenia TAR. Projekt jest budowany przez GitHub Actions do przenośnego pakietu Windows.

## Budowanie aplikacji
1. Wgraj zawartość tego pakietu do prywatnego repozytorium GitHub `OblozenieTar` (katalog `.github` również musi zostać wgrany).
2. Zatwierdź zmiany na gałęzi `main`.
3. Otwórz zakładkę **Actions** i wybierz workflow **Build Windows app**.
4. Po zakończeniu zadania pobierz ZIP z sekcji **Artifacts**.

Aplikacja nie wymaga instalowania Pythona na komputerze użytkownika. Rozpakuj ZIP do zwykłego folderu i uruchom `OblozenieTar.exe`.

## Dane lokalne
Baza pracowników `oblozenie.db` jest tworzona lokalnie przy uruchomieniu aplikacji. Nie dodawaj jej do repozytorium.

## Ważne
Repozytorium ustaw jako **Private**, ponieważ arkusz wzorcowy może zawierać dane pracowników i informacje wewnętrzne.

Obecny kod jest wersją startową do uruchomienia i testów. Przed uznaniem za wersję produkcyjną należy porównać wygenerowany Excel i PDF z oryginalnym wzorem, zwłaszcza rozmieszczenie pól, scalone komórki i paginację. Nie traktuj jeszcze zgodności wydruku jako zatwierdzonej.
