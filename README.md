# DeckBild

Decky-Plugin für Upscaling und Frame Generation auf dem Steam Deck.

- [Funktionsblatt und Spielvoraussetzungen](FUNKTIONSBLATT.md): Welche Spieleingänge die Upscaler brauchen, welche Frame-Generation-Verfahren unabhängig davon arbeiten und was die Live-Diagnose tatsächlich nachweist.
- [Aktueller Abnahmestand vor 1.0](ABNAHME-1.0.md): Tatsächlich geprüfte Deck-Fälle, offene Grenzen und die wenigen verbleibenden Release-Entscheidungen.
- [Installierbarer GitHub-Release](https://github.com/linuskemmann-bot/DeckBild/releases/latest): Die **DeckBild-*.zip** als Asset installieren; GitHubs automatisch erzeugtes „Source code“-Archiv enthält nur die Repository-Dateien und Patches, nicht das vollständige installierbare Plugin.

Die Versionen vor 1.0 sind Release Candidates. Profile bei beendetem Spiel anwenden und die tatsächliche Ausgabe im Spiel prüfen. Der aktuell vollständige Plugin-Quellcode liegt in der installierbaren ZIP; das Repository dokumentiert Änderungen in `patches/`.

## Updatekanal und verwandte Komponenten

- **DeckBild 0.3.57 (RC9)**: aktuelles reguläres [Release](https://github.com/linuskemmann-bot/DeckBild/releases/tag/v0.3.57); Direct-Updater-Anzeige „Aktuell“ auf dem Steam Deck am 30.11.2026 vom Nutzer bestätigt. Siehe weiterhin [Abnahmestand](ABNAHME-1.0.md); 1.0 ist noch nicht freigegeben.
- Das Manifest [plugin.json](plugin.json) entspricht der Identität des veröffentlichten Plugins. Direct-Updater-Quelle: `linuskemmann-bot/DeckBild`.
- [DeckBild Lab](https://github.com/linuskemmann-bot/DeckBild-Lab) ist ein eigenständiges Diagnoseplugin mit eigenen Releases. Nicht als DeckBild-Update installieren; keine automatisch aktivierte Realism-Bildverarbeitung.
- [Realism-Forschung](https://github.com/linuskemmann-bot/DeckBild/tree/experimental/realism-lite/experiments/realism-lite) liegt in einem getrennten Branch; synthetische Hardwaretests belegen keine allgemeine Spieleintegration.
- [Inoffizieller Direct-Updater-Kompatibilitätsfix](https://github.com/linuskemmann-bot/DeckBild/releases/tag/direct-updater-fix-0.2.6) ist ein separates Vorabrelease, **kein** DeckBild-Update. Originalprojekt: https://github.com/nukeador/deckyup.

## Reproduzierbarkeit

Der Hauptbranch enthält derzeit Dokumentation, Manifest und Patches, nicht den vollständigen Build-Quellbaum. Der letzte installierbare Quellstand befindet sich im Release-Asset. Vollständigen, reproduzierbaren Source-/Build-/Test-Prozess für DeckBild separat aufbauen; keine Mischung mit Lab-Releases. Ein eigenes Lizenzdokument für den Hauptcode ist noch nicht hinterlegt; Lizenzstatus vor öffentlicher Weiterverwendung klären.
