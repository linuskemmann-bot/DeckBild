# DeckBild 1.0 – aktueller Abnahmestand

**Stand: 30. November 2026.** Grundlage ist die installierbare Version 0.3.57 RC9. Diese Datei dokumentiert Beobachtungen und bewusst offene Grenzen; sie erklärt nicht alle 33 offline geprüften Konfigurationen zu Hardware-PASS. Die ältere `RELEASE-ABNAHME.md` in der 0.3.57-ZIP ist ein damaliger Stand und enthält inzwischen überholte `OFFEN`-Einträge.

| Bereich | Befund auf Steam Deck OLED | Einordnung für 1.0 |
| --- | --- | --- |
| Update | Nutzer installierte 0.3.49 und später 0.3.57 über die integrierte Updatefunktion. 0.3.57 startete und konnte Fallout 4 verwalten. | **Bestätigt für diese Updatewege**, keine Aussage über beliebige Altversionen. |
| MAKO ×2 in Fallout 4 | Nach erneutem Anwenden startete das Spiel auf dem eingebauten Display. Grüner FG-Statuspunkt; subjektiv sehr flüssig; Steam zeigte etwa 90 FPS. | **Start, zugeordnete MAKO-Aktivitätsmeldung und Nutzbarkeit bestätigt.** Steam-FPS sind keine getrennte native/FG-Messung. XR-FPS unbekannt. |
| MAKO-Rückbau | Unter 0.3.57 bereinigte „Profil zurücksetzen“ die auf frühere Empfehlung manuell eingetragene exakte `mako-run`-Zeile. Nach erneutem MAKO-Anwenden und Beenden waren die Startoptionen nach Rückbau wieder leer. | **Für diesen konkreten Startoptionspfad auf dem Deck bestätigt.** Gesicherte Spieldateien wurden dabei nicht separat byteweise am Deck verglichen. |
| Witcher 3 – Upscaler | Im OptiScaler-Menü wurden nach Wechseln FSR 2.2.1 und FSR 3.1.6 gesehen. Frühere Fotos zeigten FSR 4.1.2 und XeSS 2.0.2, letzteres mit FFX-DX12-Eingang durch AMD FSR im Spiel. | **Diese sichtbaren Auswahlen bestätigt**, keine pauschale Garantie für andere Spiele. |
| Witcher 3 – XeFG | OptiScaler zeigte XeFG „Active“ mit FSR 2.2/3.1; Nutzer berichtete bei weiteren Wechseln über passende Flüssigkeit. | **Menüaktivierung bestätigt; erzeugte FPS nicht getrennt gemessen.** |
| Live-Anzeige | Bei Fallout 4 + MAKO zeigte die aktuelle Version einen grünen FG-Punkt. | **Ein konkretes Laufzeitsignal bestätigt.** Kein genereller Nachweis, dass alle Statusarten und deren Aktualisierung in jedem Spiel funktionieren. |
| Witcher 3 – extremer Einbruch | An einem bestimmten Monsternest westlich von Benkelheim wiederholt bis 1–4 FPS und Schwarzbild, auch mit Spielstandard und FG Aus nach neuerem Save. CD PROJEKT RED erhielt den Bericht. | **Ursache offen.** Die Gegenprobe spricht gegen FSR 4/XeFG als notwendige Bedingung; keine belegte DeckBild-Ursache. Den Fehler nicht erneut zum Test provozieren. |
| RDR2, HelixSR, LSFG-VK | Einzelne frühere Beobachtungen bzw. Offline-Prüfungen; keine abgeschlossene allgemeine Hardwarefreigabe für alle Kombinationen. | **Spiel- und pfadspezifische Grenzen dokumentieren; keine globale Kompatibilitätszusage.** |
| HDR, XR, Standby | HDR und XR wurden in früheren Spielsitzungen verwendet. Eine frühere subjektive Unschärfe nach Standby konnte der Nutzer nicht sicher zuordnen und möchte sie nicht weiter bewerten. | **Keine bestätigte Standby-Regression und kein bestandener Standby-Test.** DeckBild stellt 1080p/120 Hz und HDR nicht selbst ein; deren Stabilität ist nicht pauschal zugesagt. |
| Spielupdates | Witcher 3 5.02 und ein fehlender Upscaler-Eingang wurden beobachtet; ob eine Datei durch das Update ersetzt wurde, blieb unbestätigt. Reparaturpfade wurden offline geprüft. | **Kein bestätigter realer Reparaturtest nach einem Spielupdate.** Bei Konflikt abbrechen und nur eindeutig eigene Dateien reparieren. |
| Steuerkreuz-Scrollposition | Offline korrigiert in 0.3.52; keine ausdrückliche Bestätigung des konkreten Tests „unten → Decky-Zurück-Pfeil“ dokumentiert. | **Sichttest offen; kein Grafik-Backend-Blocker.** |

## Abschluss vor dem 1.0-Tag

1. **Standby:** Der Nutzer verzichtet ausdrücklich auf einen weiteren Unschärfe-Test. Die subjektive ältere Beobachtung ist weder als bestätigter Fehler noch als bestandene Abnahme zu werten und blockiert den normalen Profil-/Updatepfad nicht. Bei später reproduzierbarem Fehler einen konkreten Bericht aufnehmen.
2. **Steuerkreuz:** Die Scrollkorrektur ist offline geprüft, auf dem Deck für genau diese Tastfolge noch nicht bestätigt. Dies bleibt eine offen ausgewiesene UI-Grenze; keine Bestätigung erfinden und keine weiteren Grafiktests dafür verlangen.
3. **Dokumentation und Paket:** Die bestehende ZIP-Dokumentation mit diesem aktuellen Befund abgleichen und bekannte Grenzen benennen. Vollständige installierbare 1.0-ZIP, Offline-Regressionen, Updater-Annahme, GitHub-Release-Asset und tatsächlichen Download mit SHA-256 prüfen.

33 Kombinationen oder viele Spiele erneut zu starten ist keine Bedingung. Wenn ein Test nicht durchgeführt wurde, bleibt die entsprechende Aussage in 1.0 ausdrücklich unbestätigt. Alle Verfahren für jedes Spiel zu garantieren wäre technisch falsch: Für OptiScaler/HelixSR muss das Spiel einen passenden Upscaling-Eingang bereitstellen; externe MAKO-/LSFG-VK-Frame-Generation hat andere Voraussetzungen. Siehe [Funktionsblatt](FUNKTIONSBLATT.md).

## Nachtrag – zentraler Updateweg (30.11.2026)

Nutzer bestätigt Direct Updater zeigt DeckBild 0.3.57 als „Aktuell“. Manifest auf main und inoffizieller Direct-Updater-Kompatibilitätsfix ermöglichen die Quellenprüfung. Dies ist eine bestätigte Anzeige/Quellenprüfung, keine neu ausgeführte DeckBild-Installation über diesen Weg. Der übrige 1.0-Abnahmestand bleibt unverändert. Das separate DeckBild Lab 0.4.1 wurde laut Nutzer über Direct Updater erfolgreich aktualisiert.
