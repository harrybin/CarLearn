"""Generates the bundled AB-730 sample package (app/src/main/assets/packages/ab730.clpkg).

Content is a short, self-written German summary of the public AB-730 study guide outline
(no text copied from Microsoft Learn). Audio is synthesized offline with sherpa-onnx and the
Piper voice de_DE-thorsten-high (CC0); MP3 encoding uses LAME (lameenc). Cue times are exact
because every segment is synthesized separately and timed by its sample count.

Run:  uv run generate.py [--model-dir DIR] [--out PATH]
      uv run generate.py --restyle   # re-render images only; keeps audio, segments and cues
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import lameenc
import numpy as np

if os.name == "nt":
    # Load the pinned ONNX Runtime first so an older onnxruntime.dll on PATH cannot shadow it.
    import ctypes

    import onnxruntime

    ctypes.WinDLL(str(Path(onnxruntime.__file__).parent / "capi" / "onnxruntime.dll"))

import sherpa_onnx  # noqa: E402
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = ROOT / "core/designsystem/src/main/res/font"
# Brand palette from the harrybin logo (docs/design/README.md): ink/graphite surfaces, one blue accent.
INK = (12, 14, 22)
GRAPHITE = (26, 27, 36)
BLUE = (39, 187, 237)
WHITE = (232, 234, 240)
MUTED = (164, 167, 181)
SOURCE_URL = "https://learn.microsoft.com/de-de/credentials/certifications/ai-business-professional/"
PAUSE_MS = 450
OUT_RATE = 24_000


@dataclass
class VisualSpec:
    id: str
    kind: str
    title: str
    drive: str  # max ~6 words for Android Auto
    caption: str
    segments: list[str]
    body: list[str] = field(default_factory=list)  # boxes / terms / rows depending on kind


@dataclass
class ChapterSpec:
    id: str
    title: str
    segments: list[tuple[str, str]]
    takeaways: list[str]
    visuals: list[VisualSpec]


CHAPTERS = [
    ChapterSpec(
        "c1",
        "Grundlagen generativer KI",
        [
            ("c1-s1", "Willkommen bei LearnOnTheRoad. In diesem Kapitel geht es um die Grundlagen generativer künstlicher Intelligenz im Arbeitsalltag."),
            ("c1-s2", "Ein großes Sprachmodell erzeugt Text, indem es Wort für Wort vorhersagt, was am wahrscheinlichsten folgt. Es hat aus sehr vielen Texten Muster gelernt, aber es weiß nicht automatisch, was in Ihrem Unternehmen gilt."),
            ("c1-s3", "Microsoft 365 Copilot verbindet das Sprachmodell deshalb mit Ihren Arbeitsdaten. Dieses Verankern nennt man Grounding. Copilot sieht dabei nur Inhalte, auf die Sie selbst Zugriff haben."),
            ("c1-s4", "Generative KI ist stark beim Entwerfen, Zusammenfassen und Umformulieren. Sie kann sich aber irren und überzeugend klingende Fehler machen. Prüfen Sie Ergebnisse deshalb immer, bevor Sie sie weitergeben."),
            ("c1-s5", "Verantwortungsvolle KI bedeutet: fair, zuverlässig, sicher, transparent und mit klarer Verantwortung beim Menschen. Sie bleiben die Person, die entscheidet."),
        ],
        ["Sprachmodelle sagen das nächste Wort voraus.", "Grounding verbindet Copilot mit Ihren Daten.", "Ergebnisse immer prüfen."],
        [
            VisualSpec("v1", "diagram", "So entsteht eine Antwort", "Prompt, Modell, Antwort", "Vom Prompt über das Sprachmodell zur Antwort.", ["c1-s1", "c1-s2"], ["Prompt", "Sprachmodell", "Antwort"]),
            VisualSpec("v2", "termCard", "Grounding", "Grounding: KI plus Ihre Daten", "Copilot ergänzt den Prompt um passende Arbeitsdaten, respektiert dabei Ihre Berechtigungen.", ["c1-s3"], ["Grounding", "Copilot ergänzt Ihren Prompt um passende Inhalte aus E-Mails, Dateien, Chats und Kalender. Es gelten immer Ihre Berechtigungen."]),
            VisualSpec("v3", "comparison", "Stärken und Grenzen", "Stark, aber immer prüfen", "Generative KI im Arbeitsalltag.", ["c1-s4"], ["Stärken|Grenzen", "Entwürfe schreiben|Kann sich irren", "Zusammenfassen|Kein eigenes Urteil", "Umformulieren|Aktualität begrenzt"]),
            VisualSpec("v4", "takeaway", "Verantwortungsvolle KI", "Der Mensch entscheidet", "Prinzipien für den Einsatz von KI.", ["c1-s5"], ["Fair", "Zuverlässig und sicher", "Transparent", "Verantwortung beim Menschen"]),
        ],
    ),
    ChapterSpec(
        "c2",
        "Gute Prompts schreiben",
        [
            ("c2-s1", "Ein guter Prompt spart Zeit. Er hat vier Bausteine: Ziel, Kontext, Quellen und Erwartungen."),
            ("c2-s2", "Das Ziel sagt, was Sie brauchen, zum Beispiel eine Zusammenfassung. Der Kontext erklärt, wofür und für wen. Quellen nennen die Dateien oder Nachrichten, die Copilot nutzen soll. Die Erwartung beschreibt Länge, Ton und Format."),
            ("c2-s3", "Vergleichen Sie: Fass das zusammen. Und: Fasse die Notizen zum Projekt Nordlicht für die Geschäftsführung in fünf Stichpunkten zusammen, sachlicher Ton. Der zweite Prompt liefert sofort brauchbare Ergebnisse."),
            ("c2-s4", "Ein Chat ist ein Gespräch. Verfeinern Sie das Ergebnis Schritt für Schritt, statt jedes Mal neu anzufangen. Gute Prompts können Sie speichern und mit dem Team teilen."),
        ],
        ["Ziel, Kontext, Quellen, Erwartung.", "Im Chat schrittweise verfeinern.", "Gute Prompts speichern und teilen."],
        [
            VisualSpec("v5", "diagram", "Vier Bausteine eines Prompts", "Ziel, Kontext, Quellen, Erwartung", "Die vier Bausteine eines wirksamen Prompts.", ["c2-s1", "c2-s2"], ["Ziel", "Kontext", "Quellen", "Erwartung"]),
            VisualSpec("v6", "comparison", "Schwacher und starker Prompt", "Konkret schlägt kurz", "Mehr Kontext führt zu besseren Antworten.", ["c2-s3"], ["Schwach|Stark", "Fass das zusammen.|Notizen Projekt Nordlicht", "Kein Publikum|Für die Geschäftsführung", "Kein Format|Fünf Stichpunkte, sachlich"]),
            VisualSpec("v7", "diagram", "Iterieren im Chat", "Schritt für Schritt verfeinern", "Ergebnisse im Gespräch verbessern.", ["c2-s4"], ["Fragen", "Prüfen", "Verfeinern"]),
        ],
    ),
    ChapterSpec(
        "c3",
        "Inhalte erstellen und zusammenarbeiten",
        [
            ("c3-s1", "Copilot steckt in den Apps, die Sie täglich nutzen. In Word erstellt er Entwürfe aus Ihren Dokumenten und überarbeitet Texte."),
            ("c3-s2", "In Excel erklärt Copilot Daten, schlägt Formeln vor und hebt Auffälligkeiten hervor. In PowerPoint wird aus einem Dokument ein erster Foliensatz."),
            ("c3-s3", "In Teams fasst Copilot Besprechungen zusammen und listet Aufgaben auf, auch wenn Sie später beitreten. In Outlook hilft er, lange Mail-Verläufe zu verstehen und Antworten zu formulieren."),
            ("c3-s4", "Für die Zusammenarbeit gibt es Copilot Pages: eine gemeinsame Seite, auf der Ergebnisse aus dem Chat weiterbearbeitet und geteilt werden."),
        ],
        ["Copilot arbeitet direkt in Word, Excel, PowerPoint, Teams und Outlook.", "Besprechungen zusammenfassen lassen.", "Pages machen Chat-Ergebnisse teilbar."],
        [
            VisualSpec("v8", "diagram", "Copilot in den Microsoft-365-Apps", "Copilot in jeder App", "Word, Excel und PowerPoint.", ["c3-s1", "c3-s2"], ["Word", "Excel", "PowerPoint"]),
            VisualSpec("v9", "diagram", "Kommunikation", "Teams und Outlook zusammenfassen", "Besprechungen und E-Mails schneller erfassen.", ["c3-s3"], ["Teams", "Outlook", "Aufgaben"]),
            VisualSpec("v10", "termCard", "Copilot Pages", "Pages: gemeinsam weiterarbeiten", "Gemeinsame Seiten für Chat-Ergebnisse.", ["c3-s4"], ["Copilot Pages", "Eine dynamische Seite, auf der Antworten aus dem Chat gemeinsam bearbeitet und geteilt werden."]),
        ],
    ),
    ChapterSpec(
        "c4",
        "Agenten verstehen und nutzen",
        [
            ("c4-s1", "Ein Agent ist ein spezialisierter Copilot für eine bestimmte Aufgabe, zum Beispiel für Fragen zur Reisekostenrichtlinie."),
            ("c4-s2", "Jeder Agent besteht aus drei Teilen: Anweisungen, die sein Verhalten beschreiben, Wissen aus ausgewählten Quellen und Aktionen, mit denen er etwas erledigen kann."),
            ("c4-s3", "Fertige Agenten finden Sie im Agent Store. Eigene, einfache Agenten bauen Sie ohne Programmierung mit dem Agent Builder. Für komplexe Szenarien gibt es Copilot Studio."),
            ("c4-s4", "Bevor Sie einen Agenten teilen: Testen Sie die Antworten, prüfen Sie die Quellen und halten Sie die Regeln Ihrer Organisation ein."),
        ],
        ["Agent gleich Anweisungen, Wissen und Aktionen.", "Einfache Agenten ohne Code bauen.", "Vor dem Teilen testen."],
        [
            VisualSpec("v11", "diagram", "Aufbau eines Agenten", "Anweisungen, Wissen, Aktionen", "Die drei Bausteine eines Agenten.", ["c4-s1", "c4-s2"], ["Anweisungen", "Wissen", "Aktionen"]),
            VisualSpec("v12", "comparison", "Wo Agenten entstehen", "Store, Builder oder Studio", "Vom fertigen Agenten bis zur eigenen Lösung.", ["c4-s3"], ["Werkzeug|Einsatz", "Agent Store|Fertige Agenten", "Agent Builder|Einfach, ohne Code", "Copilot Studio|Komplexe Szenarien"]),
            VisualSpec("v13", "takeaway", "Vor dem Teilen", "Erst testen, dann teilen", "Checkliste vor der Veröffentlichung.", ["c4-s4"], ["Antworten testen", "Quellen prüfen", "Regeln einhalten"]),
        ],
    ),
]


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "atkinson_hyperlegible_bold.ttf" if bold else "atkinson_hyperlegible_regular.ttf"
    return ImageFont.truetype(str(FONT_DIR / name), size)


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if draw.textlength(candidate, font=fnt) <= width or not line:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def centered(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str, fnt: ImageFont.FreeTypeFont, fill: tuple[int, int, int]) -> None:
    x0, y0, x1, y1 = box
    lines = wrap(draw, text, fnt, x1 - x0 - 24)
    line_h = fnt.size * 1.2
    y = (y0 + y1) / 2 - line_h * len(lines) / 2
    for ln in lines:
        w = draw.textlength(ln, font=fnt)
        draw.text(((x0 + x1 - w) / 2, y), ln, font=fnt, fill=fill)
        y += line_h


def render_phone(v: VisualSpec) -> bytes:
    w, h = 1600, 1000
    img = Image.new("RGB", (w, h), INK)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w, 14), fill=BLUE)
    d.text((80, 70), v.title, font=font(64, True), fill=WHITE)
    if v.kind == "diagram":
        n = len(v.body)
        gap = 90
        bw = (w - 160 - gap * (n - 1)) // n
        y0, y1 = 400, 640
        for i, label in enumerate(v.body):
            x0 = 80 + i * (bw + gap)
            d.rounded_rectangle((x0, y0, x0 + bw, y1), 36, fill=GRAPHITE, outline=BLUE, width=6)
            centered(d, (x0, y0, x0 + bw, y1), label, font(52, True), WHITE)
            if i < n - 1:
                ax = x0 + bw + 14
                ym = (y0 + y1) // 2
                d.line((ax, ym, ax + gap - 34, ym), fill=WHITE, width=10)
                d.polygon([(ax + gap - 28, ym), (ax + gap - 52, ym - 22), (ax + gap - 52, ym + 22)], fill=WHITE)
    elif v.kind == "termCard":
        d.rounded_rectangle((80, 230, w - 80, h - 120), 40, fill=GRAPHITE, outline=BLUE, width=6)
        d.text((140, 290), v.body[0], font=font(96, True), fill=BLUE)
        y = 450
        for ln in wrap(d, v.body[1], font(52), w - 300):
            d.text((140, y), ln, font=font(52), fill=WHITE)
            y += 68
    elif v.kind == "comparison":
        rows = [r.split("|") for r in v.body]
        col = (w - 160) // 2
        y = 240
        for r, (left, right) in enumerate(rows):
            head = r == 0
            fill = BLUE if head else GRAPHITE
            color = INK if head else WHITE
            fnt = font(52 if head else 46, head)
            d.rounded_rectangle((80, y, 80 + col - 12, y + 150), 24, fill=fill)
            d.rounded_rectangle((80 + col + 12, y, w - 80, y + 150), 24, fill=fill)
            centered(d, (80, y, 80 + col - 12, y + 150), left, fnt, color)
            centered(d, (80 + col + 12, y, w - 80, y + 150), right, fnt, color)
            y += 172
    else:  # takeaway
        y = 260
        for item in v.body:
            d.ellipse((100, y + 10, 150, y + 60), fill=BLUE)
            d.text((190, y), item, font=font(60, True), fill=WHITE)
            y += 130
    d.text((80, h - 70), v.caption, font=font(34), fill=MUTED)
    return png(img)


def render_drive(v: VisualSpec) -> bytes:
    """High-contrast 'Driving Visual' for Android Auto artwork: one short phrase, huge type."""
    size = 800
    img = Image.new("RGB", (size, size), INK)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, size, 24), fill=BLUE)
    accent = WHITE if v.kind == "takeaway" else BLUE
    d.rounded_rectangle((60, 90, 220, 110), 10, fill=accent)
    centered(d, (40, 140, size - 40, size - 80), v.drive, font(92, True), WHITE)
    return png(img)


def png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def make_tts(model_dir: Path) -> sherpa_onnx.OfflineTts:
    cfg = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(model_dir / "de_DE-thorsten-high.onnx"),
                tokens=str(model_dir / "tokens.txt"),
                data_dir=str(model_dir / "espeak-ng-data"),
            ),
            num_threads=max(1, (os.cpu_count() or 2) - 1),
        ),
    )
    return sherpa_onnx.OfflineTts(cfg)


def _piper_phonemizer(language: str):
    import espeakng_loader
    from phonemizer.backend import EspeakBackend
    from phonemizer.backend.espeak.wrapper import EspeakWrapper

    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
    return EspeakBackend(language, preserve_punctuation=True, with_stress=True, language_switch="remove-flags")


def resample(samples: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst:
        return samples
    n = int(round(len(samples) * dst / src))
    x = np.linspace(0, len(samples) - 1, n)
    return np.interp(x, np.arange(len(samples)), samples).astype(np.float32)


def synthesize(tts: sherpa_onnx.OfflineTts, chapter: ChapterSpec) -> tuple[bytes, list[dict[str, object]], int]:
    phonemizer = _piper_phonemizer(tts.lang)
    pieces: list[np.ndarray] = []
    segments: list[dict[str, object]] = []
    total = 0
    pause = np.zeros(OUT_RATE * PAUSE_MS // 1000, dtype=np.float32)
    for seg_id, text in chapter.segments:
        phonemes = phonemizer.phonemize([text], strip=True)
        if not phonemes or not any(sentence.strip() for sentence in phonemes):
            raise RuntimeError("Piper frontend produced empty phonemes")
        config = sherpa_onnx.GenerationConfig()
        config.phoneme_codepoints = [[ord(phoneme) for phoneme in sentence] for sentence in phonemes]
        audio = tts.generate("", config)
        samples = np.asarray(audio.samples, dtype=np.float32)
        if samples.ndim != 1 or not len(samples) or audio.sample_rate <= 0 or not np.isfinite(samples).all():
            raise RuntimeError("Piper produced invalid or empty audio")
        samples = resample(samples, audio.sample_rate, OUT_RATE)
        start = total
        pieces += [samples, pause]
        total += len(samples) + len(pause)
        segments.append({"id": seg_id, "text": text, "startMs": start * 1000 // OUT_RATE, "endMs": total * 1000 // OUT_RATE})
    pcm = (np.clip(np.concatenate(pieces), -1, 1) * 32767).astype("<i2").tobytes()
    enc = lameenc.Encoder()
    enc.set_bit_rate(64)
    enc.set_in_sample_rate(OUT_RATE)
    enc.set_channels(1)
    enc.set_quality(2)
    mp3 = bytes(enc.encode(pcm) + enc.flush())
    return mp3, segments, total * 1000 // OUT_RATE


def build(model_dir: Path, out: Path) -> None:
    tts = make_tts(model_dir)
    files: dict[str, bytes] = {}
    chapters, visuals, cues = [], [], {}
    cover = Image.open(ROOT / "docs/design/play-icon-512.png").convert("RGBA")
    files["cover.png"] = png(cover)
    for ch in CHAPTERS:
        print(f"Synthesizing {ch.id}: {ch.title}")
        mp3, segments, duration = synthesize(tts, ch)
        files[f"chapters/{ch.id}.mp3"] = mp3
        chapters.append({"id": ch.id, "title": ch.title, "audio": f"chapters/{ch.id}.mp3", "durationMs": duration, "segments": segments, "keyTakeaways": ch.takeaways})
        by_id = {s["id"]: s for s in segments}
        chapter_cues = []
        for v in ch.visuals:
            files[f"visuals/{v.id}.png"] = render_phone(v)
            files[f"visuals/{v.id}_drive.png"] = render_drive(v)
            visuals.append({"id": v.id, "kind": v.kind, "title": v.title, "image": f"visuals/{v.id}.png", "drivingImage": f"visuals/{v.id}_drive.png", "caption": v.caption, "segmentIds": v.segments})
            chapter_cues.append({"visualId": v.id, "startMs": by_id[v.segments[0]]["startMs"], "endMs": by_id[v.segments[-1]]["endMs"]})
        cues[ch.id] = chapter_cues
    manifest = {
        "formatVersion": 1,
        "id": "ab730",
        "title": "AB-730 · KI im Arbeitsalltag",
        "subtitle": "Beispielkurs (Auszug)",
        "language": "de-DE",
        "version": "1.0.0",
        "source": {
            "url": SOURCE_URL,
            "title": "Microsoft Certified: AI Business Professional (AB-730)",
            "license": "Eigene Zusammenfassung",
            "attribution": "Eigene Zusammenfassung nach der Gliederung des AB-730-Studienleitfadens (Microsoft Learn). Stimme: Thorsten (CC0).",
        },
        "cover": "cover.png",
        "chapters": chapters,
        "visuals": visuals,
        "files": {path: hashlib.sha256(data).hexdigest() for path, data in sorted(files.items())},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        z.writestr("cues.json", json.dumps({"chapters": cues}, indent=1))
        for path, data in sorted(files.items()):
            z.writestr(path, data, compress_type=zipfile.ZIP_STORED if path.endswith((".mp3", ".png")) else zipfile.ZIP_DEFLATED)
    print(f"Wrote {out} ({out.stat().st_size // 1024} KiB), total {sum(c['durationMs'] for c in chapters) / 1000:.0f} s audio")


def restyle(out: Path) -> None:
    """Re-renders cover and visuals into an existing package without touching audio or timing."""
    with zipfile.ZipFile(out) as z:
        entries = {name: z.read(name) for name in z.namelist()}
    manifest = json.loads(entries["manifest.json"])
    specs = {v.id: v for ch in CHAPTERS for v in ch.visuals}
    entries["cover.png"] = png(Image.open(ROOT / "docs/design/play-icon-512.png").convert("RGBA"))
    for v in manifest["visuals"]:
        spec = specs[v["id"]]
        entries[v["image"]] = render_phone(spec)
        entries[v["drivingImage"]] = render_drive(spec)
    manifest["files"] = {path: hashlib.sha256(entries[path]).hexdigest() for path in sorted(manifest["files"])}
    entries["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=1).encode()
    rest = sorted(n for n in entries if n not in ("manifest.json", "cues.json"))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ["manifest.json", "cues.json", *rest]:
            z.writestr(name, entries[name], compress_type=zipfile.ZIP_STORED if name.endswith((".mp3", ".png")) else zipfile.ZIP_DEFLATED)
    print(f"Restyled {out} ({out.stat().st_size // 1024} KiB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    default_model = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "carlearn/models/vits-piper-de_DE-thorsten-high"
    parser.add_argument("--model-dir", type=Path, default=default_model)
    parser.add_argument("--out", type=Path, default=ROOT / "app/src/main/assets/packages/ab730.clpkg")
    parser.add_argument("--restyle", action="store_true", help="only re-render cover and visuals of an existing package")
    args = parser.parse_args()
    if args.restyle:
        restyle(args.out)
    else:
        build(args.model_dir, args.out)


if __name__ == "__main__":
    main()
