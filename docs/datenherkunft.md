# Datenherkunft: Was geklärt ist und was offen bleibt

Stand 28.11.2026, ergänzt am 08.12.2026 um die Gegenprüfung gegen football-data.co.uk ([gegenpruefung-football-data.md](gegenpruefung-football-data.md)) und den Datenstand v2 ([datenstand-v2.md](datenstand-v2.md)). Diese Übersicht fasst den Stand aus [quellen.md](quellen.md) zusammen und ergänzt den Abrufweg, den der Kommilitone für die Understat-Daten mitgeteilt hat. Sie ist zum Vorstellen gedacht: oben die Quellenangaben, dann der Stand je Datenbereich, unten die offenen Punkte mit dem jeweils nächsten Schritt.

## Kurzfassung

- **Die Spieldaten stammen von Understat und wurden mit dem Python-Paket `soccerdata` abgerufen.** Spaltennamen, Spaltenreihenfolge, Dateinamen und Spielanzahlen der Datei passen exakt zu diesem Weg. Damit ist die bisher größte Lücke weitgehend geschlossen.
- **Stadien (Wikidata) und Wetter (Open-Meteo) sind durch eigenen Abgleich belegt.** Die Programme, mit denen der Kommilitone diese Daten damals angehängt hat, kennen wir aber nicht.
- **Die Anstoßzeiten liegen nicht durchgehend in UTC.** Bis März 2018 sind sie um 1 bis 4 Stunden versetzt, danach gibt es einzelne Ausnahmezeiträume. Das Wetter war dort der falschen Stunde zugeordnet.
- **Datum und Tore sind unabhängig gegengeprüft (06.12.2026).** Alle 21.589 Spiele finden sich bei football-data.co.uk wieder; die Tore stimmen bei 21.587 Spielen, das Datum bei 21.435.
- **Datenstand v2 (08.12.2026) korrigiert Anstoßzeit und Wetter mit eigenem, dokumentiertem Code.** 20.904 Spiele haben eine Anstoßzeit in UTC und neu abgerufenes Wetter: 12.278 je Spiel belegt, 8.626 über einen Wochenversatz abgeleitet. 685 Spiele sind ohne Anstoßzeit und ohne Wetter ausgeschlossen. Es wurde nichts geschätzt oder aufgefüllt.
- **Ein Neuabruf ist derzeit nicht möglich.** Understat zeigt auch heute (28.11.2026) nur eine Wartungsseite, und zwar auch beim Abruf über `soccerdata`.

## Quellenangaben zum Zitieren

| Daten | Quelle | Abrufweg | Lizenz / Bedingungen |
| --- | --- | --- | --- |
| Spieldaten: Tore, xG, npxG, xPTS, PPDA, Deep Completions | Understat, <https://understat.com> | Python-Paket `soccerdata` (P. Robberechts), Klasse `Understat`, Methode `read_team_match_stats()`. <https://github.com/probberechts/soccerdata>, Doku <https://soccerdata.readthedocs.io> | Understat veröffentlicht keine Lizenz oder Nutzungsbedingungen, die wir finden konnten. Die Seite zeigt zurzeit nur „We will come back soon“. `soccerdata` selbst steht unter Apache-2.0. |
| Stadion, Ort, Koordinaten | Wikidata, Eigenschaft P625 (Koordinaten), <https://www.wikidata.org> | SPARQL-Abgleich über <https://query.wikidata.org/sparql>; Zuordnung in [stadien-wikidata.csv](stadien-wikidata.csv) | CC0 (gemeinfrei) |
| Temperatur, Wind, Niederschlag | Open-Meteo Historical Weather API, <https://open-meteo.com/en/docs/historical-weather-api> | Endpunkt `archive-api.open-meteo.com/v1/archive`, Standardmodell („best_match“) | Lizenz vor der Präsentation auf <https://open-meteo.com/en/license> prüfen. Die Seite war maschinell nicht lesbar. |
| Gegenprüfung: Datum, Tore, Anstoßzeit ab 2019/20 | football-data.co.uk, <https://www.football-data.co.uk> | Ergebnisdateien `mmz4281/{Saison}/{Liga}.csv`, einmaliger Abruf am 06.12.2026 mit `scripts/gegenpruefung_football_data.py` | Laut Anbieter nur für Privatpersonen, nicht für kommerzielle Zwecke und nicht für automatisierte Abrufe zu Trainingszwecken. Die Rohdateien liegen nur lokal und werden nicht weitergegeben. Entscheidung vom 08.12.2026: Nutzung vertretbar, weil privates, nicht kommerzielles Hochschulprojekt und einmaliger Abruf von 60 Ergebnisdateien per Skript, kein laufender Abruf und kein Training. |
| Reisedistanz, Derby | eigene Berechnung aus den Wikidata-Koordinaten | Haversine, Erdradius 6371 km; Derby = Stadien < 30 km auseinander | – |

**Zitierhinweise, die Open-Meteo selbst vorgibt** (Abschnitt „Citation & Acknowledgement“ der API-Doku):

- Zippenfenig, P. (2023). *Open-Meteo.com Weather API* [Computer software]. Zenodo. <https://doi.org/10.5281/ZENODO.7970649>
- Hersbach, H., Bell, B., Berrisford, P. et al. (2023). *ERA5 hourly data on single levels from 1940 to present* [Data set]. ECMWF. <https://doi.org/10.24381/cds.adbb2d47>
- Muñoz Sabater, J. (2019). *ERA5-Land hourly data from 2001 to present* [Data set]. ECMWF. <https://doi.org/10.24381/CDS.E2161BAC>
- Danksagung laut Open-Meteo: „Generated using Copernicus Climate Change Service information 2022.“

Das Standardmodell kombiniert ERA5, ERA5-Land und ECMWF IFS. Für IFS gibt Open-Meteo keinen eigenen Zitierhinweis an.

## Stand je Datenbereich

| Bereich | Stand | Belegt durch | Was noch fehlt |
| --- | --- | --- | --- |
| Quelle der Spieldaten (Understat) | **geklärt** | Notebook-Text, Understat-eigene Kennzahlen (PPDA, xPTS, Deep Completions) | – |
| Abrufweg der Spieldaten | **weitgehend geklärt** (neu) | Code des Kommilitonen; Schema-Abgleich, siehe unten | `soccerdata`-Version und Abrufdatum |
| Vollständigkeit der Spiele | **geklärt** | Je Saison und Liga 380 bzw. 306 Spiele; 2019/20 Ligue 1 nur 279 (Abbruch wegen Corona) | – |
| Datum und Tore | **gegengeprüft** (06.12.2026) | football-data.co.uk: Tore 21.587 von 21.589 gleich, Datum 21.435 von 21.589 gleich; [gegenpruefung-football-data.md](gegenpruefung-football-data.md) | Die zwei Tor-Abweichungen sind vermutlich nachträglich gewertete Spiele (nicht gegen eine Primärquelle geprüft); 26 Datumsabweichungen sind ungeklärt |
| Anstoßzeiten / Zeitzone | **in v2 korrigiert, mit Vorbehalt** (08.12.2026) | Ab 2019/20 je Spiel gegen football-data.co.uk geprüft (12.278 Spiele); davor Versatz je Liga und Woche aus festen Anstoßterminen abgeleitet (8.626 Spiele); [datenstand-v2.md](datenstand-v2.md) | Für die Zeit vor 2019/20 gibt es keine zweite Quelle mit Uhrzeit; 685 Spiele bleiben ohne Anstoßzeit. Ursache der Versätze bei Understat unbekannt |
| Stadien und Koordinaten (Wikidata) | **geklärt** | Alle 168 Teams stimmen exakt mit Wikidata P625 überein (13.11.2026) | – |
| Spalte `City` | **teilweise geklärt** | Nur 125 von 168 entsprechen der heutigen Wikidata-Bezeichnung | Welche Eigenschaft bzw. welcher Wikidata-Stand genutzt wurde |
| Reisedistanz, Derby | **geklärt** | Aus den Koordinaten exakt nachgerechnet | – |
| Temperatur, Wind, Niederschlag (Open-Meteo) | **geklärt; in v2 neu abgerufen** (08.12.2026) | Bei allen 11.855 Spielen mit bestätigter Uhrzeit trifft der Neuabruf den Wert der Datei exakt. Die Rechenweise der Datei ist damit belegt | In v1 gehört das Wetter bei versetzter Uhrzeit zur falschen Stunde; v2 führt die korrigierten Werte in eigenen Spalten |
| Temperaturdifferenz `w_temp_diff_away` | **Rechenweg der Datei offen; in v2 neu definiert** | Mit keiner geprüften Rechenvariante reproduzierbar (rund 1 % Übereinstimmung). v2 führt `w_temp_diff_away_v2`: Heimstadion minus Heimstadion des Gastteams, gleiche UTC-Stunde | Code des Kommilitonen |
| Zusammenführung zur Datei `…_enriched.parquet` | **offen** | Nur als Beschreibung im Notebook (Zelle 5) | Code des Kommilitonen |

## Was der Code des Kommilitonen belegt

Sein Vorgehen, gekürzt:

```python
import soccerdata as sd

year = 2017
season = str(year)[-2:] + str(int(str(year)[-2:]) + 1)   # "1718"

understat = sd.Understat(
    leagues=['ENG-Premier League', 'ESP-La Liga', 'ITA-Serie A',
             'GER-Bundesliga', 'FRA-Ligue 1'],
    seasons=season)

df = understat.read_team_match_stats()
df.to_parquet(PATH + 'Match statistics/Football stats ' + str(year) + '_' + str(year + 1) + '.parquet')
```

**Der Code passt aus vier Gründen zur Datei** (geprüft am 28.11.2026 mit `soccerdata` 2026.43.0):

1. **Dateinamen:** Die Spalte `source_file` enthält genau die zwölf Namen, die der Code erzeugt: `Football stats 2014_2015.parquet` bis `Football stats 2025_2026.parquet`.
2. **Spaltennamen und Reihenfolge:** Die 26 Spielspalten heißen exakt so wie im Quelltext von `read_team_match_stats()` und stehen in derselben Reihenfolge. Dazu gehört auch die Eigenheit, dass `away_team_code` vor `home_team_code` steht, und Namen wie `home_np_xg_difference`.
3. **Berechnung:** `soccerdata` berechnet PPDA als Pässe des Gegners geteilt durch Defensivaktionen (`att / def`) und lässt den Wert leer, wenn es keine Defensivaktionen gab. In der Datei fehlt PPDA genau zweimal, was dazu passt.
4. **Umfang:** Je Saison und Liga ist die Zahl der Spiele vollständig.

**Was der Code nicht belegt:**

- welche `soccerdata`-Version lief und an welchem Tag abgerufen wurde,
- dass für alle zwölf Saisons derselbe Code lief (der Code zeigt ein Jahr; die Schleife fehlt),
- wie die Datei mit Stadien und Wetter angereichert wurde.

**Warum Abrufdatum und Version wichtig sind:** Understat kann sein xG-Modell nachträglich ändern. Die Werte in der Datei sind die Werte zum Abrufzeitpunkt. Ein späterer Abruf derselben Spiele kann andere xG- und xPTS-Werte liefern.

## Neu entdeckt: Die Anstoßzeiten liegen nicht durchgehend in UTC

`soccerdata` übernimmt die Uhrzeit unverändert von Understat. Prüfen lässt sich die Zeitzone an den Samstagsspielen der Bundesliga, die fast immer um 15:30 Uhr Ortszeit beginnen. Das entspricht 13:30 UTC im Sommer und 14:30 UTC im Winter.

| Zeitraum | Häufigste Samstagsuhrzeit in der Datei (Sommer / Winter) | Versatz zur UTC |
| --- | --- | --- |
| 2014/15 | 14:30 / 14:30 | +1 h im Sommer, 0 im Winter (entspricht britischer Ortszeit) |
| 2015/16 bis Dezember 2016 | 17:30 / 18:30 | +4 h, ganzjährig |
| Januar 2017 | 17:30 (Winter) | +3 h |
| Februar 2017 bis März 2018 | 14:30 / 14:30 | +1 h im Sommer, 0 im Winter |
| ab April 2018 | 13:30 / 14:30 | überwiegend 0, also UTC; Ausnahmen siehe unten |

**Ergänzung vom 08.12.2026** (Auswertung je Liga und Woche, [datenstand-v2-versatz.csv](datenstand-v2-versatz.csv)): Der Wechsel von +4 h auf +3 h liegt in der Woche ab 16.01.2017, der Wechsel auf 0 in der Woche ab 30.01.2017. „Ab April 2018 UTC“ gilt nicht durchgehend. Ausnahmen: Mai 2018 (+1 h), August 2018 bis 26.08. (+3 h), April bis Mitte Mai 2019 (+1 h), August bis Oktober 2019 britische Ortszeit, einzelne Tage nach den Zeitumstellungen 2024 und 2025, Premier League im Mai 2026 (+1 h).

Dazu kommen 172 Spiele mit einer Uhrzeit zwischen 0:00 und 1:59 Uhr, die für europäische Ligen unplausibel sind. Davon sind 128 eine Folge des Versatzes, 43 haben nur den Platzhalter 0:00 Uhr am richtigen Tag, eines ist ungeklärt.

**Folge für das Wetter:** Das Wetter wurde zur Stunde der Uhrzeit in der Datei zugeordnet. Wo diese Uhrzeit versetzt ist, gehören Temperatur, Wind und Niederschlag in v1 zur falschen Stunde. Datenstand v2 ruft das Wetter zur korrigierten Stunde neu ab. Bei den 8.626 über den Versatz korrigierten Spielen ändert sich die Temperatur im Median um 0,2 °C, in 10 % der Fälle um mehr als 2,8 °C, höchstens um 9,6 °C. Wie stark das die Wetterfragen (F1–F7) verändert, ist noch nicht geprüft.

**Wichtig:** Die Tabelle beruht auf der häufigsten Uhrzeit je Monat und Saison, nicht auf einem Abgleich jedes einzelnen Spiels mit einem offiziellen Spielplan. Das gilt auch für v2: Vor 2019/20 ist die korrigierte Uhrzeit aus dem Versatz der Woche abgeleitet und nicht je Spiel belegt. Die Spalte `wetter_verifiziert` kennzeichnet die Spiele, deren Uhrzeit je Spiel belegt ist.

## Offene Punkte und nächste Schritte

| # | Offene Frage | Nächster Schritt | Wer |
| --- | --- | --- | --- |
| 1 | `soccerdata`-Version und Abrufdatum | Beim Ersteller der Datei erfragen; Änderungsdatum der zwölf Dateien in Google Drive ablesen | Gruppe |
| 2 | Die zwölf ursprünglichen Saisondateien | Dateien beim Ersteller anfragen, dann direkt mit der angereicherten Datei abgleichen | Gruppe |
| 3 | Code der Zusammenführung (Stadien, Wetter, Temperaturdifferenz) | Beim Ersteller erfragen; klärt `w_temp_diff_away`, `City` und den Umgang mit der Uhrzeit. Ersatzweise neu erzeugen (Punkt 4) | Gruppe |
| 4 | Auswirkung der versetzten Anstoßzeiten auf das Wetter | Wetter ist in Datenstand v2 zur korrigierten Stunde neu abgerufen (08.12.2026). Offen: F1–F7 auf v2 neu rechnen, zusätzlich nur auf den je Spiel belegten Spielen | Projekt |
| 5 | Nutzungsbedingungen von Understat | Prüfen, sobald die Seite wieder erreichbar ist; bis dahin in der Präsentation als „keine Nutzungsbedingungen veröffentlicht“ angeben | Projekt |
| 6 | Lizenz von Open-Meteo | Lizenzseite im Browser lesen und Namensnennung übernehmen | Projekt |
| 7 | Neuabruf von Understat | Derzeit nicht möglich (Wartungsseite, auch über `soccerdata`). Die Datei bleibt die einzige Quelle für die Spieldaten. | – |
| 8 | Nutzungsbedingungen von football-data.co.uk | Erledigt (08.12.2026): als privates, nicht kommerzielles Projekt mit einmaligem Abruf für vertretbar entschieden | – |
| 9 | Anstoßzeit der 685 ausgeschlossenen Spiele und Beleg je Spiel vor 2019/20 | Nur mit einer weiteren Quelle mit Uhrzeit lösbar (z. B. offizielle Spielpläne der Ligen); bis dahin bleiben die Spiele ohne Wetter | Projekt |
| 10 | Webseite und `data/soccer.db` auf Datenstand v2 umstellen | Erledigt (08.12.2026): Datenversion 4, Seite Datenqualität. Offen: `/api/models` rechnet weiter mit dem v1-Wetter (Notebook-Parität) | – |

## Wie geprüft wurde (28.11.2026)

- `soccerdata` 2026.43.0 in einer getrennten Umgebung installiert und `Understat(leagues=["GER-Bundesliga"], seasons="2526").read_team_match_stats()` aufgerufen. Der Abruf scheitert, weil der Endpunkt `https://understat.com/getStatData` dieselbe HTML-Fehlerseite liefert wie der eigene Abruf (`JSONDecodeError`).
- Spaltenschema der Datei mit dem Quelltext von `soccerdata/understat.py` (`read_team_match_stats`) verglichen.
- Spielanzahlen je Saison und Liga sowie Uhrzeiten mit pandas aus `data/seed/Match_statistics_enriched.parquet` ausgewertet.
- Lizenzangaben von Wikidata und die Zitierhinweise von Open-Meteo auf den jeweiligen Seiten nachgelesen.

## Ergänzende Prüfungen (06.12. bis 08.12.2026)

- Gegenprüfung von Datum, Toren und Anstoßzeit gegen football-data.co.uk mit `scripts/gegenpruefung_football_data.py`; Ergebnis in [gegenpruefung-football-data.md](gegenpruefung-football-data.md), Abweichungen einzeln in [gegenpruefung-abweichungen.csv](gegenpruefung-abweichungen.csv).
- Datenstand v2 mit `scripts/datenstand_v2.py` erzeugt; Regeln, Ausschlüsse und Vergleich v1 gegen v2 in [datenstand-v2.md](datenstand-v2.md), ausgeschlossene Spiele einzeln in [datenstand-v2-ausschluesse.csv](datenstand-v2-ausschluesse.csv).
- v1 (`data/seed/Match_statistics_enriched.parquet`) ist unverändert; v2 enthält die 41 Spalten von v1 wertgleich und 12 zusätzliche Spalten.
