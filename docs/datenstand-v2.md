# Datenstand v2: Anstoßzeiten mit Herkunft, Wetter neu abgerufen

Stand 08.12.2026. Die Anstoßzeiten sind eingeordnet, das Wetter ist für alle 1.410 Abruffenster geladen, und `data/seed/Match_statistics_v2.parquet` ist geschrieben (21.589 Zeilen, 53 Spalten: die 41 Spalten aus v1 unverändert plus 12 neue). Alle Zahlen stammen aus dem Lauf von `scripts/datenstand_v2.py` am 08.12.2026.

Grundsatz: **Es wird nichts geschätzt oder aufgefüllt.** Ein Spiel bekommt eine Anstoßzeit nur aus football-data.co.uk (je Spiel belegt) oder als Understat-Zeit minus einen Versatz, der für Liga und Woche durch Ankerspiele belegt ist (abgeleitete Korrektur). Alle anderen Spiele bleiben ohne Anstoßzeit und ohne Wetter und stehen in [datenstand-v2-ausschluesse.csv](datenstand-v2-ausschluesse.csv).

## Kurzfassung

- **20.904 von 21.589 Spielen haben eine Anstoßzeit in UTC** (`wetter_gueltig`). 12.278 davon sind je Spiel durch football-data belegt (`wetter_verifiziert`, nur ab 2019/20), 8.626 sind abgeleitet korrigiert (Saisons 2014/15 bis 2018/19).
- **685 Spiele sind ausgeschlossen:** 43 ohne echte Uhrzeit (0:00-Platzhalter), 452 mit nicht belegtem Versatz, 190 mit widersprüchlichen Quellen.
- **Die Versatz-Tabelle aus [datenherkunft.md](datenherkunft.md) ist im Kern bestätigt** (britische Ortszeit 2014/15 und Februar 2017 bis März 2018, +4 h von August 2015 bis Mitte Januar 2017, UTC ab April 2018), aber **mit Ausnahmen nach April 2018:** Mai 2018 (+1 h), August 2018 (+3 h), April/Mai 2019 (+1 h). Die Umstellungen fallen auf bestimmte Spieltage und können je Liga ein Wochenende auseinanderliegen.
- **Die Methode wurde an 2019/20+ geprüft:** Wo der Wochenversatz belegt ist, ergibt „Understat minus Versatz“ in 8.927 von 9.070 Spielen genau die football-data-Zeit (98,42 %).
- **Die v1-Wetterdefinition ist reproduziert:** Temperatur und Wind zur UTC-Stunde des Anstoßes, Niederschlag als Summe aus Anstoßstunde und Folgestunde, Open-Meteo-Standardmodell. Bei allen 9.033 bisher vergleichbaren bestätigten Spielen gleich (100 %).
- **Die Temperaturdifferenz aus v1 ist nicht reproduzierbar:** Heim minus Gast zur selben UTC-Stunde stimmt in 1,12 % der Fälle, Gast minus Heim in 0,60 %. v2 verwendet die eigene Definition Heim minus Gast.
- **Tore bleiben unverändert.** Die zwei Abweichungen zu football-data (Sportgerichtsurteile) sind mit `tore_abweichung_football_data` markiert.

## Neue Spalten

| Spalte | Inhalt |
| --- | --- |
| `kickoff_utc` | Anstoßzeit in UTC (ohne Zeitzone), nur für die Klassen `bestaetigt`, `football-data`, `versatz-korrigiert`; sonst leer |
| `kickoff_quelle` | Klasse, siehe unten |
| `kickoff_grund` | Begründung in Worten (z. B. „Understat-Zeit minus 4 h“) |
| `versatz_stunden`, `versatz_beleg` | nur Saisons vor 2019/20: verwendeter Versatz und woher er stammt |
| `wetter_gueltig` | `kickoff_utc` vorhanden |
| `wetter_verifiziert` | Klasse `bestaetigt` oder `football-data` (je Spiel belegte Zeit) |
| `tore_abweichung_football_data` | Tore weichen von football-data ab (2 Spiele) |
| `w_temp_v2`, `w_wind_v2`, `w_precip_2h_v2`, `w_temp_diff_away_v2` | Wetter zur `kickoff_utc`, nur wo `wetter_gueltig`; sonst leer |

Alle v1-Spalten bleiben unverändert erhalten, auch `date` und die v1-Wetterspalten. Das Skript prüft vor dem Schreiben Zeilenzahl, eindeutige `game_id` und dass jede v1-Spalte bitgleich ist.

## Regeln je Klasse

**Saisons 2019/20 bis 2025/26** (football-data hat die Uhrzeit; britische Ortszeit, umgerechnet nach UTC):

| Klasse | Regel |
| --- | --- |
| `bestaetigt` | Understat-Zeit und football-data-Zeit gleich auf die Minute |
| `football-data` | Abweichung ist ein nachweisbar systematischer Zeitzonenfehler bei Understat, dann gilt die football-data-Zeit. Vier Regeln: (1) **Wochenversatz:** Die Abweichung entspricht genau dem Versatz, den die Ankerspiele derselben Liga und Woche zeigen. (2) **Zeitumstellung:** Innerhalb von 7 Tagen nach einer europäischen Zeitumstellung ist Understat genau 1 h zu spät (Frühjahr) bzw. zu früh (Herbst). (3) **Folge:** mindestens 5 aufeinanderfolgende Spiele einer Liga mit genau derselben Abweichung von +60 oder −60 Minuten. (4) **Gruppe:** In einer Gruppe (Liga, Saison, gleiche Abweichung) von mindestens 3 Spielen liegt die football-data-Zeit bei allen auf einem üblichen Termin der Liga (≥ 3 % der bestätigten Spiele dieser Saison), die Understat-Zeit bei allen auf einem seltenen (< 1 %). |
| `widerspruechlich` | alle übrigen Abweichungen, auch abweichendes Kalenderdatum (es wird kein Datum gewählt) |

**Saisons 2014/15 bis 2018/19** (keine football-data-Uhrzeit):

| Klasse | Regel |
| --- | --- |
| `fehlend` | Uhrzeit genau 0:00 am Kalendertag, den football-data nennt: Platzhalter, keine Anstoßzeit |
| `versatz-korrigiert` | Understat-Zeit minus belegten Versatz der Woche; das korrigierte Datum muss dem football-data-Datum entsprechen und die Ortszeit zwischen 11:00 und 23:30 liegen. **Abgeleitete Korrektur, nicht je Spiel geprüft.** |
| `unsicher` | Versatz der Woche nicht belegt, oder korrigierte Ortszeit außerhalb 11:00–23:30 |
| `widerspruechlich` | korrigiertes Datum weicht vom football-data-Datum ab |

### Wie der Versatz je Liga und Woche bestimmt wird

1. **Ankerspiele:** Für vier Ligen gibt es einen festen, über alle Jahre dominanten Anstoßtermin: Bundesliga Samstag 15:30, Premier League Samstag 15:00, Serie A Sonntag 15:00 (jeweils Ortszeit), Ligue 1 Samstag 20:00 (nur bis 2019/20). Jedes Spiel an diesem Wochentag liefert den Unterschied zwischen Understat-Zeit und dem Ankertermin in UTC; nur ganze Stunden zählen als Stimme. La Liga hat keinen solchen Termin.
2. **Woche:** ISO-Woche, getrennt an der britischen Zeitumstellung. Ein Versatz gilt als belegt bei mindestens 3 Stimmen und mindestens doppelt so vielen wie der zweithäufigste Wert.
3. **Widerspruch zwischen Ligen:** Zeigen Ligen in derselben Woche verschiedene Versätze, gilt nur ein Wert, den mindestens zwei Ligen und mehr Ligen als jeder andere Wert zeigen. Ligen mit anderem Wert bleiben in dieser Woche ohne Versatz (`unsicher`). Hat nur eine Liga Belege und stammen alle aus einem einzigen Anstoßtermin (z. B. gemeinsamer letzter Spieltag), gilt das nicht als eigener Beleg.
4. **Nachbarwochen:** Eine Woche ohne eigenen Beleg übernimmt den Versatz, wenn die nächste belegte Woche davor und danach in derselben Liga und Saison denselben Wert zeigen und keine Zeitumstellung dazwischen liegt.
5. **Andere Ligen:** Sonst wird der Versatz übernommen, wenn mindestens zwei andere Ligen in derselben Woche eigene Belege mit demselben Wert haben. **La Liga erhält ihren Versatz ausschließlich so** (1.745 Spiele).

**Prüfung:** In allen 335 Wochenabschnitten, in denen mindestens zwei Ligen eigene Belege haben, zeigen sie nach Regel 3 denselben Wert. An den Saisons ab 2019/20, für die football-data die Uhrzeit hat, ergibt dieselbe Methode in 8.927 von 9.070 Spielen mit belegtem Wochenversatz genau die football-data-Zeit (98,42 %).

## Ergebnis: Anstoßzeit

| Klasse | Spiele | Anteil |
| --- | --- | --- |
| bestaetigt | 11.855 | 54,91 % |
| football-data | 423 | 1,96 % |
| versatz-korrigiert | 8.626 | 39,96 % |
| widerspruechlich | 190 | 0,88 % |
| fehlend | 43 | 0,20 % |
| unsicher | 452 | 2,09 % |

### Je Liga

| Liga | bestaetigt | football-data | versatz-korrigiert | widerspruechlich | fehlend | unsicher |
| --- | --- | --- | --- | --- | --- | --- |
| Bundesliga | 2.069 | 61 | 1.490 | 12 | 0 | 40 |
| La Liga | 2.544 | 75 | 1.745 | 47 | 20 | 129 |
| Ligue 1 | 2.166 | 107 | 1.732 | 65 | 19 | 148 |
| Premier League | 2.519 | 113 | 1.857 | 28 | 3 | 40 |
| Serie A | 2.557 | 67 | 1.802 | 38 | 1 | 95 |

### Je Saison

| Saison | bestaetigt | football-data | versatz-korrigiert | widerspruechlich | fehlend | unsicher |
| --- | --- | --- | --- | --- | --- | --- |
| 2014/15 | 0 | 0 | 1.755 | 0 | 0 | 71 |
| 2015/16 | 0 | 0 | 1.689 | 0 | 1 | 136 |
| 2016/17 | 0 | 0 | 1.759 | 0 | 1 | 66 |
| 2017/18 | 0 | 0 | 1.728 | 6 | 34 | 58 |
| 2018/19 | 0 | 0 | 1.695 | 3 | 7 | 121 |
| 2019/20 | 1.421 | 285 | 0 | 19 | 0 | 0 |
| 2020/21 | 1.787 | 0 | 0 | 39 | 0 | 0 |
| 2021/22 | 1.796 | 9 | 0 | 21 | 0 | 0 |
| 2022/23 | 1.787 | 14 | 0 | 25 | 0 | 0 |
| 2023/24 | 1.700 | 20 | 0 | 32 | 0 | 0 |
| 2024/25 | 1.700 | 28 | 0 | 24 | 0 | 0 |
| 2025/26 | 1.664 | 67 | 0 | 21 | 0 | 0 |

### Woher der Versatz der korrigierten Spiele stammt

| Liga | eigene Ankerspiele | Nachbarwochen derselben Liga | andere Ligen derselben Woche |
| --- | --- | --- | --- |
| Bundesliga | 1.490 | 0 | 0 |
| La Liga | 0 | 0 | 1.745 |
| Ligue 1 | 1.576 | 111 | 45 |
| Premier League | 1.575 | 219 | 63 |
| Serie A | 1.429 | 175 | 198 |

### Neu abgeleitete Versatz-Tabelle (Saisons vor 2019/20)

Verdichtet über alle Ligen: aufeinanderfolgende Monate mit denselben verwendeten Versätzen. „Ankerstimmen“ zählt die Stimmen für den gewählten Wert in Wochen mit eigenen Belegen. Die vollständige Tabelle je Liga und Woche mit Belegen steht in [datenstand-v2-versatz.csv](datenstand-v2-versatz.csv).

| von | bis | Versatz (h) | korrigiert | unsicher | Ankerstimmen |
| --- | --- | --- | --- | --- | --- |
| 2014-08 | 2014-09 | +1 | 294 | 10 | 110 |
| 2014-10 | 2014-10 | +0 / +1 | 140 | 20 | 54 |
| 2014-11 | 2015-03 | +0 | 916 | 10 | 309 |
| 2015-04 | 2015-05 | +1 | 405 | 31 | 121 |
| 2015-08 | 2016-12 | +4 | 2.518 | 164 | 838 |
| 2017-01 | 2017-01 | +0 / +3 / +4 | 155 | 11 | 67 |
| 2017-02 | 2017-02 | +0 | 197 | 5 | 71 |
| 2017-03 | 2017-03 | +0 / +1 | 154 | 0 | 52 |
| 2017-04 | 2017-09 | +1 | 742 | 32 | 237 |
| 2017-10 | 2017-10 | +0 / +1 | 160 | 18 | 71 |
| 2017-11 | 2018-02 | +0 | 744 | 20 | 232 |
| 2018-03 | 2018-04 | +0 / +1 | 387 | 0 | 135 |
| 2018-05 | 2018-05 | +1 | 119 | 10 | 33 |
| 2018-08 | 2018-08 | +0 / +3 | 109 | 1 | 47 |
| 2018-09 | 2019-03 | +0 | 1.251 | 59 | 336 |
| 2019-04 | 2019-05 | +1 | 335 | 61 | 69 |

Monate mit zwei Werten enthalten eine Umstellung: Zeitumstellung (britische Ortszeit: +1 im Sommer, 0 im Winter), Januar 2017 (+4 bis Mitte Januar, dann +3, ab Februar 0), August 2018 (+3 bis 26.08., ab 27.08. 0).

**Unterschiede zur Tabelle in datenherkunft.md:**

- **Bestätigt:** 2014/15 britische Ortszeit; +4 h von August 2015 bis Dezember 2016; Februar 2017 bis März 2018 britische Ortszeit.
- **Präzisiert:** Der Wechsel von +4 auf +3 liegt in der Woche ab 16.01.2017, der Wechsel auf 0 in der Woche ab 30.01.2017 (Bundesliga und Premier League laut [datenstand-v2-versatz.csv](datenstand-v2-versatz.csv)).
- **Neu (Ausnahmen von „ab April 2018 UTC“):** Mai 2018 +1 h; August 2018 +3 h bis 26.08.2018; April 2019 bis Mitte Mai 2019 +1 h (Bundesliga bis zur Woche ab 06.05.2019, ab 13.05.2019 0). In diesen zwei Monaten sind 61 Spiele `unsicher`. Ab 2019/20 siehe nächster Abschnitt.

## Entscheidungen ab 2019/20

Von den 604 Spielen mit abweichender Anstoßzeit (siehe [gegenpruefung-football-data.md](gegenpruefung-football-data.md)):

| Abweichung | football-data (Regel) | Spiele | widerspruechlich |
| --- | --- | --- | --- |
| +60 (369) | Wochenversatz 266, Zeitumstellung 49, Folge 36, Gruppe 4 | 355 | 14 |
| −60 (76) | Zeitumstellung 39, Folge 10, Gruppe 5 | 54 | 22 |
| andere, gleiches Datum (140) | Gruppe 14 | 14 | 126 |
| anderes Kalenderdatum (19) | – | 0 | 19 |

- **Wochenversatz (266):** August bis Oktober 2019, alle fünf Ligen (Ankerspiele zeigen +1 h, also britische Ortszeit).
- **Zeitumstellung (88):** gehäuft am 31.03./01.04.2024, 30.03.–02.04.2025 und 26.–30.10.2025, einzelne Spiele 2022/2023.
- **Folge (46):** Premier League Mai 2026 (31 Spiele +60), Ligue 1 März 2020 (10 Spiele −60), Ligue 1 August 2019 (5 Spiele +60).
- **Gruppe (23):** La Liga 2022/23 −60 (5) und +90 (5), Ligue 1 2021/22 −15 (9), Ligue 1 2019/20 +60 (4).
- **Eine Gruppe spricht für Understat:** Serie A 2025/26, +30 Minuten, 5 Spiele: die Understat-Zeit liegt auf einem üblichen, die football-data-Zeit auf einem seltenen Termin. Da die Quellen sich widersprechen und eine Klasse „Understat bestätigt“ nicht vorgesehen ist, bleiben sie `widerspruechlich`.
- Alle übrigen Gruppen und Einzelfälle sind „nicht eindeutig“ und damit `widerspruechlich`.

## Ausgeschlossene Spiele

685 Spiele haben keine Anstoßzeit und kein v2-Wetter. Vollständige Liste mit Grund je Spiel: [datenstand-v2-ausschluesse.csv](datenstand-v2-ausschluesse.csv).

| Klasse | Grund | Spiele |
| --- | --- | --- |
| fehlend | Uhrzeit 0:00 am Spieltag laut football-data (Platzhalter, keine Anstoßzeit) | 43 |
| unsicher | Versatz der Woche nicht belegt | 443 |
| unsicher | korrigierte Ortszeit außerhalb 11:00–23:30 | 9 |
| widerspruechlich | Datum weicht vom football-data-Datum ab | 19 |
| widerspruechlich | korrigiertes Datum weicht vom football-data-Datum ab | 9 |
| widerspruechlich | Understat und football-data weichen in der Uhrzeit ab | 157 |
| widerspruechlich | Gruppe: Understat-Zeit auf üblichem Termin, football-data-Zeit nicht | 5 |

Je Liga und Saison:

| Saison | Bundesliga | La Liga | Ligue 1 | Premier League | Serie A |
| --- | --- | --- | --- | --- | --- |
| 2014/15 | 2 | 14 | 34 | 3 | 18 |
| 2015/16 | 11 | 35 | 46 | 28 | 17 |
| 2016/17 | 11 | 17 | 17 | 3 | 19 |
| 2017/18 | 2 | 45 | 37 | 4 | 10 |
| 2018/19 | 14 | 44 | 34 | 5 | 34 |
| 2019/20 | 0 | 8 | 8 | 0 | 3 |
| 2020/21 | 4 | 10 | 9 | 10 | 6 |
| 2021/22 | 1 | 7 | 7 | 4 | 2 |
| 2022/23 | 0 | 3 | 14 | 7 | 1 |
| 2023/24 | 3 | 6 | 10 | 5 | 8 |
| 2024/25 | 4 | 3 | 5 | 1 | 11 |
| 2025/26 | 0 | 4 | 11 | 1 | 5 |

## Wetter

**Quelle:** Open-Meteo Historical Weather API, <https://archive-api.open-meteo.com/v1/archive>, Standardmodell (kein `models`-Parameter), `timezone=GMT`, Variablen `temperature_2m`, `wind_speed_10m` (km/h), `precipitation`. Daten unter CC BY 4.0; Zitierhinweise siehe [datenherkunft.md](datenherkunft.md).

**Definition (aus `soccer_api/refresh.py` übernommen und gegen v1 geprüft):**

| v1-Spalte | Kandidat | verglichen | gleich | Anteil |
| --- | --- | --- | --- | --- |
| w_temp | Stunde mit dem Anstoß | 11.855 | 11.855 | 100,00 % |
| w_temp | Folgestunde | 11.855 | 620 | 5,23 % |
| w_temp | Vorstunde | 11.855 | 662 | 5,58 % |
| w_wind | Stunde mit dem Anstoß | 11.855 | 11.855 | 100,00 % |
| w_wind | Folgestunde | 11.855 | 320 | 2,70 % |
| w_precip_2h | Anstoßstunde + Folgestunde | 11.855 | 11.855 | 100,00 % |
| w_precip_2h | Folgestunde + übernächste | 11.855 | 9.126 | 76,98 % |
| w_precip_2h | nur Anstoßstunde | 11.855 | 9.690 | 81,74 % |
| w_precip_2h | Vorstunde + Anstoßstunde | 11.855 | 8.982 | 75,77 % |
| w_temp_diff_away | Heim minus Gast, gleiche UTC-Stunde | 11.844 | 131 | 1,11 % |
| w_temp_diff_away | Gast minus Heim, gleiche UTC-Stunde | 11.844 | 67 | 0,57 % |

Geprüft an allen Spielen der Klasse `bestaetigt` (dort war die v1-Uhrzeit schon UTC). „Stunde mit dem Anstoß“ ist die volle UTC-Stunde, in die der Anstoß fällt (15:30 → 15:00). Die Temperaturdifferenz `w_temp_diff_away_v2` ist eigene Definition: Temperatur am Heimstadion minus Temperatur am Heimstadion des Gastteams, gleiche UTC-Stunde. Sie wurde nicht an v1 angepasst.

### Wetterabruf

| | Wert |
| --- | --- |
| Abruffenster (Stadion × Saisonabschnitt) | 1.410 |
| gewichtete Aufrufe gesamt (Tage/14, mindestens 1 je Anfrage; eigene Lesart der Open-Meteo-Preisseite, die keine genaue Formel nennt) | 21.339,1 |
| geladen | 1.410 von 1.410 Fenstern, vom 06.12.2026 09:32 UTC bis 08.12.2026 11:46 UTC |
| Anfragen | 1.410 erfolgreich, 472 fehlgeschlagen und wiederholt, kein HTTP 429 |
| Null-Werte in den geladenen Stundenreihen | 0 |
| Spiele mit Anstoßzeit, aber ohne Wetterwert | 0 |

Das kostenlose Kontingent liegt bei 600 Aufrufen je Minute, 5.000 je Stunde und 10.000 je Tag. Das Skript bleibt darunter (500 / 4.500 / 9.500, rollierend); der Abruf verteilte sich deshalb auf drei Tage. Die 472 fehlgeschlagenen Anfragen vom 07.12.2026 waren Verbindungsfehler auf dem abrufenden Rechner (Namensauflösung, einmal Verbindungsabbruch); die betroffenen Fenster wurden danach vollständig geladen.

### v1 gegen v2

Alle Spiele mit Anstoßzeit. Gleich heißt: Abweichung kleiner als 0,05 (Temperatur, Wind) bzw. 0,005 mm (Niederschlag).

| Größe | Klasse | Spiele | gleich | Anteil gleich | Median Abw. | 90 % Abw. | max Abw. |
| --- | --- | --- | --- | --- | --- | --- | --- |
| w_temp | alle mit Wetter | 20.904 | 15.657 | 74,90 % | 0,0 | 1,4 | 9,6 |
| w_temp | bestaetigt | 11.855 | 11.855 | 100,00 % | 0,0 | 0,0 | 0,0 |
| w_temp | football-data | 423 | 16 | 3,78 % | 0,6 | 1,6 | 4,0 |
| w_temp | versatz-korrigiert | 8.626 | 3.786 | 43,89 % | 0,2 | 2,8 | 9,6 |
| w_wind | alle mit Wetter | 20.904 | 15.593 | 74,59 % | 0,0 | 2,4 | 20,8 |
| w_wind | bestaetigt | 11.855 | 11.855 | 100,00 % | 0,0 | 0,0 | 0,0 |
| w_wind | football-data | 423 | 9 | 2,13 % | 1,3 | 4,2 | 7,9 |
| w_wind | versatz-korrigiert | 8.626 | 3.729 | 43,23 % | 0,4 | 4,4 | 20,8 |
| w_precip_2h | alle mit Wetter | 20.904 | 19.529 | 93,42 % | 0,0 | 0,0 | 14,2 |
| w_precip_2h | bestaetigt | 11.855 | 11.855 | 100,00 % | 0,0 | 0,0 | 0,0 |
| w_precip_2h | football-data | 423 | 301 | 71,16 % | 0,0 | 0,5 | 4,0 |
| w_precip_2h | versatz-korrigiert | 8.626 | 7.373 | 85,47 % | 0,0 | 0,2 | 14,2 |
| w_temp_diff_away | alle mit Wetter | 20.887 | 211 | 1,01 % | 2,6 | 6,3 | 17,2 |
| w_temp_diff_away | bestaetigt | 11.844 | 131 | 1,11 % | 2,5 | 6,2 | 17,2 |
| w_temp_diff_away | football-data | 419 | 3 | 0,72 % | 2,3 | 6,62 | 11,4 |
| w_temp_diff_away | versatz-korrigiert | 8.624 | 77 | 0,89 % | 2,8 | 6,5 | 14,4 |

Bei bestätigten Spielen ist v2 erwartungsgemäß gleich v1 (gleiche Stunde, gleiche Quelle). Bei `football-data` und `versatz-korrigiert` ändert sich die Stunde, damit auch das Wetter; bei `versatz-korrigiert` bleiben die Spiele mit Versatz 0 gleich. Die Temperaturdifferenz aus v1 ist mit der eigenen Definition in keiner Klasse reproduzierbar; wie sie in v1 berechnet wurde, bleibt unbekannt.

## Grenzen

- **`versatz-korrigiert` ist abgeleitet, nicht je Spiel geprüft.** Die Korrektur setzt voraus, dass alle Spiele einer Liga in einer Woche denselben Versatz haben. Einzelne verlegte Spiele mit anderem Versatz werden dabei falsch korrigiert; die Prüfung an 2019/20+ (98,42 %) gibt eine Größenordnung dafür.
- **La Liga hat keinen eigenen Anker.** Ihr Versatz stammt vollständig aus den anderen Ligen derselben Woche. Wer das vermeiden will, rechnet mit `versatz_beleg != "andere Ligen derselben Woche"` oder nur mit `wetter_verifiziert`.
- Die Schwellen (3 Stimmen, Faktor 2, 7 Tage nach Zeitumstellung, Folgen ab 5 Spielen, Gruppen ab 3 Spielen, Ortszeit 11:00–23:30) sind gesetzt, nicht aus den Daten optimiert.
- Open-Meteo liefert Reanalysedaten (ERA5 u. a.) auf einem Gitter, keine Messungen im Stadion. Open-Meteo kann das Standardmodell nachträglich verfeinern; spätere Abrufe können leicht abweichen.
- Stadionkoordinaten sind die aus v1 (Wikidata, ein Stadion je Team, ohne Umzüge).

## Wie geprüft wurde (08.12.2026)

- `scripts/datenstand_v2.py` liest v1 und `data/extern/football-data/abgleich_spiele.parquet` (aus [gegenpruefung-football-data.md](gegenpruefung-football-data.md)). v1 wird nur gelesen; sha256 v1: `3894453f8b8cc68b32501289268836fae5a7a2dc0020430ac06bbb6ae6e1ce2c`. sha256 v2: `81c635958e3bd5caad84430b9450aa3f8eadc0f88faf15f199d1a4625ea5f4fb`.
- Wetterabruf vom 06.12.2026 09:32 UTC bis 08.12.2026 11:46 UTC; Rohantworten unverändert unter `data/extern/open-meteo/`, Protokoll (Zeit, URL, Gewicht, Größe, sha256) in `data/extern/open-meteo/downloads.jsonl`. Allgemeiner User-Agent ohne Projektangaben.
- Zahlen dieses Dokuments aus `.venv\Scripts\python.exe scripts\datenstand_v2.py` (letzter Lauf 08.12.2026; mit `--offline` aus dem Cache wiederholbar).
- Unabhängige Nachprüfung am 08.12.2026: die 41 v1-Spalten in v2 sind wertgleich mit v1; alle 685 ausgeschlossenen Spiele haben weder Anstoßzeit noch Wetterwerte; für 400 zufällig gezogene Spiele wurden die vier Wetterwerte mit eigenem Code aus den Rohantworten nachgerechnet, ohne Abweichung.
- Hilfsfunktionen (Klassenregeln mit 0:00-Platzhalter, Versatzanwendung, Widerspruchsregel, Stundenzuordnung, Niederschlagsfenster, fehlende Anstoßzeit ergibt kein Wetter) in `tests/test_datenstand_v2.py` ohne Netz und ohne Datendatei getestet.
