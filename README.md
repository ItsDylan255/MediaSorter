# 📂 MediaSorter – Foto & Video Organizer

**MediaSorter** ist ein Python-Tool mit GUI, das Bilder und Videos automatisch nach **Datum** sortiert, optional umbenennt und übersichtlich in Jahres- und Monatsordnern ablegt. Ideal, um große Fotoarchive zu organisieren.

---

## 🌟 Features

* Ordnerstruktur automatisch nach **Jahr/Monat**:
  `YYYY/01_January`, `YYYY/02_February` …
* **Optionales Umbenennen** der Dateien:
  `YYYY-MM-DD_Originalname.ext`
* Intelligente Umbenennung:

  * Bereits korrekt formatierte Dateien werden **nicht** erneut umbenannt
  * Reine Zahlennamen (`20240417_101840`) werden durch Datum ersetzt
  * Echte Dateinamen behalten ihren Namen
* **Duplikat-Prävention**: automatische Nummerierung `_1`, `_2` bei Konflikten
* Fortschrittsbalken & Statusanzeige in der GUI
* Zusammenfassung nach Abschluss: Anzahl Dateien pro Ordner & Gesamt
* Threaded → GUI friert nicht ein, auch bei großen Archiven

---


## ⚙️ Installation

1. **Python 3.10+** installieren (Windows, macOS, Linux)
2. Projekt klonen oder Datei herunterladen:

```bash
git clone https://github.com/DEIN-GITHUB-USERNAME/MediaSorter.git
cd MediaSorter
```

3. Abhängigkeiten installieren:

```bash
pip install customtkinter exifread pymediainfo
```

> **Hinweis:** Auf Windows evtl. `MediaInfo` installieren:
> [https://mediaarea.net/de/MediaInfo](https://mediaarea.net/de/MediaInfo)

---

## 🚀 Nutzung

1. Programm starten:

```bash
python media_sorter.py
```

2. **Quellordner** auswählen (Bilder & Videos)
3. **Zielordner** auswählen
4. **Optional:** Checkbox aktivieren, um Dateien umzubenennen
5. **Sortierung starten** klicken
6. Fortschrittsbalken und Statusanzeige beobachten
7. Am Ende erscheint eine **Zusammenfassung** der sortierten Dateien

---

## 🗂️ Ordnerstruktur nach Sortierung

Beispiel:

```
Zielordner/
├── 2024/
│   ├── 01_January/
│   │   ├── 2024-01-15_Selfie.jpg
│   │   └── 2024-01-15_IMG_1234.jpg
│   └── 02_February/
│       ├── 2024-02-10_Video.mp4
│       └── ...
├── 2025/
│   └── 01_January/
│       └── ...
```

---

## 📦 Optionen

* **Checkbox „Dateien umbenennen“**

  * Aktiv: Dateien werden in `YYYY-MM-DD_Originalname.ext` umbenannt
  * Deaktiviert: Originalnamen bleiben erhalten
* **Duplikate** → automatische `_1`, `_2` Anhängung
* **Fortschritt & Status** → Echtzeit-Updates in GUI

---

## 🧩 Unterstützte Formate

* **Bilder:** `.jpg`, `.jpeg`, `.png`
* **Videos:** `.mp4`, `.mov`, `.avi`, `.mkv`

> Du kannst bei Bedarf weitere Formate in `BILD_ENDUNGEN` bzw. `VIDEO_ENDUNGEN` hinzufügen.

---

## ⚠️ Hinweise

* Das Programm verschiebt **die Originaldateien** in die Zielordner
* Backup empfohlen, bevor große Archive sortiert werden
* Das Datum kommt aus der ersten Quelle, die eines liefert:
  1. Metadaten (EXIF für Bilder, MediaInfo für Videos)
  2. JSON-Datei aus einem Google-Takeout-Export (muss im selben Ordner liegen, wird mitverschoben)
  3. Datum im Dateinamen, z. B. `IMG-20230704-WA0001.jpg`
  4. Änderungsdatum der Datei – unzuverlässig, wird in der Zusammenfassung gezählt
* Dateien, die sich nicht verschieben lassen, bleiben im Quellordner und werden am Ende gemeldet
* Ein Zielordner innerhalb des Quellordners wird nicht mitsortiert

