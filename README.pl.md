# XBPM Talker

Dodatek do XBPM: rozmowy głosowe z agentem. W budowie.

[English](README.md)

## Co już działa

- Lista rozmów (kafelki i tabela, szukanie, strony) i udostępnianie.
- Edytor rozmowy: język (polski albo angielski), cel, czego agent ma się dowiedzieć, czego nie wolno mówić,
  powitanie, głos z odsłuchem, styl, wygląd strony, procesy w trakcie, limity. Listy (opcje, zakazy, pola wyniku)
  dodaje się w oknie.
- Strona rozmowy z linku: zgoda, formularz tylko do odczytu, napisy na żywo, rozmowa na zmianę z możliwością
  przerwania agentowi, koniec w każdej chwili. Link i dostęp ustawia się w usłudze wyzwalającej: bez logowania, tylko zalogowani albo gość z kodem (goście
  XBPM), na życzenie także z zewnątrz przez most XBPM.
- Wygląd strony układa się w podglądzie: przeciąganie elementów, ukrywanie i przywracanie, ustawienia po kliknięciu
  (tytuł, opis, ikona albo obrazek agenta, przycisk). Kolory daje motyw XBPM. Informacja o AI i zgoda są zawsze widoczne.
- Klocek „Rozmowa z agentem” w edytorze stron XBPM (wymaga modułu `addons` 0.16.0).
- Gość dostaje swój język przeglądarki (polski albo angielski), w zapasie język rozmowy.
- Teksty autora (tytuł, opis, powitanie, cel, zakazy, styl, nazwy i wskazówki pól, opcje, komunikat zastępczy) mają
  wersje językowe jak w formularzach XBPM: ikona tłumaczeń przy polu, po dodaniu rozmowy. Bez tłumaczenia gość dostaje
  tekst autora. Zbierane dane i wartości dla procesów nie zależą od języka. Wymaga XBPM z modułem `addons` 0.12.0.
- Procesy w trakcie rozmowy: agent widzi tylko opis, a z wyniku (JSON) tylko dozwolone pola. Parametry z danymi
  gościa wstawia serwer. Każdy proces ma własny czas czekania i komunikat na wypadek, gdy nie zdąży albo się nie uda.
- Przed końcem serwer sam czyta ustalenia i czeka na potwierdzenie. Strażnik przerywa próby obejścia zasad.
- Reżyser może działać na własnym serwerze modelu: [docs/model-server.md](docs/model-server.md).
- Odsłuch w przewodnikach XBPM: krok „Prezentuj” może czytać swój dymek głosem z ustawień Talkera. Gdy serwer mowy nie
  odpowiada, ikony nie ma. Wymaga XBPM z przewodnikami (moduł `guides`) 0.5.0.
- Reżyser rozmowy wypełnia pola i dopytuje. Nie ma narzędzi ani danych firmy, a każdą wartość sprawdza serwer.
- Limity po stronie serwera: długość rozmowy, rozmów naraz, startów z adresu, minut na dobę.
- Wszystko, co agent czyta na głos, jest zapisywane słownie (po polsku z odmianą, po angielsku): liczby, daty,
  godziny, kwoty i numery. Pola i napisy zostają z cyframi.

## Agent układa rozmowę

Agent XBPM w trybie przewodnika (albo ze skillem z zakresem procesów lub usług wyzwalających) utworzy i zmieni rozmowę
z opisu słowami oraz doda wyzwalacz „Rozmowa”. Link dla gościa, dostęp i procesy w trakcie ustawia człowiek, a
rozmowy z włączonym linkiem albo na stronie XBPM agent nie zmienia.

## Po rozmowie

- W XBPM dodaj usługę wyzwalającą rodzaju „Rozmowa”, wybierz rozmowę i nazwę zdarzenia. Proces czekający na to
  zdarzenie dostaje zebrane pola (także jako parametry o tych samych kluczach), podsumowanie, transkrypcję, powód końca
  i czas. To dane od gościa, więc XBPM traktuje je jako obce. Przerwane rozmowy uruchamiają proces tylko po włączeniu.
- Dziennik rozmów (w edytorze rozmowy) widzi właściciel i administrator: transkrypcja, pola, procesy, usuwanie.
  Rozmowy kasują się po ustawionym czasie przechowywania.

Wymaga XBPM z dodatkami w wersji 0.11.0 lub nowszej dla gości z kodem.

## Prywatność

Nagrania nie są zapisywane. Głos gościa zostaje na serwerze XBPM (albo trafia na Twój serwer mowy), a tekst rozmowy czyta model reżysera
(może działać u zewnętrznego dostawcy, co strona mówi przed startem). Zapis rozmowy jest w bazie dodatku przez
tyle dni, ile ustawiono. Mikrofon w przeglądarce wymaga https albo localhost.

## Głosy w trybie lokalnym

| Składnik | Do czego | Licencja |
|---|---|---|
| Supertonic 3 | głos (10 głosów) | OpenRAIL-M (ograniczenia użycia) |
| NVIDIA Parakeet TDT 0.6B v3 | rozpoznawanie mowy | CC BY 4.0 |
| Piper | głosy zapasowe (3 polskie) | GPL-3.0, osobny program |

Instaluje je administrator serwera w Ustawieniach, zakładka Dodatki. Piper ma dwa warianty: instalacja przez Talkera
(serwer HTTP na `127.0.0.1:5710`) albo adres własnego serwera. Dodatek nie importuje Pipera i nie ma go w paczce.

Bez Internetu (katalog danych dodatku to `addons-data/talker`):

- paczki `*.whl` do `offline/wheels`,
- archiwum `sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2` do `offline`,
- pliki modelu Parakeet do `parakeet`,
- głosy Pipera (`.onnx` i `.onnx.json`) do `piper-voices`.

## Budowanie

```
npm install
npm run pack
```

Paczka: `dist/xbpm-talker.zip`. Instalacja w XBPM: Ustawienia, zakładka Dodatki, wgraj plik.

Testy (z katalogu `backend` XBPM):

```
.venv/Scripts/python -m pytest ../../xbpm-talker/tests -c pyproject.toml --rootdir=. -p tests.fixtures
```

Licencja: Apache 2.0.
