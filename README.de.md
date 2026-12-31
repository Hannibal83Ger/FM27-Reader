# LEO Fusion Reader

Eigenständiger experimenteller, lokaler **Nur-Lese-Reader** für Football Manager 27, auch für LEO Coach. Keine Spiel-/Save-Änderung, keine Injektion, kein Tunnel, keine Telemetrie und keine automatische Plugin-Installation. [English / vollständige Befehle](README.md)

Ehemals FM27-Reader 2.0; die Repository-Adresse bleibt unverändert.

## Urheberschaft und KI-Transparenz

Projektidee, Fußballphilosophie, Anforderungen, inhaltliche Ausrichtung und Projektplanung stammen aus menschlicher Arbeit. Die Implementierung und ein großer Teil des eigenen Quellcodes wurden mit KI-Coding-Assistenten unter menschlicher Anleitung, Prüfung und Praxistests erstellt. Die KI-Unterstützung wird transparent offengelegt; das Konzept und die Planung werden nicht der KI zugeschrieben. Externe Komponenten behalten ihre jeweiligen Urheber- und Lizenzhinweise.

## Daten und Grenzen

- Windows x64, Game Pass 27.2.1+2536568 (0.9.2701.0), exakte PE-Build-Prüfung. Andere Builds sind nicht pauschal unterstützt.
- Live-Kader, Attribute, Vertrags-, Taktik-, Aufstellungs- und Familiarity-Kandidaten. Einzelne Abgleiche mit der Oberfläche erfolgten privat; nicht alle Rohfelder oder Arbeitskopien sind bestätigt. Community-Mappings bleiben TEST / COMMUNITY.
- Trainingskalender benötigt einen unabhängigen, manuell erfassten Bildschirmbeleg für drei Wochen. Unbekannte Rohcodes werden nicht umgedeutet; weitere Wochen bleiben Kandidaten.
- Save über fmsave 0.26.3 (separate Installation). Save-Join-UID, native Unique-ID und Live-Person-ID sind verschiedene Schlüssel; Spielerzuordnung nur mit eindeutiger ID, Name und Geburtsdatum sowie Klub/Team. Live-Karriere-UUID ist nicht belegt.
- MatchLens v0.9.2 als getrennte Quelle: vollständige FMLENS2-2.13-Archive verlustfrei, SHA-256-dedupliziert, SQLite-Katalog; Positions-/Ereignisdaten nur soweit dekodierbar. Rohcodes bleiben erhalten. Framing-gültige Dateien mit Decoderlücken werden RAW_FRAMING_ONLY archiviert; offene oder unvollständige Dateien werden übersprungen.
- Kein blindes Verknüpfen zwischen MatchLens und Save, keine Zusicherung fehlender Daten, individueller Anweisungen oder Standards. Keine fremden Spielstände oder Matchdaten enthalten.

## Save-Projektion (Fusion)

Der optionale Save-Adapter nutzt fmsave 0.26.3. Ausschließlich für den getesteten Game-Pass-Build wird ein zusätzlicher gespeicherter Standards-Marker akzeptiert; alle Strukturprüfungen bleiben aktiv. Der private A/B-Abgleich mit 0.20.0 zeigte identische Kernprojektionen für Taktik, Aufstellung, Standards, Kader und Begegnungen. Keine allgemeine Build-Freigabe oder Behauptung über die aktive Live-Taktik. Die CLI gibt nur Anzahlen aus und schreibt keine Dateien.

    python fusion_save.py --save "<PRIVATE_SAVE>.fm" --club-uid <UID> --team-id <TEAM_ID>

## Archiv-Identitaet

MatchLens v0.9.2: Rollen-Anweisungen, Geltungsbereiche, persoenliche Overrides und Gegneranweisungen bleiben als Rohdaten erhalten. Native Spieler- und Klub-Unique-IDs werden vor Spieltag- und Ergebnisabgleich explizit geprueft. Keine automatische Karriere-Verknuepfung, keine Spiel- oder privaten Daten im Repository.

    python fusion_match_identity.py --save <PRIVATE_SAVE>.fm --archive <PRIVATE_MATCH>.fmlens

## Archivprofile und Karrierebelege

Der MatchLens-2.13-Decoder erhält zusätzlich aufgezeichnete Geburtsdaten, Namensbestandteile (ohne lokale Portraitpfade), Spielerprofilfelder, Attribute und Saisonstatistik-Slots. Der UID-Abgleich prüft vorhandene Geburtsdaten und lehnt Widersprüche ab. Drei private Archiv-Regressionsprüfungen: 132 Spielerbeobachtungen mit nativer Unique-ID, Name und Geburtsdatum übereinstimmend; bisherige Projektionen unverändert.

Karrierebelege: gruppiert Save-Revisionen über die durch fmsave in zwei Metadatenabschnitten abgeglichene native Karriere-ID; optional zusätzlicher Hall-of-Fame-Rohpaar-Abgleich mit eindeutigen Staff-UIDs und Geburtsdaten ([fmsave #209](https://github.com/rhiever/fmsave/issues/209)). Privat 16 Dateien und 3 native Gruppen geprüft; die Hall-of-Fame-Bestätigung weist auch Widersprüche separat aus. 32-Bit-IDs können kollidieren, keine automatische Karriere-Verschmelzung.

    python career_evidence.py "<SAVE_1>.fm" "<SAVE_2>.fm"
    python career_evidence.py "<PRIVATE_SAVE>.fm" --hall

## Spezialreader

**NXGN-Jugendrangliste:** Kreuzabgleich einer gespeicherten 50er-News-Liste mit dem separat gespeicherten Award-Podium und eindeutiger Spieleridentität inklusive Altersprüfung. Historisch 50 unterschiedliche Spieler privat bestätigt. Wenn die News nicht mehr vorhanden ist, bleibt der Reader bei `NO_VERIFIED_RANKING`; keine Rekonstruktion fehlender Plätze. CA/PA und Klub sind Werte des Erfassungszeitpunkts. Optional explizite lokale SQLite-Archivierung ohne Überschreiben widersprüchlicher Ranglisten. `--summary` gibt nur Anzahlen aus.

    python nxgn_reader.py "<PRIVATE_SAVE>.fm" --summary
    python nxgn_reader.py --self-test

**Individualtraining (experimentell):** Intensität, schwächerer Fuß, IP-Rollenblöcke, Zusatzfokus und OB-Rolle als Rohdaten bzw. begrenzte Kandidaten. Grundlage: [fmsave #151](https://github.com/rhiever/fmsave/issues/151) auf demselben Build; 159 Spielerbeobachtungen in zwei privaten Save-Revisionen mit eindeutig erkannten Trainingsblöcken. Nicht bestätigte Codes bleiben roh, tatsächliche Trainingsnote/Belastung und sämtliche Rollen-/Positionsbedeutungen sind noch nicht vollständig abgesichert. Der Klubparameter ist die interne Save-Klub-UID.

    python individual_training_reader.py "<PRIVATE_SAVE>.fm" --club-uid <SAVE_CLUB_UID> --include-loans

**Statischer Trainingskatalog:** Python 3.14+; liest die installierte training.fmf und deren JSB-Member. Privat 59 Trainingsdefinitionen und 99 Senioren-Standardpläne bestätigt. Keine Spielassets im Repository und keine Annahme verifizierter Kalender-Rohcodes. `--details` zeigt lokale statische Daten.

    python training_static_reader.py "<LOCAL_GAME_INSTALL>/data/game_simulation/training.fmf"

Der private FMSkynet-Stand umfasst auch geprüfte native Taktik- und Standarddatei-Writer. Dieses öffentliche Repository bleibt bewusst ein Nur-Lese-Reader-Quellcode-Preview; es verändert FM nicht.

## Start

Python 3.12+ (getestet 3.14). Optional fmsave mit `python -m pip install -r requirements.txt`. Alle Ausgaben in einen **persönlichen Ordner außerhalb des Repositories**. Befehle und Witnessformat im [englischen README](README.md).

    python reader20.py --help
    python calendar20.py --help
    python uid_bridge.py --help
    python matcharchive.py --help
    python -m unittest discover -v

MatchLens separat über den [offiziellen Release v0.9.2](https://github.com/osnsyc/FMMatchLens/releases/tag/v0.9.2) installieren. Keine DLLs oder Spielmaterial enthalten. Quellordner und privates Archivziel explizit angeben. `--fast-known` überspringt unveränderte indizierte Dateien; `--report` prüft alle SHA-256. `--summary` liefert eine leichte Übersicht.

## Lizenz

GPL-3.0-or-later; die GPL-Profile stammen aus FMLibreEditor (gepinnt), die MIT-Projekte sind separat attribuiert. [Quellen und Lizenzen](THIRD_PARTY_NOTICES.md). Keine offizielle Verbindung zu Sports Interactive/SEGA.


### Live-MatchLens-HTTP (optional)

    python analysis_live.py --club-uid <NATIVE_CLUB_UID>
    python analysis_live.py --club-uid <NATIVE_CLUB_UID> --raw --out "<PRIVATE_DIR>/live-match.json"

Der tatsächliche LEO-Liveadapter liest vier freigegebene GET-Pfade an 127.0.0.1:16726, ohne Weiterleitungen, Schreibzugriff oder Remote-Host. Match-ID und menschlich kontrollierter Klub werden geprüft; Rohfelder und unbekannte Ereigniscodes bleiben bei `--raw` erhalten. Ereignisnamen sind TEST / COMMUNITY. Die API-Stichprobe ist kein vollständiges Spielarchiv. JSON ausschließlich privat halten.


## Experimental source update / Experimenteller Quellcode
[Source preview, provenance and limits](experimental/README.md)

### Native Bewegungsdaten (2.13)
Frame- und finale Spielerprojektion behalten `speedCentimetersPerSecond`, `angleDegrees` (null bei explizit unbekannter Richtung) und quantisierte kumulierte `distanceM` entsprechend dem [v0.9.2 Frame-Codec](https://github.com/osnsyc/FMMatchLens/blob/v0.9.2/src/FMMatchLens.Plugin/Services/ArchiveFrameCodec.cs). Es sind native Archivbeobachtungen, keine aus XY berechneten Schätzwerte oder Spielerattribute. Private Vollframe-Prüfung mit positiven Bewegungswerten; drei reale Archive ergeben unveränderte bisherige Projektionen. Bereits zwischengespeicherte Auswertungen müssen neu gelesen werden; Originalarchive bleiben unverändert. v0.10.0 ändert das Format von 2.13 auf 2.18; 2.14–2.18 bleiben in dieser Version bewusst nicht freigegeben.

### Native RatingResearch-Eingaben (2.13, optional)

`python rating_research.py --archive "<PRIVATE_MATCH>.fmlens" [--details]`

Der optionale Leser erhaelt den nativen 36-Byte-Statistikvektor (29 typisierte Felder, u.a. Open-Play-xA, Abseits, herausgespielte Chancen, Pressing, Ballverluste und Sprints), interne Rating-Rohwerte, Rollenmasken, rohe Rating-Ereignisse und archivierten Match-Kontext samt Basiswert. `Candidate`-Felder behalten die Unsicherheit der Upstream-Quelle. Keine Behauptung einer bestaetigten Engine-Notenformel. Standardprojektionen bleiben unveraendert. Vollstaendiger Durchlauf gleicht Abschlussindex, Chunk-Header und Frameanzahl ab. `--details` liefert private zuletzt beobachtete Spielerzeilen; Standardausgabe aggregiert. Quellen: [ArchiveFrameCodec](https://github.com/osnsyc/FMMatchLens/blob/v0.9.2/src/FMMatchLens.Plugin/Services/ArchiveFrameCodec.cs), [typisierte Modelldefinition](https://github.com/osnsyc/FMMatchLens/blob/v0.9.2/src/FMMatchLens.Plugin/Domain/RealtimeTickFrame.cs), [ArchiveReader](https://github.com/osnsyc/FMMatchLens/blob/v0.9.2/src/FMMatchLens.Plugin/Services/ArchiveReader.cs). Drei private echte 2.13-Archive mit identischer bisheriger Projektion. Keine Spieldateien oder Aufnahmen veroeffentlicht.

### Native Spielerattributvorlagen (FMF/ATP, separat von Taktiken und Saves)

`python native_attribute_template.py "<EIGENE_ATTRIBUTVORLAGE>.fmf" [--details]`

Windows, Python 3.14 (Standardbibliothek-Zstandard und Windows-.NET-Memberdecoder). Liest eigene native `pta.` Schema 1 Exporte; die geprueften 89 Payloadbytes enthalten CA, Persoenlichkeit, 15 Positionen, 52 Attribute und zwei Fusswerte. `--details` gibt Roh- und Anzeigewerte lokal aus. **Kein Trait-/Perk-Feld** in diesem bestaetigten Format; kein vollstaendiges Spielerprofil oder Save-Writer. 14 private vorhandene Vorlagen erfolgreich gelesen. Der getrennte private LEO-Writer erzeugt neue Attributvorlagen aus eigenen Exporten, aendert gezielt CA/Attribute/Positionen/Persoenlichkeit/Fuesse, erhaelt nicht geaenderte Felder, lehnt Trait-Felder ab und prueft Container/Payload-Roundtrip. Ingame-Import bleibt separat zu pruefen. Dieses oeffentliche Repository enthaelt nur den lesenden Adapter und erfundene Tests, keine privaten Writer, Originalexports oder Spielerdaten. Quellen: [FMF-Memberstruktur](https://github.com/SemHiel2003/fm27-trainer/blob/main/docs/TECHNICAL.md), [fmsave-Modellreihenfolge](https://github.com/rhiever/fmsave/blob/main/src/fmsave/models/players.py). Private Taktik- und Standardwriter bleiben unveraendert erhalten.


### Native Taktikexporte lesen (FMF, cat. 0x42/0x44)

    python native_tactic_reader.py "<EIGENE_TAKTIK>.fmf" --details
    python native_tactic_reader.py "<EIGENE_TAKTIK>.fmf" --archive "<PRIVATES_MATCH>.fmlens" --club-uid <NATIVE_VEREINS_UID>

Liest 22 geordnete MB-/OB-Slots, Rollen, PI-Masken und rohe Markierungsdaten, Mentalitaet, Team-Instruktionsbytes und Phasenzuordnung. 47 von 48 privaten Exporten (30 Schema 0x42, 17 Schema 0x44, 4.319 PI-Zeilen) validiert. Ein begrenzter, nicht referenzierter vorderer Datenblock wird nur beim Taktiklesen zugelassen; der normale FMF-Verzeichnisreader bleibt standardmaessig strikt. Unbekannte Slotformate werden abgelehnt, Trailer nicht interpretiert; Nichtstandard-Markierungen bleiben Kandidaten. Der Vergleich prueft ein abgeschlossenes MatchLens-Archiv und vergleicht die erste beobachtete Command- oder Processing-Konfiguration. Exakte Gleichheit erfordert alle 22 Positionen/Rollen/PI, Phasenzuordnung, Mentalitaet und Teambytes inklusive Nullsuffix; Nichtstandard-Markierungen werden nicht als exakt gewertet. Keine Gleichheit oder Mehrdeutigkeit wird explizit ausgegeben. Keine Behauptung des Originaldateinamens, des aktiven Saveslots oder der Karrierebindung. Keine Spiel-/Save-Schreibzugriffe. Quellen: [FMF-Format](https://github.com/SemHiel2003/fm27-trainer/blob/main/docs/TECHNICAL.md), [oeffentliche Taktikformat-Forschung](https://github.com/jamespheffernan/fm-tactics-creator), [MatchLens v0.9.2](https://github.com/osnsyc/FMMatchLens/tree/v0.9.2). Keine privaten Taktiken/Archive veroeffentlicht.


### Gespeicherter Trainingskalender (build-spezifische Beobachtung)

    python training_calendar_reader.py "<EIGENE_SAVE_KOPIE>.fm" --club-uid <NATIVE_VEREINS_UID> --week YYYY-MM-DD

Sieben geordnete Tage mit je drei Einheiten, Rohcode, unveraenderter Upstream-Enum und separat beobachtetem deutschen UI-Label. Auf Build 27.2.1+2536568 wurde eine komplette sichtbare Woche (21 Zellen) abgeglichen; kontrollierte einzelne Aenderung 300 (Pause) zu 301 (Erholung) bei 20 identischen anderen Zellen. Zusaetzlich beobachtet: 100 (Geheimtraining, abweichend von der Community-Liste), 102, 107, 108, 200, 402, 500. Keine Uebertragung auf andere Builds, keine Aussage zu absolviertem Training, realer Belastung oder Wirkung. Quellen: [fmsave Training](https://github.com/rhiever/fmsave/blob/main/src/fmsave/models/training.py), [FM27 Trainer](https://github.com/SemHiel2003/fm27-trainer). Keine privaten Saves oder UI-Aufnahmen publiziert.


### Gespeicherte trainingsnotenartige Viererfolge (experimentell, lesend)

    python training_rating_sequence.py "<EIGENE_SAVE_KOPIE>.fm" --club-uid <NATIVE_VEREINS_UID> [--include-loans] [--details]

FM27 27.2.1+2536568 und fmsave 0.26.3: Im Trainingsmanager eine gezaehlte Tabelle mit Selector, Marker und vier Float-Werten je Zeile. Strukturell in drei privaten Revisionen bestaetigt (52/54/54 Zeilen); native Spieler-UID nur ueber den eindeutigen Index desselben Saves. Im gleichdatigen Ingame-Abgleich entsprach der letzte Float 10 von 17 sichtbaren Trainingsnoten innerhalb 0,011. Sieben Abweichungen: **nur Kandidat fuer einen Notenverlauf**, keine verifizierte aktuelle Bildschirmnote, keine gesicherten Stichprobendaten oder reale Trainingsbelastung. Unbekannte/mehrdeutige Tabellen werden abgelehnt. Keine privaten Daten publiziert. Quelle fuer Trainingsmanager/Selector: [fmsave Training Reader](https://github.com/rhiever/fmsave/blob/main/src/fmsave/readers/training.py); Viererfolge eigenstaendig in eigenen Saves beobachtet, Semantik nicht durch Upstream bestaetigt.

Optionale Spielerdetails enthalten zusaetzlich die unveraenderten Save-Rohwerte fuer Kondition, signierte Ermuedung, Spielpraxis und eingestellte individuelle Trainingsintensitaet. Diese sind keine tatsaechliche Trainingsbelastung oder aktuelle medizinische Freigabe.


### Native taktische Trainingshistorie (lesend)

    python tactical_training_history.py "<EIGENE_SAVE_KOPIE>.fm" --club-uid <SAVE_VEREINS_UID> [--include-loans] [--details]

Gezaehlte Selector-Historientabelle aus training_man (FM27 27.2.1+2536568, fmsave 0.26.3). Eigenstaendig erkannte Save-Serialisierung: 13-Byte-Records, die dem in [FMLibreEditor Familiarity](https://github.com/tozmoz/FMLibreEditor/blob/main/crates/fmlibre-core/src/familiarity.rs) beschriebenen 12-Byte-Live-Layout plus Marker nach dem Tageswort entsprechen. Rohdaten fuer Bereich, Option, Formationscode, Flags und Faktoren bleiben erhalten; Referenzlabels sind getrennt. Zwei private Revisionen: je 74 Personen und 39.998 / 40.026 Eintraege, gezaehlter Block schliesst exakt. Selector nur ueber eindeutigen Spielerindex desselben Saves aufgeloest. Kein absolutes Jahr, keine tatsaechliche Anwesenheit, aktive Taktik oder aktuelle Vertrautheits-Prozentzahl abgeleitet; die Live-Vertrautheitswerte sind eine andere Datenquelle. Keine privaten Daten publiziert.


### Gespeicherte persoenliche taktische Vertrautheit (lesend)

    python saved_player_familiarity.py "<EIGENE_SAVE_KOPIE>.fm" --club-uid <SAVE_VEREINS_UID> [--include-loans] [--details]

Eigenstaendig dekodierter FM27 27.2.1+2536568 Spielerrecord: Marker, gezaehlte 19-Byte-Formationsrecords, sechs gezaehlte 5-Byte-Optionslisten, Datumswort und Flag. Rohwerte (0..10000), Options-IDs, vollstaendige 13-Byte-Formationsschluessel und doppelte Schluessel bleiben erhalten. Quelle fuer Live-Layout und Skala: [FMLibreEditor Familiarity](https://github.com/tozmoz/FMLibreEditor/blob/main/crates/fmlibre-core/src/familiarity.rs), [FM27 Trainer](https://github.com/SemHiel2003/fm27-trainer/blob/main/docs/TECHNICAL.md). Privater Vergleich zwischen Save und Live an verschiedenen Tagen: 24 stabile Spieleridentitaeten, 143/144 gleiche Optionsmengen, alle 885 Live-Optionsschluessel im frueheren Save, 721/725 Formationsschluessel-Vorkommen gemeinsam. Keine Gleichheit der Werte ueber verschiedene Tage oder unabhaengige Karrierebindung behauptet. Zwei private Save-Revisionen: 158/158 Spielerrecords, 4.751 Optionen und 3.468 Formationswerte. Persoenliche Vertrautheit und Trainingshistorie getrennt; keine verifizierte kombinierte aktuelle UI-Prozentzahl. Keine privaten Daten publiziert.


### Taktikbezogene Vertrautheitsprojektion (sechs Bereiche, Referenzmodell, lesend)

    python tactical_familiarity_projection.py "<EIGENE_SAVE_KOPIE>.fm" "<EIGENE_TAKTIK>.fmf" --club-uid <SAVE_VEREINS_UID> [--include-loans] [--details]

Verknuepft persoenliche Record-Werte und Trainingshistorie desselben Saves anhand sechs Optionscodes aus dem Teamvektor einer expliziten Taktikdatei. Das oeffentliche [FMLibreEditor Optionsmodell](https://github.com/tozmoz/FMLibreEditor/blob/main/crates/fmlibre-core/src/tactical_areas.rs) und [Historien-/Recordmodell](https://github.com/tozmoz/FMLibreEditor/blob/main/crates/fmlibre-core/src/familiarity.rs) wurden eigenstaendig in Python umgesetzt und mit Referenzvektoren getestet. Separate Record- und Historien-Anteile, daraus ganzzahliges Mittel der sechs Optionsbereiche. **Keine verifizierte aktuelle Bildschirmprozentzahl**: Formbereiche 6/7 bewusst offen, FMF nicht als aktive Taktik behauptet, fehlende Historie nicht stillschweigend 0.

Korrektur: Die bisherigen Referenzlabels stammten aus der Session-Code-Reihenfolge; diese ist nicht die Reihenfolge der persoenlichen Vertrautheitsbereiche. FMLibre-Optionsmodell plus MatchLens-Bitkatalog zeigen 0 Pressinglinie, 1 Pressingintensitaet, 2 Pressingfalle, 3 Passstil, 4 Spielaufbau, 5 Chancenkreation, 6 Formation mit Ball, 7 Formation ohne Ball. Fruehere Labels bleiben als priorSessionCodeReferenceLabel erhalten. Keine Veraenderung der Roh-IDs, Werte oder Zaehlungen. Formbereiche sind Referenzzuordnungen; Bit 13 des Formtags trennt beide auch im privaten Save.

### Formations-Tag-Verknuepfung (lesend)

    python tactical_shape_evidence.py "<EIGENE_SAVE_KOPIE>.fm" --club-uid <SAVE_VEREINS_UID> [--include-loans] [--details]

Verknuepft die zwei getrennt dekodierten Save-Quellen per nativer Spieler-ID und rohem 16-Bit-Formtag. Bit 13 trennt in diesem Build die beiden historischen Formbereiche, alle Formevents haben Flag 1 und Option 255. Je Tag werden ein, mehrere oder keine verschiedenen persoenlichen Schluessel unterschieden; doppelte Record-Zeilen und Originalwerte bleiben erhalten. Auch ein einzelner passender Schluessel beweist nicht, welche volle Formation ein Event erzeugte. Die Historie enthaelt nicht den ganzen 13-Byte-Schluessel; Kollisionen sind real. Keine explizite Taktik-Form-Zuordnung, aktuelle UI-Prozentzahl oder Formationsgleichheit behauptet. Referenz: [FMLibreEditor Familiarity](https://github.com/tozmoz/FMLibreEditor/blob/main/crates/fmlibre-core/src/familiarity.rs), dort bleibt der exakte Vergleich der aktuellen Formation ebenfalls offen.

### Spieler-Vereins-/Nationskohäsion (Save oder Live, lesend)

    python team_cohesion.py --save "<EIGENE_SAVE_KOPIE>.fm" --club-uid <SAVE_VEREINS_UID> [--include-loans] [--details]
    python team_cohesion.py --pid <FM_PID> --club-uid <NATIVE_VEREINS_UID> [--details]

Eigenstaendig dekodierte gespeicherte Kohäsionsliste in FM27 27.2.1+2536568 nach validierter nichtleerer Personen-Relationstabelle: Marker ff, u32-Anzahl, 7-Byte-Eintraege (u32 lokaler Index, Art, Wert, Flag). Live nutzt den vorhandenen build-geprueften Nur-Lese-Adapter und das [dokumentierte FMLibreEditor-Layout](https://github.com/tozmoz/FMLibreEditor/blob/main/docs/recon/fm27-steam-macos.md#team-cohesion) (8 Byte inkl. Padding; Ursprungsforschung FM27 Editor). Vereinsreferenzen ueber lokalen Vereinsindex aufloesen, Nationsindex roh erhalten. Fehlende Werte nie mit Null auffuellen; fehlende/leere vorgelagerte Relationstabelle bleibt unverifiziert. Zwei Save-Revisionen: 158/158 Spielerrecords. Privater Vergleich aufeinanderfolgender Spieldaten mit nativer Spieler-ID und Geburtstag: 68/68 identische Werte/Flags fuer 25 Senior-Spieler. Live-Lesung prueft Save-Witness und Kaderstabilitaet zweimal. Mittelwerte sind beschreibend, keine verifizierte FM-Mannschaftsgefuege-Anzeige oder Hierarchie.
