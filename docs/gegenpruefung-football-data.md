# Gegenprüfung der Spieldaten mit football-data.co.uk

Stand 06.12.2026. Geprüft wird der Datenstand v1, also `data/seed/Match_statistics_enriched.parquet` (sha256 `3894453f8b8cc68b32501289268836fae5a7a2dc0020430ac06bbb6ae6e1ce2c`, 21.589 Spiele). Verglichen werden Datum, Heim- und Gastteam und Tore jedes Spiels mit den Ergebnisdateien von football-data.co.uk, ab 2019/20 auch die Anstoßzeit. Alle Zahlen stammen aus dem Lauf von `scripts/gegenpruefung_football_data.py` am 06.12.2026.

## Kurzfassung

- **Alle 21.589 Spiele haben genau ein Gegenstück** in football-data.co.uk, und umgekehrt. Es fehlt kein Spiel und es gibt kein zusätzliches. Das gilt auch für die abgebrochene Saison 2019/20 der Ligue 1 (279 Spiele in beiden Quellen).
- **Tore: 21.587 von 21.589 gleich (99,99 %).** Die zwei Abweichungen sind Spiele, die nachträglich am grünen Tisch gewertet wurden. Das Parquet enthält das Ergebnis auf dem Platz, football-data das gewertete Ergebnis.
- **Datum: 21.435 gleich (99,29 %).** Von den 154 Abweichungen lassen sich 128 durch den vermuteten Uhrzeitversatz erklären: Die versetzte Uhrzeit rutscht über Mitternacht in den nächsten Tag. 26 sind ungeklärt, meist verlegte oder unterbrochene Spiele.
- **Anstoßzeiten gibt football-data erst ab 2019/20 an**, in allen fünf Ligen. Für diese Saisons stimmen 11.855 von 12.459 Anstoßzeiten minutengenau mit UTC überein (95,15 %).
- **Die Annahme „ab April 2018 UTC“ aus [datenherkunft.md](datenherkunft.md) stimmt nicht durchgehend.** Im August und Oktober 2019 liegen die Uhrzeiten im Parquet fast vollständig eine Stunde zu spät, also in britischer Ortszeit. Dazu kommen gehäufte Abweichungen von einer Stunde rund um die Zeitumstellungen 2024 und 2025 und im Mai 2026.
- **Die Versatz-Tabelle vor 2018 lässt sich damit nicht prüfen**, weil football-data für diese Saisons keine Uhrzeit hat. Auch keines der 172 Spiele mit Anstoß zwischen 0:00 und 1:59 Uhr fällt in eine Saison mit Uhrzeit. Der Datumsvergleich passt aber zur Tabelle.

## Quelle

| Daten | Quelle | Abruf | Bedingungen laut Website |
| --- | --- | --- | --- |
| Ergebnisse, Datum, Anstoßzeit | football-data.co.uk, <https://www.football-data.co.uk> | 60 Dateien `https://www.football-data.co.uk/mmz4281/{SS}/{DIV}.csv`, Saisons `1415` bis `2526`, Ligen `E0`, `SP1`, `I1`, `D1`, `F1`; abgerufen am 06.12.2026 | Siehe unten |

**Was die Website über sich selbst sagt** (gelesen am 06.12.2026):

- Auf <https://www.football-data.co.uk/data.php> steht: „it's all FREE, however its use is intended for private individuals only, NOT commerical or data training products using automated bots/scrapers/AI.“ Unser Projekt ist nicht kommerziell und kein Trainingsprodukt. Die Dateien wurden aber per Skript geladen. Deshalb lädt das Skript jede Datei nur einmal, mit Pause zwischen den Anfragen, und speichert sie lokal. Die Rohdateien liegen nur unter `data/` (nicht im Repository). Ob diese Nutzung für die Präsentation reicht, sollte die Gruppe bewusst entscheiden.
- Als Quellen für die Ergebnisse nennt dieselbe Seite „Xscores, Sportinglife, BBC Football, ESPN Soccer and Flashscore“. <https://www.football-data.co.uk/notes.txt> nennt für „Current results (full time, half time)“ XScores.
- `notes.txt` beschreibt die Spalten, darunter `Date = Match Date (dd/mm/yy)` und `Time = Time of match kick off`. **Eine Zeitzone nennt die Seite nicht.** Dass `Time` britische Ortszeit ist, folgt aus den Daten selbst (siehe Abschnitt Anstoßzeiten).

## Methode

1. **Download:** Die 60 Dateien werden unverändert unter `data/extern/football-data/{SS}/{DIV}.csv` gespeichert. Abrufzeit, Größe und sha256 jeder Datei stehen in `data/extern/football-data/downloads.json`. Ein zweiter Lauf lädt nichts neu. Alle 60 Dateien waren erreichbar und als UTF-8 lesbar (das Skript würde sonst auf Windows-1252 ausweichen). 4 Dateien enthalten leere Zeilen (2014/15 E0 und I1, 2015/16 F1 und I1), 11 beginnen mit einer Byte-Order-Mark. Das Datum steht bis 2017/18 als `dd/mm/yy`, ab 2018/19 als `dd/mm/yyyy`; die Premier League hat schon 2015/16 und 2017/18 vierstellige Jahre. Beide Formen werden gelesen.
2. **Ligazuordnung aus den Daten:** Für jede `league_id` wird gezählt, wie viele Teamnamen exakt in jeder football-data-Liga vorkommen. Die Zuordnung ist eindeutig (jeweils 13 bis 34 gemeinsame Namen, in allen anderen Ligen 0):

   | `league_id` | Division | Liga |
   | --- | --- | --- |
   | 1 | E0 | Premier League |
   | 2 | I1 | Serie A |
   | 3 | D1 | Bundesliga |
   | 4 | SP1 | La Liga |
   | 5 | F1 | Ligue 1 |

3. **Teamnamen:** Die Zuordnungstabelle [teamnamen-football-data.csv](teamnamen-football-data.csv) hat 168 Einträge (Spalten `liga`, `understat_name`, `football_data_name`). Vorgeschlagen wurde sie so: 123 gleiche Namen, 5 nach Normalisierung gleich (z. B. `Mainz 05` → `Mainz`), 14 über Zeichenähnlichkeit (z. B. `Nuernberg` → `Nurnberg`), 26 als ausdrückliche Ausnahme im Skript (z. B. `Wolverhampton Wanderers` → `Wolves`, `Athletic Club` → `Ath Bilbao`). Alle Vorschläge wurden von Hand durchgesehen. Zwei Fälle erfordern Vorsicht: `Parma` und `Parma Calcio 1913` sind bei Understat zwei Namen für denselben Verein (beide → `Parma`). `Ajaccio` (AC Ajaccio) und `GFC Ajaccio` sind dagegen zwei verschiedene Vereine (→ `Ajaccio` bzw. `Ajaccio GFCO`).
4. **Strukturprüfung der Tabelle (bestanden):** In jeder der 60 Liga-Saisons ergibt die Tabelle eine eineindeutige Zuordnung der Teams beider Quellen, und jedes Team hat in beiden Quellen gleich viele Heim- und Auswärtsspiele. Der Abgleich selbst nutzt nur die gespeicherte Tabelle, keine unscharfe Suche.
5. **Spielzuordnung:** Je Liga und Saison über die Paarung (Heimteam, Gastteam). Jede Paarung kommt pro Saison genau einmal vor, das prüft das Skript in beiden Quellen. Der Schlüssel hängt damit nicht vom Datum ab.
6. **Datum:** Kalenderdatum von `date` im Parquet gegen `Date` bei football-data. Abweichungen werden eingeordnet:
   - *erklärbar durch vermuteten Versatz*: Zieht man den Versatz aus der Tabelle in [datenherkunft.md](datenherkunft.md) von der Parquet-Uhrzeit ab, ergibt sich das football-data-Datum.
   - *ungeklärt*: alles andere, etwa verlegte Spiele.
7. **Anstoßzeit:** Für Saisons mit `Time` wird die britische Ortszeit mit `zoneinfo` (Europe/London, mit Sommerzeit) in UTC umgerechnet. Verglichen wird die Differenz Parquet minus football-data in Minuten.

## Ergebnisse

### Übereinstimmung je Liga

| Liga | Spiele | Tore gleich | Tore % | Datum gleich | Datum % | Datum durch Versatz erklärbar | Datum ungeklärt |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bundesliga | 3.672 | 3.671 | 99,97 % | 3.671 | 99,97 % | 0 | 1 |
| Premier League | 4.560 | 4.560 | 100,00 % | 4.534 | 99,43 % | 26 | 0 |
| Ligue 1 | 4.237 | 4.237 | 100,00 % | 4.193 | 98,96 % | 30 | 14 |
| Serie A | 4.560 | 4.559 | 99,98 % | 4.547 | 99,71 % | 8 | 5 |
| La Liga | 4.560 | 4.560 | 100,00 % | 4.490 | 98,46 % | 64 | 6 |
| **Gesamt** | **21.589** | **21.587** | **99,99 %** | **21.435** | **99,29 %** | **128** | **26** |

### Übereinstimmung je Saison (alle Ligen)

| Saison | Spiele | Tore gleich | Tore % | Datum gleich | Datum % | Datum durch Versatz erklärbar | Datum ungeklärt |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2014/15 | 1.826 | 1.826 | 100,00 % | 1.826 | 100,00 % | 0 | 0 |
| 2015/16 | 1.826 | 1.826 | 100,00 % | 1.730 | 94,74 % | 96 | 0 |
| 2016/17 | 1.826 | 1.825 | 99,95 % | 1.794 | 98,25 % | 32 | 0 |
| 2017/18 | 1.826 | 1.826 | 100,00 % | 1.819 | 99,62 % | 0 | 7 |
| 2018/19 | 1.826 | 1.826 | 100,00 % | 1.826 | 100,00 % | 0 | 0 |
| 2019/20 | 1.725 | 1.725 | 100,00 % | 1.725 | 100,00 % | 0 | 0 |
| 2020/21 | 1.826 | 1.826 | 100,00 % | 1.826 | 100,00 % | 0 | 0 |
| 2021/22 | 1.826 | 1.826 | 100,00 % | 1.824 | 99,89 % | 0 | 2 |
| 2022/23 | 1.826 | 1.826 | 100,00 % | 1.825 | 99,95 % | 0 | 1 |
| 2023/24 | 1.752 | 1.752 | 100,00 % | 1.747 | 99,71 % | 0 | 5 |
| 2024/25 | 1.752 | 1.751 | 99,94 % | 1.750 | 99,89 % | 0 | 2 |
| 2025/26 | 1.752 | 1.752 | 100,00 % | 1.743 | 99,49 % | 0 | 9 |

Die durch den Versatz erklärbaren Datumsabweichungen liegen ausschließlich in 2015/16 und 2016/17, also in dem Zeitraum, für den die Tabelle +3 bis +4 Stunden annimmt. In 2014/15 und 2017/18 (höchstens +1 Stunde laut Tabelle) gibt es keine.

### Torabweichungen

| Liga | Saison | game_id | Datum | Heim | Gast | Parquet | football-data | Punkte im Parquet |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bundesliga | 2024/25 | 27866 | 14.12.2024 | Union Berlin | Bochum | 1:1 | 0:2 | 1:1 |
| Serie A | 2016/17 | 945 | 28.08.2016 | Sassuolo | Pescara | 2:1 | 0:3 | 3:0 |

**Einschätzung (nicht gegen eine Primärquelle geprüft):** In beiden Fällen passen die Punkte im Parquet zu den Parquet-Toren, die Datei ist also in sich stimmig. Nach unserer Kenntnis wurden beide Spiele nachträglich vom Sportgericht gewertet: Union–Bochum nach einem Feuerzeugwurf auf den Bochumer Torwart als 0:2, Sassuolo–Pescara wegen eines nicht spielberechtigten Sassuolo-Spielers als 0:3. Das Parquet enthält also das Ergebnis auf dem Platz, football-data das gewertete Ergebnis. Für die Analyse ist das kein Fehler. Wer Tabellenpunkte nachrechnet, muss es aber wissen.

### Ungeklärte Datumsabweichungen (26)

| Liga | Saison | game_id | Heim | Gast | Parquet (Datum, Uhrzeit) | football-data Datum | football-data Uhrzeit (UK) | Tage |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Bundesliga | 2024/25 | 27849 | St. Pauli | Holstein Kiel | 2024-11-30 14:30 | 2024-11-29 | 19:30 | +1 |
| Ligue 1 | 2017/18 | 8886 | Caen | Toulouse | 2018-04-14 18:00 | 2018-04-25 | – | −11 |
| Ligue 1 | 2017/18 | 8928 | Guingamp | Marseille | 2018-05-12 20:00 | 2018-05-11 | – | +1 |
| Ligue 1 | 2021/22 | 17955 | Lyon | Marseille | 2022-02-02 21:00 | 2022-02-01 | 20:00 | +1 |
| Ligue 1 | 2022/23 | 19973 | Strasbourg | Lyon | 2023-04-30 19:00 | 2023-04-28 | 20:00 | +2 |
| Ligue 1 | 2023/24 | 23378 | Brest | Lens | 2023-08-12 18:00 | 2023-08-13 | 12:00 | −1 |
| Ligue 1 | 2023/24 | 23377 | Nice | Lille | 2023-08-12 18:00 | 2023-08-11 | 20:00 | +1 |
| Ligue 1 | 2025/26 | 29720 | Brest | Lorient | 2026-02-08 14:00 | 2026-02-07 | 18:00 | +1 |
| Ligue 1 | 2025/26 | 29722 | Lens | Rennes | 2026-02-08 14:00 | 2026-02-07 | 16:00 | +1 |
| Ligue 1 | 2025/26 | 29723 | Metz | Lille | 2026-02-08 14:00 | 2026-02-06 | 19:45 | +2 |
| Ligue 1 | 2025/26 | 29724 | Nantes | Lyon | 2026-02-08 14:00 | 2026-02-07 | 20:05 | +1 |
| Ligue 1 | 2025/26 | 29820 | Metz | Monaco | 2026-05-03 13:00 | 2026-05-02 | 18:00 | +1 |
| Ligue 1 | 2025/26 | 29821 | Nantes | Marseille | 2026-05-03 13:00 | 2026-05-02 | 14:00 | +1 |
| Ligue 1 | 2025/26 | 29822 | Nice | Lens | 2026-05-03 13:00 | 2026-05-02 | 20:05 | +1 |
| Ligue 1 | 2025/26 | 29824 | Paris Saint Germain | Lorient | 2026-05-03 13:00 | 2026-05-02 | 16:00 | +1 |
| Serie A | 2017/18 | 7715 | Chievo | Juventus | 2018-01-28 14:00 | 2018-01-27 | – | +1 |
| Serie A | 2017/18 | 7709 | Sassuolo | Atalanta | 2018-01-28 14:00 | 2018-01-27 | – | +1 |
| Serie A | 2023/24 | 22676 | Cagliari | Fiorentina | 2024-05-24 16:00 | 2024-05-23 | 19:45 | +1 |
| Serie A | 2023/24 | 22621 | Udinese | Roma | 2024-04-14 16:00 | 2024-04-25 | 19:00 | −11 |
| Serie A | 2024/25 | 27724 | Genoa | Atalanta | 2025-05-18 13:00 | 2025-05-17 | 19:45 | +1 |
| La Liga | 2017/18 | 7987 | Barcelona | Sevilla | 2017-11-05 03:45 | 2017-11-04 | – | +1 |
| La Liga | 2017/18 | 7967 | Celta Vigo | Atletico Madrid | 2017-10-23 01:15 | 2017-10-22 | – | +1 |
| La Liga | 2017/18 | 7915 | Eibar | Leganes | 2017-09-16 06:00 | 2017-09-15 | – | +1 |
| La Liga | 2021/22 | 17503 | Espanyol | Valencia | 2022-05-15 17:30 | 2022-05-14 | 17:30 | +1 |
| La Liga | 2023/24 | 22842 | Granada | Athletic Club | 2023-12-12 15:15 | 2023-12-11 | 20:00 | +1 |
| La Liga | 2025/26 | 29218 | Valencia | Real Oviedo | 2025-09-29 19:00 | 2025-09-30 | 19:00 | −1 |

**Einschätzung:** Drei Muster erkennt man schon in den Daten selbst.

- **Sammeltermine im Parquet:** Mehrere Spiele eines Spieltags haben im Parquet dieselbe Uhrzeit an einem Sonntag (Ligue 1 am 08.02.2026 um 14:00 und am 03.05.2026 um 13:00, Serie A am 28.01.2018 um 14:00). football-data hat dagegen verschiedene Tage und Uhrzeiten. Das sieht nach einem vorläufigen Spielplan aus, den Understat nicht aktualisiert hat. Wahrscheinlich ist football-data hier richtig.
- **Zwei Spiele mit −11 Tagen:** Bei Caen–Toulouse (2017/18) und Udinese–Roma (2023/24) nennt das Parquet ein früheres Datum als football-data. Nach unserer Kenntnis wurde Udinese–Roma am 14.04.2024 unterbrochen und am 25.04.2024 zu Ende gespielt. Das Parquet hat dann den ursprünglichen, football-data den Tag der Fortsetzung. Zu Caen–Toulouse haben wir keine eigene Kenntnis.
- **Drei La-Liga-Spiele 2017/18 mit 01:15, 03:45 und 06:00 Uhr:** Diese Uhrzeiten liegen 6,5 bis gut 11 Stunden nach einem üblichen Abendanstoß. Mit dem Versatz aus der Tabelle (höchstens +1 Stunde für diesen Zeitraum) sind sie nicht erklärbar.

Die übrigen Einzelfälle (meist ein Tag Unterschied) wurden nicht einzeln nachrecherchiert.

## Anstoßzeiten

**Ab wann es `Time` gibt:** in allen fünf Ligen ab 2019/20, in keiner Liga vorher. Damit sind 12.459 Spiele vergleichbar.

**Dass `Time` britische Ortszeit ist, zeigen die Daten selbst:** Die Bundesliga-Samstagsspiele beginnen um 15:30 Uhr deutscher Zeit. football-data gibt für sie in jedem Monat von August 2019 bis Juni 2020 am häufigsten 14:30 an, im Sommer wie im Winter. Das ist genau die britische Ortszeit, weil Großbritannien und Deutschland am selben Tag umstellen.

**Ergebnis:** 11.855 von 12.459 Anstoßzeiten stimmen minutengenau überein (95,15 %). Die 604 Abweichungen verteilen sich so:

| Art | Spiele |
| --- | --- |
| anderes Kalenderdatum (siehe ungeklärte Datumsabweichungen ab 2019/20) | 19 |
| gleiches Datum, Parquet genau 1 Stunde später | 369 |
| gleiches Datum, Parquet genau 1 Stunde früher | 76 |
| sonstige Differenzen (z. B. ±15, ±30, ±120 Minuten, einzelne Spiele) | 140 |

### Je Liga und Saison

| Liga | Saison | Spiele | Differenz 0 | andere (Minuten: Spiele) |
| --- | --- | --- | --- | --- |
| Bundesliga | 2019/20 | 306 | 254 | +60: 52 |
| Bundesliga | 2020/21 | 306 | 302 | -60: 1, +30: 1, +120: 2 |
| Bundesliga | 2021/22 | 306 | 305 | -120: 1 |
| Bundesliga | 2022/23 | 306 | 304 | -60: 1, +60: 1 |
| Bundesliga | 2023/24 | 306 | 300 | -60: 2, +60: 4 |
| Bundesliga | 2024/25 | 306 | 300 | -60: 1, +60: 3, +120: 1, +1140: 1 |
| Bundesliga | 2025/26 | 306 | 304 | -60: 2 |
| Premier League | 2019/20 | 380 | 314 | +60: 66 |
| Premier League | 2020/21 | 380 | 370 | -15: 1, -5: 1, +15: 2, +105: 1, +120: 4, +240: 1 |
| Premier League | 2021/22 | 380 | 376 | -615: 1, +15: 1, +120: 2 |
| Premier League | 2022/23 | 380 | 373 | -270: 1, -60: 5, +15: 1 |
| Premier League | 2023/24 | 380 | 373 | -270: 1, -60: 3, +60: 2, +120: 1 |
| Premier League | 2024/25 | 380 | 370 | -270: 1, +60: 9 |
| Premier League | 2025/26 | 380 | 343 | -60: 5, -15: 1, +60: 31 |
| Ligue 1 | 2019/20 | 279 | 198 | -105: 1, -60: 11, -55: 1, -45: 2, +5: 1, +15: 1, +30: 1, +60: 63 |
| Ligue 1 | 2020/21 | 380 | 371 | -360: 1, -235: 1, -5: 1, +15: 1, +120: 4, +240: 1 |
| Ligue 1 | 2021/22 | 380 | 364 | -180: 1, -15: 9, +120: 4, +360: 1, +1500: 1 |
| Ligue 1 | 2022/23 | 380 | 366 | -120: 10, -60: 1, -5: 1, +120: 1, +2880: 1 |
| Ligue 1 | 2023/24 | 306 | 290 | -1020: 1, -120: 1, -60: 4, -5: 1, +60: 7, +180: 1, +1380: 1 |
| Ligue 1 | 2024/25 | 306 | 296 | -120: 2, -15: 1, -5: 2, +60: 5 |
| Ligue 1 | 2025/26 | 306 | 281 | -135: 1, -60: 15, +60: 1, +1075: 2, +1200: 2, +1320: 2, +1440: 1, +2535: 1 |
| Serie A | 2019/20 | 380 | 336 | +60: 42, +75: 2 |
| Serie A | 2020/21 | 380 | 374 | +120: 5, +180: 1 |
| Serie A | 2021/22 | 380 | 378 | +120: 2 |
| Serie A | 2022/23 | 380 | 378 | -60: 1, +60: 1 |
| Serie A | 2023/24 | 380 | 368 | -15960: 1, -165: 1, -60: 1, +60: 5, +180: 2, +330: 1, +1275: 1 |
| Serie A | 2024/25 | 380 | 363 | -165: 2, -30: 1, -15: 1, +15: 1, +60: 6, +150: 1, +180: 3, +330: 1, +1095: 1 |
| Serie A | 2025/26 | 380 | 360 | -60: 15, +30: 5 |
| La Liga | 2019/20 | 380 | 319 | +60: 54, +90: 1, +150: 2, +240: 1, +270: 2, +330: 1 |
| La Liga | 2020/21 | 380 | 370 | -240: 1, -150: 1, -15: 2, +120: 5, +150: 1 |
| La Liga | 2021/22 | 380 | 373 | -150: 1, +60: 1, +120: 3, +300: 1, +1500: 1 |
| La Liga | 2022/23 | 380 | 366 | -180: 2, -60: 5, +60: 2, +90: 5 |
| La Liga | 2023/24 | 380 | 369 | -90: 1, -60: 3, -30: 1, +60: 5, +1155: 1 |
| La Liga | 2024/25 | 380 | 371 | +60: 7, +120: 2 |
| La Liga | 2025/26 | 380 | 376 | -1380: 1, -135: 1, +60: 2 |

### Wo sich die Abweichungen von einer Stunde häufen

Monate mit mindestens 5 abweichenden Spielen, alle Ligen:

| Monat | Spiele | gleich | +60 | −60 | andere |
| --- | --- | --- | --- | --- | --- |
| 2019-08 | 138 | 6 | 132 | 0 | 0 |
| 2019-09 | 196 | 177 | 19 | 0 | 0 |
| 2019-10 | 165 | 40 | 124 | 0 | 1 |
| 2020-03 | 60 | 47 | 0 | 11 | 2 |
| 2020-06 | 152 | 146 | 1 | 0 | 5 |
| 2020-09 | 130 | 125 | 0 | 0 | 5 |
| 2021-01 | 263 | 257 | 0 | 1 | 5 |
| 2021-02 | 221 | 215 | 0 | 0 | 6 |
| 2021-03 | 164 | 157 | 0 | 0 | 7 |
| 2021-04 | 225 | 220 | 0 | 0 | 5 |
| 2021-05 | 220 | 215 | 0 | 0 | 5 |
| 2021-12 | 208 | 195 | 0 | 0 | 13 |
| 2022-01 | 160 | 150 | 1 | 0 | 9 |
| 2023-06 | 30 | 10 | 0 | 5 | 15 |
| 2023-08 | 124 | 117 | 0 | 1 | 6 |
| 2023-11 | 144 | 139 | 3 | 2 | 0 |
| 2023-12 | 230 | 223 | 0 | 6 | 1 |
| 2024-03 | 180 | 163 | 16 | 0 | 1 |
| 2024-04 | 202 | 196 | 4 | 0 | 2 |
| 2024-05 | 178 | 173 | 0 | 0 | 5 |
| 2025-02 | 196 | 185 | 0 | 1 | 10 |
| 2025-03 | 165 | 145 | 20 | 0 | 0 |
| 2025-04 | 203 | 193 | 9 | 0 | 1 |
| 2025-10 | 165 | 129 | 0 | 36 | 0 |
| 2026-05 | 187 | 145 | 31 | 1 | 10 |

Daraus ergeben sich vier Muster:

1. **August bis Oktober 2019: britische Ortszeit statt UTC, in allen fünf Ligen.** Im August 2019 liegen 132 von 138 Spielen eine Stunde zu spät, im Oktober 124 von 165, im September nur 19 von 196. Der Bezugspunkt bestätigt das: Die Bundesliga-Samstagsspiele stehen im Parquet im August und Oktober 2019 am häufigsten auf 14:30 Uhr, im September auf 13:30 Uhr. In UTC wären es in allen drei Monaten 13:30 Uhr. Ab November 2019 zeigt der Bezugspunkt wieder UTC, auch nach der Umstellung im März 2020.
2. **Rund um die Zeitumstellung:** Am 31.03.2024 (15 Spiele) und 01.04.2024 (4) sowie vom 30.03. bis 02.04.2025 (16, 3, 3 und 6 Spiele) liegt das Parquet eine Stunde zu spät. Am 26.10.2025 (17) und 29.10.2025 (15) liegt es eine Stunde zu früh. Betroffen sind jeweils mehrere Ligen. Das Parquet rechnet an diesen Tagen offenbar noch mit dem Versatz vor der Umstellung.
3. **Mai 2026:** 31 Spiele eine Stunde zu spät, alle aus der Premier League.
4. **Einzelne Spieltage:** Ligue 1 am 07. und 08.03.2020 (5 und 3 Spiele mit −60), La Liga am 04.06.2023 (5 Spiele mit −60) sowie einzelne Tage im November und Dezember 2023.

Die sonstigen Differenzen (15, 30, 120 Minuten und mehr) betreffen einzelne Spiele über alle Saisons. Vermutlich wurden diese Spiele kurzfristig verlegt, und eine der beiden Quellen hat noch die alte Uhrzeit. Das wurde nicht einzeln geprüft.

### Bezugspunkt vor 2019/20 (nur Parquet)

Für die Zeit vor 2019/20 hat football-data keine Uhrzeit. Der Bundesliga-Samstag (15:30 Uhr deutscher Zeit) lässt sich aber auch im Parquet allein auswerten, wie in [datenherkunft.md](datenherkunft.md). Häufigste Samstagsuhrzeit je Monat im Parquet; in UTC erwartet sind 13:30 im Sommer und 14:30 im Winter:

| Monat | Samstagsspiele | erwartet (UTC) | Parquet häufigste | Parquet zweithäufigste |
| --- | --- | --- | --- | --- |
| 2018-04 | 22 | 13:30 | 13:30 (18) | 16:30 (4) |
| 2018-05 | 18 | 13:30 | **14:30 (18)** | |
| 2018-08 | 6 | 13:30 | **16:30 (5)** | 19:30 (1) |
| 2018-09 | 24 | 13:30 | 13:30 (20) | 16:30 (4) |
| 2018-10 | 16 | 13:30 | 13:30 (13) | 16:30 (3) |
| 2018-11 | 18 | 14:30 | 14:30 (15) | 17:30 (3) |
| 2018-12 | 23 | 14:30 | 14:30 (19) | 17:30 (4) |
| 2019-01 | 12 | 14:30 | 14:30 (10) | 17:30 (2) |
| 2019-02 | 22 | 14:30 | 14:30 (18) | 17:30 (4) |
| 2019-03 | 22 | 14:30 | 14:30 (18) | 17:30 (4) |
| 2019-04 | 23 | 13:30 | **14:30 (18)** | 17:30 (4) |
| 2019-05 | 22 | 13:30 | **14:30 (12)** | 13:30 (9) |

Auch nach April 2018 gibt es also Monate, in denen die Zeiten nicht in UTC liegen: Mai 2018, April 2019 und teilweise Mai 2019 eine Stunde zu spät, August 2018 drei Stunden zu spät (nur 6 Spiele). Diese Monate sind nicht durch football-data belegt, sondern nur durch diesen Bezugspunkt. Die Monatsmitte bestimmt hier die erwartete Zeit. Im März und Oktober kann ein Monat deshalb Spiele vor und nach der Umstellung enthalten.

## Die 172 Spiele mit Anstoß zwischen 0:00 und 1:59 Uhr

Alle 172 Spiele liegen in den Saisons 2015/16 bis 2018/19 (La Liga 85, Ligue 1 49, Premier League 29, Serie A 9). **Keines fällt in eine Saison mit `Time`**, die Uhrzeit lässt sich für sie also nicht mit football-data prüfen. Der Datumsvergleich ergibt:

| Einordnung | Tage | Uhrzeit im Parquet | Spiele |
| --- | --- | --- | --- |
| erklärbar durch vermuteten Versatz | +1 | 00:00 | 86 |
| erklärbar durch vermuteten Versatz | +1 | 00:05 | 10 |
| erklärbar durch vermuteten Versatz | +1 | 00:15 | 4 |
| erklärbar durch vermuteten Versatz | +1 | 00:30 | 5 |
| erklärbar durch vermuteten Versatz | +1 | 01:00 | 4 |
| erklärbar durch vermuteten Versatz | +1 | 01:05 | 19 |
| gleiches Datum | 0 | 00:00 | 43 |
| ungeklärt | +1 | 01:15 | 1 |

- **128 Spiele** (alle aus 2015/16 und 2016/17) sind Abendspiele, die durch den Versatz von +3 bis +4 Stunden in den nächsten Tag gerutscht sind.
- **43 Spiele** stehen auf genau 0:00 Uhr am richtigen Tag: 34 aus 2017/18, 7 aus 2018/19, je eines aus 2015/16 und 2016/17 (La Liga 20, Ligue 1 19, Premier League 3, Serie A 1). **Einschätzung:** Hier fehlt im Parquet vermutlich die Uhrzeit, und 0:00 ist nur ein Platzhalter. Ein verschobener Abendanstoß ist es nicht, sonst wäre das Datum ebenfalls verschoben. Die tatsächliche Anstoßzeit dieser Spiele ist aus beiden Quellen unbekannt.
- **1 Spiel** (Celta Vigo–Atletico Madrid, 2017/18, 01:15 Uhr am Folgetag) passt nicht zur Tabelle (siehe ungeklärte Datumsabweichungen).

## Was das für die Versatz-Tabelle in datenherkunft.md heißt

- **Vor April 2018:** Mit football-data nicht prüfbar, weil es keine Uhrzeit gibt. Der Datumsvergleich passt aber zur Tabelle: Datumsverschiebungen über Mitternacht gibt es nur in 2015/16 und 2016/17. Abweichend davon gibt es drei La-Liga-Spiele 2017/18 mit sehr viel größerem Versatz und 43 Spiele mit fehlender Uhrzeit (0:00).
- **Ab April 2018:** Die Aussage „0, also UTC“ ist **für August und Oktober 2019 durch football-data widerlegt** (britische Ortszeit, +1 Stunde). Der Bezugspunkt im Parquet deutet auf weitere Monate hin (Mai 2018, August 2018, April und Mai 2019). Ab November 2019 sind die Zeiten weitgehend UTC, mit Ausreißern an den Umstellungstagen 2024 und 2025 und im Mai 2026.
- **Für die Korrektur der Anstoßzeiten (Backlog-Schritt 3)** liefert `data/extern/football-data/abgleich_spiele.parquet` ab 2019/20 für jedes Spiel die football-data-Anstoßzeit in UTC (`fd_kickoff_utc`) und die Differenz (`kickoff_diff_minutes`). Für die Saisons davor bleibt nur die Tabelle bzw. der Bezugspunkt.

## Grenzen

- football-data ist keine amtliche Quelle, sondern eine Zusammenstellung aus Ergebnisdiensten (siehe Quelle). Übereinstimmung heißt, dass zwei unabhängig gepflegte Quellen dasselbe sagen. Bei Abweichungen ist nicht automatisch football-data richtig.
- Geprüft sind nur Datum, Anstoßzeit, Teams und Tore. xG, xPTS, PPDA und Deep Completions sind Understat-eigene Kennzahlen. `notes.txt` beschreibt zwar xG-Spalten (`HxG`, `AxG`), in keiner der 60 geladenen Dateien kommen sie aber vor.
- Bei Sportgerichtsurteilen und Spielabbrüchen hängt „richtig“ davon ab, ob man das Ergebnis auf dem Platz oder das gewertete Ergebnis will.
- Die Zeitzone von `Time` gibt football-data nicht an. Sie ist aus dem Bundesliga-Bezugspunkt erschlossen (siehe Anstoßzeiten).
- Die Einschätzungen zu einzelnen Spielen (Sportgericht, Unterbrechung Udinese–Roma) beruhen auf unserer Kenntnis und sind nicht mit einer Primärquelle belegt.

## Dateien

| Datei | Inhalt | Im Repository |
| --- | --- | --- |
| `scripts/gegenpruefung_football_data.py` | Download, Namensprüfung, Abgleich, Ausgabe aller Zahlen dieses Dokuments | ja |
| [teamnamen-football-data.csv](teamnamen-football-data.csv) | Zuordnung Understat-Name → football-data-Name je Liga (168 Einträge) | ja |
| [gegenpruefung-abweichungen.csv](gegenpruefung-abweichungen.csv) | Alle Abweichungen, eine Zeile je Spiel und Art: 2 × Tore, 154 × Datum (mit Einordnung), 604 × Anstoßzeit | ja |
| `data/extern/football-data/{SS}/{DIV}.csv` | Rohdateien, unverändert | nein (`/data/`) |
| `data/extern/football-data/downloads.json` | URL, Abrufzeit (UTC), Größe, sha256 je Rohdatei | nein |
| `data/extern/football-data/abgleich_spiele.parquet` | Eine Zeile je Parquet-Spiel (21.589) mit football-data-Werten und Vergleichsspalten | nein |

## Wie geprüft wurde (06.12.2026)

- `.venv\Scripts\python.exe scripts\gegenpruefung_football_data.py --teamnamen-vorschlag` einmal ausgeführt: lädt die 60 Dateien (alle erreichbar, Abruf am 06.12.2026 gegen 08:50 UTC), schlägt die Namenstabelle vor und speichert sie. Danach die Tabelle von Hand durchgesehen; alle Vorschläge waren richtig.
- Endgültiger Lauf mit `.venv\Scripts\python.exe scripts\gegenpruefung_football_data.py` (Python 3.12.13, pandas 3.1.1). Er lädt nichts neu, prüft die Namenstabelle strukturell (bestanden) und erzeugt alle Zahlen und Tabellen in diesem Dokument.
- `notes.txt` und `data.php` von football-data.co.uk am 06.12.2026 gelesen (Spaltenbeschreibung, Quellen, Nutzungshinweis).
- Hilfsfunktionen (Datumsformate, Umrechnung britische Ortszeit → UTC über eine Zeitumstellung, Versatz-Einordnung) sind in `tests/test_gegenpruefung.py` ohne Netz und ohne Datendatei getestet.
- Die geprüfte Datei `data/seed/Match_statistics_enriched.parquet` wurde nur gelesen, nicht verändert.
