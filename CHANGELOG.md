# Changelog

## 0.1.0 (niewydane)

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
- Przełącznik „Bez myślenia modelu” dla reżysera na własnym serwerze modelu.
