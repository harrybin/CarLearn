# Bundled assets and runtime components

- `src/ui/assets/logo-ai.svg`: original harrybin logo, imported from repository
  design revision `e687147`, source `https://harrybin.de/assets/logo-ai.svg`.
  This is the original artwork, not a generated replacement.
- `src/ui/assets/atkinson.ttf`: Atkinson Hyperlegible Regular, Braille Institute,
  SIL Open Font License 1.1. Full license: `FONT-LICENSE-OFL.txt`.
- React / React DOM: MIT. pywebview: BSD-3-Clause. Python: PSF license.
  Windows WebView2 is a separately installed Microsoft runtime.
- The portable application includes Studio's dependencies, including sherpa-onnx
  (Apache-2.0), ONNX Runtime (MIT), Pillow (HPND) and lameenc / LAME (LGPL).
  Dependency license metadata is included with the PyInstaller distribution.
  These components remain separate runtime libraries; source repositories:
  <https://github.com/k2-fsa/sherpa-onnx>,
  <https://github.com/microsoft/onnxruntime>,
  <https://github.com/Pillow/Pillow>,
  <https://github.com/chrisstaite/lameenc>,
  <https://lame.sourceforge.io/>.
- Voices are downloaded separately by Studio with checksum verification.
  See Studio's voice metadata for the selected voice's license.
- Microsoft Learn course attribution is embedded in generated manifests;
  no generated courses or voice models are part of the application repository.
