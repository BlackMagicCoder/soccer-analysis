# Fußball-Analyse

```sh
npm install
npm run dev       # /api → http://127.0.0.1:8010
npm run dev:mock  # deterministische Entwicklungsdaten
npx tsc --noEmit
npx vitest run
npm run build
```

Die Seitenreiter gliedern sich in zwei Bereiche:

- Datenbasis: `index.html` (Übersicht und Quellensteckbriefe), `spieldaten.html` (Understat), `stadien.html` (Wikidata), `wetter.html` (Open-Meteo-Wetterabfragen, Datenstand v2), `datenqualitaet.html` (Prüfungen, Herkunft der Anstoßzeit, Wetter v1 gegen v2, ausgeschlossene Spiele, Tor-Abweichungen).
- Auswertung: `verknuepft.html` (zusammengeführte Spieltabelle und berechnete Felder), `fragen.html`, `zusammenfassung.html`.
- Technische Vorschau: `charts.html` (Diagramm-Bausteine).

`daten.html`, `wetter-geo.html` und `zeitverlauf.html` sind statische Weiterleitungen und bleiben im Build erhalten. Insgesamt entstehen zwölf HTML-Dateien.

Die Übersicht lädt die drei Endpunkte `/api/source/understat`, `/api/source/wikidata` und `/api/source/open-meteo`. Zusätzlich versucht sie `/api/quality` für die Stufen der Anstoßzeit und den Steckbrief von football-data.co.uk; ohne Datenstand v2 erscheint dort der Hinweis statt Zahlen. Jede Quellenansicht lädt nur ihren Quellenendpunkt; Spieldaten und Wetter laden zusätzlich `/api/meta` für die Filter. Datenqualität lädt `/api/meta` und `/api/quality`; alle Kennzahlen der Seite kommen aus der API, nur die Prüfquote der Ableitung (98,42 %) und die Angaben zu Wikidata sind als Zitat aus den Prüfdokumenten gekennzeichnet. Verknüpfte Daten und Diagramm-Bausteine verwenden `/api/meta`, `/api/matches` und `/api/stadiums`. Fragen und Zusammenfassung benötigen keine API-Daten.

Spieldaten, Wetter, Verknüpfte Daten und Diagramm-Bausteine haben einen Filterbereich. Wetter und Verknüpfte Daten haben zusätzlich den Schalter „Wetterbasis“ (`wetter=belegt` in der URL): alle Spiele mit Wetter oder nur die mit je Spiel belegter Uhrzeit; die Zahlen auf den Schaltern kommen aus `/api/meta`. Auf Seiten ohne den jeweiligen Schalter werden `geister` und `wetter` ignoriert und unverändert in der URL erhalten. Team und Kalendermonat sind Kreuzfilter (nicht auf der Wetterseite); Wetter- und Ergebnisklassen sind keine Filter. Wetterabfragen enthalten Zeit, Koordinaten und Wetterwerte, für die Filter außerdem Liga, Saison und Herkunftsklasse, aber keine Teams oder Ergebnisse.

Datenstand v2: Angezeigte Anstoßzeiten sind `kickoff_utc` (UTC) mit Kennzeichen der Herkunft (belegt, abgeleitet, ohne Uhrzeit); Spiele ohne belegbare Uhrzeit zeigen „keine belegte Uhrzeit“ und kein Wetter. Maßgeblich ist das v2-Wetter (`w_*_v2`); die v1-Werte sind in der Spieltabelle nur als Vergleichsspalten wählbar. Liefert die API `datenstand: "v1"`, zeigen die Seiten einen Hinweis, Anstoßzeiten gelten als „nicht eingeordnet“ und die Seite Datenqualität meldet den Fehler der API.

Der Mock wird ausschließlich im Vite-Modus `mock` während der Entwicklung geladen; der Produktionsbuild enthält keine Mock-Daten. Datumswerte ohne Zeitzone werden als UTC interpretiert; für die rohe Understat-Uhrzeit (`date`) stimmt das nicht in allen Saisons, deshalb heißt sie in Tabellen „Datum/Zeit laut Understat“. Kachelmenüs bieten Tabelle, Fokus, CSV und bei Diagrammen PNG. Quellenkacheln nennen Quelle, Feld und Darstellung in ihrer Fußzeile.
