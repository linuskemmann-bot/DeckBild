# DeckBild – Funktionsblatt und Spielvoraussetzungen

**Stand: 30. November 2026 · DeckBild 0.3.57 (Release Candidate 9).** DeckBild ist ein Decky-Plugin für Steam-Spielprofile auf dem Steam Deck OLED. Es verwaltet ausgewählte Upscaler und Frame-Generation-Komponenten, ihre Installation, Anwendung, Diagnose und den sicheren Rückbau. Ein Profil ist eine angeforderte Konfiguration, kein universeller Nachweis tatsächlich berechneter Bilder.

## Kurz erklärt: Was braucht das Spiel?

| Gewünschte Funktion | Voraussetzung im Spiel | Was DeckBild tut |
| --- | --- | --- |
| FSR 2.2, FSR 3.1, FSR 4, XeSS oder Auto über OptiScaler | Ein von OptiScaler abfangbarer **zeitlicher** Upscaling-Eingang, etwa DLSS 2+, FSR 2+ oder XeSS, muss im Spiel oder durch eine gesonderte kompatible Modifikation vorhanden und aktiv sein. | Wählt den OptiScaler-Ausgang, installiert Dateien und setzt die Startoptionen. Das Spiel liefert weiterhin den Eingang. |
| HLX FSR 4 Lite oder HLX DLSS über HelixSR Scaler | Passender vom Spiel aufgerufener DLSS-, FSR- oder XeSS-Eingang; für HLX DLSS muss das Modell lokal eingerichtet sein. | Wählt die HelixSR-Ausgabe und verwaltet die zugehörigen Dateien. |
| MAKO FG ×2 | Kein DLSS-/FSR-Menü nötig; ein funktionierender Vulkan-Präsentationspfad und kompatibler Renderer sind erforderlich. | Startet das Spiel über ein privates MAKO-Profil mit 2×-Anforderung. |
| LSFG-VK ×2 | Kein zeitlicher Upscaling-Eingang nötig; eigene Steam-Lizenz und Installation der passenden Lossless-Scaling-Version sowie funktionierender Vulkan-Layer erforderlich. | Setzt ein privates LSFG-VK-Profil. |
| XeFG ×2 oder FSR Frame Generation ×2 über OptiScaler | Kompatibles OptiScaler-Profil und geeigneter Spiel-/Grafikpfad, insbesondere für OptiFG DirectX 12; echte Ausgabe je Spiel prüfen. | Konfiguriert FG-Eingang und -Ausgang sowie benötigte Bibliotheken. |

**Input und Output sind verschieden.** In Witcher 3 wurde mit AMD FSR im Spiel `Input: FFX-DX12` und XeSS als OptiScaler-Ausgabe beobachtet. Man muss also nicht zwingend denselben Namen im Spiel und in DeckBild wählen. Ein im Spiel vorhandenes XeSS ohne DeckBild kann bereits selbst XeSS ausgeben; DeckBild ist dann für diesen einen Zweck nicht nötig. Ein einfaches TAA- oder räumliches FSR-1-Menü genügt nicht automatisch als zeitlicher OptiScaler-Eingang. Die konkrete API und DLL-Einstiegsroute können pro Spiel abweichen. OptiScalers allgemeine DX11-/Vulkan-Unterstützung erweitert **nicht automatisch** DeckBilds derzeitige OptiScaler-/HelixSR-Einrichtung, die auf Windows-Spiele unter Proton mit DX12-Pfad zugeschnitten ist (RDR2 verwendet einen besonderen WinMM-Einstieg).

**Fallout 3 / Fallout 4:** MAKO FG oder LSFG-VK können prinzipiell ohne eingebaute FSR-/DLSS-Auswahl genutzt werden, sofern der jeweilige Layer im Spiel tatsächlich funktioniert. In Fallout 4 wurde MAKO FG ×2 auf dem Steam Deck OLED gestartet und als aktiv gemeldet; der Nutzer berichtete flüssige Darstellung, und das Profil ließ sich wieder vollständig zurücksetzen. Das ist kein Fallout-3-Test. FSR 4 oder XeSS in einem Spiel ohne abfangbaren zeitlichen Eingang lässt sich durch bloßes Auswählen in DeckBild nicht einschalten. Ein separater, spielspezifischer Upscaler-Mod könnte einen solchen Eingang schaffen; dessen Installation und Kompatibilität sind keine DeckBild-Funktion und werden hier nicht zugesagt. SteamOS-/Gamescope-Skalierung eines fertigen Bildes ist eine andere Technik als FSR 4 im Spiel.

## Auswahl und Bedienung

- **Spielstandard** belässt das spielinterne Upscaling beim Spiel. Zusammen mit FG **Aus** ist „Profil zurücksetzen“ der sichere Rückbau; MAKO oder LSFG-VK sind auch mit Spielstandard kombinierbar.
- **Auto, FSR 2.2, FSR 3.1, FSR 4, XeSS** wählen OptiScaler-Ausgänge. FSR 4 verlangt passende AMD-/Proton-Komponenten; auf dem Deck wird für die geprüfte OptiScaler-0.9.5-Konfiguration INT8 Lite gewählt.
- **HLX FSR 4 Lite, HLX DLSS** verwenden HelixSR Scaler; HLX DLSS benötigt den vorherigen lokalen Modellbau.
- **MAKO FG, LSFG-VK, XeFG, FSR Frame Generation** sind die angebotenen FG-Wege mit 2×-Auswahl. Nicht jede Kombination wird angeboten; das Backend weist nicht vorgesehene Kombinationen ab. MAKO und LSFG-VK sind externe Präsentationswege, XeFG und FSR-FG laufen über OptiScaler.
- **Anwenden** schreibt das gewählte Profil bei beendetem Spiel; anschließend Spiel neu starten. **Updates** verwaltet Plugin und Komponenten getrennt. Ein später installiertes Komponentenupdate wird bei einem bereits eingerichteten Spiel beim nächsten Anwenden übernommen.
- DeckBild bewahrt gesicherte Originaldateien und Startoptionen und bricht bei unbekannten Dateikonflikten ab. Bei der zuvor auf Anleitung manuell eingetragenen exakten MAKO-Startoption gibt es ab 0.3.57 eine eng begrenzte Rückbauausnahme, sofern das gesicherte Original leer ist. Wiederholtes Anwenden wurde offline auf Wrapper-Duplikate geprüft.

## Was bedeutet „Live“?

Die Live-Diagnose aktualisiert bei geöffnetem Panel den zugeordneten Spielprozess und zeigt einen farbigen Statuspunkt sowie die letzte Prüfung. Ein grüner Punkt für MAKO beruht auf einem zugeordneten Laufzeitsignal und einer geladenen Rendererbibliothek. Bei OptiScaler oder HelixSR bestätigt eine geladene DLL zunächst ihren Einstieg, **nicht** zwangsläufig den gewählten Upscaler-Ausgang oder erzeugte Zwischenbilder. Eine positive Anzeige der Komponenten ist keine GPU-Bildmessung. Native und ausgegebene FPS bleiben ohne getrennte verlässliche Messquelle leer; der 2×-Multiplikator wird nicht als gemessene Bildrate ausgegeben. Eine Funktion namens „Force Live“ gibt es in DeckBild 0.3.57 nicht.

## XR-Brille, HDR und Auflösung

DeckBild wählt weder 1080p noch 120 Hz an der Brille. SteamOS, Spiel und Brille bestimmen Ausgabeauflösung, Bildrate und HDR. Höhere Render- oder Ausgabeauflösung kann die Basisbildrate und den FG-Eindruck verändern. Der Fallout-4-MAKO-Test auf dem eingebauten Display beweist deshalb keine bestimmte FPS-Zahl an einer XR-Brille. Für die Plugin-Abnahme ist kein wiederholter identischer MAKO-Test allein wegen der Brille nötig; XR-/HDR-/Standby-Verhalten bleibt ein eigener Erfahrungswert, keine DeckBild-Funktion.

## Einordnung gegenüber anderen Plugins

DeckBild bündelt eine bewusst kleine Auswahl von OptiScaler-, HelixSR-, MAKO- und LSFG-VK-Profilen in einer Spielauswahl, mit komponentenweisen Updates, Konfliktprüfung, Rückbau und vorsichtiger Live-Diagnose. Sein Schwerpunkt ist ein einfacher, reversibler Wechsel dieser Profile. Die 33 vorgesehenen aktiven Kombinationen und ihre gerichteten Wechsel wurden offline mit Testdateien geprüft. Reale GPU-/Spielkompatibilität folgt daraus nicht.

Das ist **keine behauptete Exklusivität**: MAKO Decky bietet umfassendere MAKO-Einstellungen einschließlich Scaling und Shader; Decky LSFG-VK bietet mehr FG-Multiplikatoren und Layer-Regler; DeckyMultiFrameGen und Decky FrameGen Hub bündeln ebenfalls mehrere Backends und weitere Optionen. DeckBild verzichtet derzeit auf diese Breite zugunsten einer engeren Oberfläche und ausdrücklich begrenzter Statusaussagen. Es ist unabhängig von den genannten Projekten und verwendet deren Komponenten nach deren jeweiligen Bedingungen.

## Prüfstand und Grenzen

Der Nutzer hat auf dem Steam Deck OLED unter anderem OptiScaler-Ausgaben FSR 2.2, FSR 3.1, FSR 4 und XeSS in Witcher 3 gesehen. Für Fallout 4 meldete er MAKO FG ×2 mit grünem Status, flüssiger Darstellung und erfolgreichem Rückbau der Startoption. Es gibt keinen Nachweis, dass jedes angebotene Verfahren in jedem Spiel aktiv wird. RDR2/WinMM, HLX DLSS, Standby/HDR und XR-Ausgabe haben dokumentierte offene Grenzen; siehe `RELEASE-ABNAHME.md` in der installierbaren ZIP. Version 0.3.57 ist noch ein Release Candidate vor 1.0.

### Primärquellen

- DeckBild: [Release 0.3.57](https://github.com/linuskemmann-bot/DeckBild/releases/tag/v0.3.57) und Quellpatch `patches/DeckBild-0.3.57.patch`.
- [OptiScaler: Eingänge, Ausgänge, API und OptiFG](https://github.com/optiscaler/OptiScaler); [Kompatibilitätsliste](https://github.com/optiscaler/OptiScaler/wiki/Compatibility-List).
- [HelixSR: Scaler, Modelle und Spieleingänge](https://github.com/lonewolf0622/HelixSR).
- [MAKO: Renderer und Decky-Plugin](https://github.com/eugeniosegala/MAKO).
- [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk); [DeckyMultiFrameGen](https://github.com/MWGIH/DeckyMultiFrameGen); [Decky FrameGen Hub](https://github.com/davnozdu/Decky-FrameGen-Hub).
