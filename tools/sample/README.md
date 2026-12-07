# Beispielpaket-Generator (`tools/sample`)

Dieses Skript erzeugt das Paket `app/src/main/assets/packages/ab730.clpkg`, das der App beiliegt: einen AB-730-Auszug mit 4 Kapiteln, 17 Segmenten, 13 Visuals und rund 155 s Audio. Der Text ist eine eigene Zusammenfassung in eigenen Worten und kopiert nichts von Microsoft Learn.

Gleichzeitig ist das Skript ein **Prototyp der M2-Pipeline**: Es nutzt Offline-TTS mit sherpa-onnx und Piper `de_DE-thorsten-high` (CC0), resampelt auf 24 kHz, kodiert MP3 mit `lameenc` (mono, 64 kbit/s) und rendert die Visuals mit Pillow. Jedes Segment wird einzeln synthetisiert. Daraus ergeben sich die Segment- und Cue-Zeitmarken exakt aus der Anzahl der Samples (450 ms Pause zwischen Segmenten).

## Ausführen

```powershell
# Stimme einmalig laden (~115 MB) nach %LOCALAPPDATA%\carlearn\models\
$dir = "$env:LOCALAPPDATA\carlearn\models"; New-Item -ItemType Directory $dir -Force | Out-Null
curl.exe -L -o "$dir\thorsten.tar.bz2" https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-de_DE-thorsten-high.tar.bz2
tar -xjf "$dir\thorsten.tar.bz2" -C $dir

cd tools\sample
uv run generate.py            # optional: --model-dir DIR --out PATH
```

Danach prüft `core:data`-Test `imports the bundled AB-730 sample package`, ob das neue Paket gültig ist:

```powershell
.\gradlew.bat :core:data:testDebugUnitTest
```

## Stolperfallen

- **sherpa-onnx 2 braucht externe Phoneme.** Das Skript nutzt `phonemizer-fork` mit der gebuendelten Bibliothek aus `espeakng-loader` und uebergibt die Codepoints per `GenerationConfig`. Eine systemweite eSpeak-Installation ist nicht erforderlich. Leere Phoneme oder ungueltiges Audio brechen den Build ab.
- **Windows: alte `onnxruntime.dll` im PATH.** Andere Programme bringen teils eine alte Version (1.17) mit, die die passende Version überdeckt. Typisches Symptom: `API version [28] not available`. Das Skript lädt deshalb vor dem Import von `sherpa_onnx` die DLL aus dem `onnxruntime`-Wheel per `ctypes.WinDLL`.
- Python ist auf 3.12 gepinnt (`.python-version`), damit die Wheels für Windows, Linux und macOS verfügbar sind.
