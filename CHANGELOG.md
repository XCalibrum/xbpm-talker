# Changelog

## 0.5.0 (2027-01-01)

- Odsłuch w przewodnikach XBPM: w kroku „Prezentuj” można włączyć możliwość odsłuchu, a w dymku pojawia się ikona.
  Czyta głos z ustawień Talkera (po polsku i angielsku). Gdy serwer mowy nie odpowiada, ikony nie ma. Wymaga XBPM z
  przewodnikami 0.5.0.

## 0.4.0 (2027-01-01)

- Gdy serwer mowy (albo własny serwer Pipera) nie odpowiada, usługi wyzwalające „Rozmowa” pokazują stan „Czeka” z
  powodem. Rozmowy zakończone wcześniej nadal trafiają do procesów.
- Strona rozmowy (z linku i w klocku na stronach XBPM) pokazuje wtedy widok niedostępności i sama wraca do rozmowy,
  gdy serwer znów działa. Tytuł i treść widoku ustawia się w rozmowie, z tłumaczeniami.

## 0.3.1 (2026-12-31)

- Bez prawa do zmiany rozmów nie ma przycisków edycji, udostępniania i usuwania, a bez prawa administratora
  serwera przycisków instalowania modeli. Wcześniej odmowa pojawiała się dopiero po kliknięciu.

## 0.3.0 (2026-12-31)

- W menu Talker stoi pod MCP, obok pozostałych dodatków.
- Wygląd strony rozmowy układa się w podglądzie prawdziwej strony (przed, w trakcie, po): przeciąganie elementów,
  ukrywanie i przywracanie opisu, napisów i ustaleń, ustawienia elementu po kliknięciu (ikona albo obrazek agenta,
  przycisk startu w kształcie koła albo z napisem). Kolory daje motyw XBPM. Informacja o AI i zgoda są zawsze widoczne.
- Teksty przy przycisku startu (informacja o AI, dane, zgoda, dopisek) można napisać po swojemu, z tłumaczeniami.
- „Ustalenia” na stronie rozmowy można ułożyć w sekcje i kolumny, kreatorem z formularzy (moduł `addons` 0.8.0).
- Ekrany przed rozmową, w trakcie i po rozmowie mają osobne układy: kolejność, ukryte elementy (także tytuł), opis
  i sekcje „Ustaleń”, a do tego własne napisy przycisków i pożegnanie.
- Link do rozmowy i dostęp są w usłudze wyzwalającej „Rozmowa”, nie w edytorze rozmowy.
- Czas czekania i komunikat na wypadek niepowodzenia są osobne dla każdego procesu, proces odpina się z jego sekcji.
- Opcje, zakazy i pola wyniku to listy z dodawaniem w oknie, a pola do zebrania to zwarte wiersze.
- Klocek „Rozmowa z agentem” w edytorze stron XBPM (moduł `addons` 0.16.0). Działa także przy wyłączonym linku.
  Rozmowy, która jest na stronie, nie da się usunąć ani zmienić agentem.
- Nowy wygląd strony rozmowy: większy przycisk, animacja mówienia i słuchania, czytelność własnego koloru pilnowana
  automatycznie.
- Data powiedziana bez roku to najbliższa taka data. „5 stycznia” pod koniec roku nie trafia już do przeszłości.
- Agent mówi o sobie w formie zgodnej z głosem: męski „zapisałem”, żeński „zapisałam”.

## 0.2.0 (2026-12-31)

- Własne uprawnienia: `talker.view` (menu, rozmowy, dziennik) i `talker.manage` (tworzenie i zmiany). Zastępują
  `process.manage`. Wymaga XBPM z tymi uprawnieniami (moduł `identity` 0.20.0), w starszym Talkera widzi tylko
  administrator.
- Supertonic i Parakeet mogą działać na serwerze mowy w sieci (`server/` z dodatku Voice 0.5.0): adres i token w
  ustawieniach, sekcja „Tryb lokalny”.
- Menu: Talker nie przejmuje już innych dodatków (np. Mail) pod siebie.
- „Używane przez” przy gościach i poświadczeniach: nazwy są linkami do rozmowy albo ustawień.

## 0.1.0 (2026-12-30)

- Lista i edytor rozmów, udostępnianie.
- Ustawienia dodatku, instalacja Supertonic, Parakeet i Pipera, odsłuch głosu i powitania.
- Liczby, daty, godziny, kwoty i numery czytane słownie z polską odmianą.
- Strona rozmowy w trybie lokalnym z linku dla gościa (każdy z linkiem albo tylko zalogowani), reżyser z polami,
  limity, rozmowy po polsku i angielsku. Tryb OpenAI ukryty w interfejsie.
- Dostęp jak w usługach wyzwalających: bez logowania, tylko zalogowani, gość z kodem (ekran gości XBPM), także z
  zewnątrz. Język gościa z nagłówka `Accept-Language`.
- Procesy w trakcie rozmowy z dozwolonymi polami wyniku, parametrami gościa, limitem czasu i komunikatem zastępczym.
- Ustalenia czyta serwer i czeka na potwierdzenie, strażnik obu stron rozmowy, zestaw prób ataku w testach.
- Teksty autora w innych językach, jak w formularzach (ikona tłumaczeń przy polu i przy opcji). Gość dostaje wersję
  w swoim języku, bez niej tekst autora. Zbierane dane i wartości opcji nie zależą od języka. Wymaga XBPM z
  `Host.field_values`.
- Wyzwalacz „Rozmowa”: po rozmowie proces dostaje pola, podsumowanie, transkrypcję, powód końca i czas. Jedna rozmowa
  to jedno zdarzenie, przerwane rozmowy tylko na życzenie. Wymaga XBPM z `Host.trigger_runs` (przebiegi w dzienniku).
- Narzędzia agentów: rozmowa z opisu (bez linku, dostępu i procesów), wyzwalacz „Rozmowa”.
- Dziennik rozmów dla właściciela i administratora: transkrypcja, pola, procesy, usuwanie, czas przechowywania.
- Porzucona rozmowa zamyka się sama, a pytanie bez odpowiedzi (padł węzeł) przejmuje drugi węzeł.
- Przełącznik „Bez myślenia modelu” dla reżysera na własnym serwerze modelu.
