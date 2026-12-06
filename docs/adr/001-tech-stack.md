# ADR 001 – Tech-Stack für CarLearn (Android-Auto-App)

- Status: Akzeptiert
- Datum: 2026-12-06

## Kontext

CarLearn ist eine Lern-App, die im Auto über Android Auto genutzt wird: Audio-Lektionen mit synchronisierten Visuals (Cues/Artwork). Präferenz des Nutzers: React oder .NET, sofern für Android Auto tragfähig; sonst entscheidet das Team.

Android Auto erlaubt Drittanbieter-Apps nur in festen Kategorien. Für CarLearn passt **Media**: Die App stellt einen `MediaLibraryService` bereit, Android Auto rendert die Oberfläche selbst. Die Car App Library (Templates) ist nur für zugelassene Kategorien (Navigation, POI, IoT, Messaging …) offen – Lern-/Quiz-Apps gehören nicht dazu.

## Optionen

1. **Natives Kotlin** + Jetpack Compose + AndroidX Media3
2. **React Native** + nativer Kotlin-Modul für MediaBrowserService/Media3 bzw. Car App Library
3. **.NET MAUI** + Android-Bindings für Media3/Car App Library

## Bewertung

| Kriterium | Kotlin + Media3 | React Native + Kotlin-Modul | .NET MAUI + Bindings |
|---|---|---|---|
| Android-Auto-Support | Erstklassig, Media3 ist Googles Referenz | Kein offizieller Support; Auto-Kern (Service, Session, Browse-Tree, Player) muss ohnehin in Kotlin entstehen und läuft ohne JS-Runtime im Hintergrund | Keine gepflegten offiziellen Media3-/Car-App-Bindings; Eigenbindings über AndroidX-Versionen fehleranfällig |
| Architektur | Ein Stack, eine Sprache | Zwei Runtimes + Bridge, Playback-/Cue-Zustand über Bridge synchronisieren | C# + Java/Kotlin-Interop, Debugging über Interop-Grenze |
| CI | Gradle + GitHub Actions, schnell, Standard | Node + Metro + Gradle, mehr Toolchain | `maui-android`-Workload + Android SDK, langsame Builds |
| Testbarkeit | JUnit für Cue-Engine, Robolectric, Media3-Test-Utils, Compose-UI-Tests, Desktop Head Unit | JS-Tests nur für UI; Auto-Kern braucht trotzdem Kotlin-Tests → doppelte Infrastruktur | xUnit für C#-Logik; Media/Auto-Teil durch Bindings kaum isoliert testbar |
| Play-Release / Auto-Review | AAB via Gradle, `automotive_app_desc.xml`, Media-Kategorie – Googles Review-Checkliste bezieht sich genau auf diese APIs | Möglich, aber Review prüft das native Service-Verhalten im Kotlin-Modul; RN bringt nur Bundle-Größe und Startzeit | Möglich (AAB via `dotnet publish`), aber Auto-Konformität hängt an selbstgepflegten Bindings → hohes Risiko bei Review-Ablehnungen und AndroidX-Updates |

## Entscheidung

**React Native: verworfen. .NET MAUI: verworfen. Die App wird nativ in Kotlin mit Jetpack Compose und AndroidX Media3 entwickelt (Android-Auto-Media-App).**

In beiden Cross-Platform-Varianten müsste der Auto-relevante Kern trotzdem nativ in Kotlin entstehen; der Cross-Platform-Anteil brächte nur zusätzliche Runtime, Bridge, Toolchain und Test-Infrastruktur.

Die Content-Pipeline läuft **lokal in Python (CarLearn Studio) mit dem GitHub Copilot SDK**, siehe ADR 002. Sie erzeugt Lektionen und Cue-Pakete.

## Konsequenzen

- Gradle-Multimodul-Projekt (App, Playback, Cue-Engine, Design-System).
- Pipeline lokal in Python (Studio), siehe ADR 002; kein .NET-Backend, keine Server-Dienste außer dem KI-Modell über GitHub Copilot.
- CI: `android-ci`, `studio-ci`, `codeql`.
- **`.clpkg`** ist die versionierte Schnittstelle zwischen Studio und Kotlin-App.
- iOS/CarPlay ist nicht Teil dieser Entscheidung und wird bei Bedarf in einer eigenen ADR behandelt.
