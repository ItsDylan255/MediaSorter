import errno
import json
import os
import queue
import shutil
from datetime import datetime, timezone
import threading
from collections import defaultdict
import re

import customtkinter as ctk
from tkinter import filedialog, messagebox

import exifread
from pymediainfo import MediaInfo

# ===============================
# DATEITYPEN
# ===============================
BILD_ENDUNGEN = (".jpg", ".jpeg", ".png")
VIDEO_ENDUNGEN = (".mp4", ".mov", ".avi", ".mkv")

# ===============================
# METADATEN
# ===============================
def bild_datum(pfad):
    try:
        with open(pfad, "rb") as f:
            tags = exifread.process_file(f, stop_tag="EXIF DateTimeOriginal")
        datum = tags.get("EXIF DateTimeOriginal")
        if datum:
            return datetime.strptime(str(datum), "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass  # keine oder defekte EXIF-Daten → nächste Datumsquelle
    return None

def video_datum(pfad):
    try:
        for track in MediaInfo.parse(pfad).tracks:
            if track.track_type == "General" and track.encoded_date:
                # Je nach MediaInfo-Version steht "UTC" vor oder hinter dem Datum
                treffer = re.search(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", track.encoded_date)
                if treffer:
                    utc = datetime.strptime(treffer.group(), "%Y-%m-%d %H:%M:%S")
                    if utc.year > 1970:  # 1904/1970 = Datum wurde nie gesetzt
                        return utc.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    except Exception:
        pass  # nicht lesbar → nächste Datumsquelle
    return None

def dateiname_datum(dateiname):
    """Datum aus Namen wie IMG-20230704-WA0001 oder Screenshot_2023-07-04."""
    name = os.path.splitext(dateiname)[0]
    # Ein vom MediaSorter vorangestelltes Datum zählt nur, wenn sonst keines im Namen steht
    ohne_praefix = re.sub(r"^\d{4}-\d{2}-\d{2}(_|$)", "", name)
    muster = r"(?<!\d)((?:19|20)\d{2})([-_.]?)(\d{2})\2(\d{2})(?=\D|$|\d{6}(?:\d{3})?(?!\d))"
    for text in (ohne_praefix, name):
        for jahr, _, monat, tag in re.findall(muster, text):
            try:
                datum = datetime(int(jahr), int(monat), int(tag))
            except ValueError:
                continue
            if datum.year >= 1990 and datum <= datetime.now():
                return datum
    return None

def fallback_datum(pfad):
    return datetime.fromtimestamp(os.path.getmtime(pfad))

# ===============================
# GOOGLE TAKEOUT (JSON-DATEIEN)
# ===============================
JSON_ZUSATZ = ".supplemental-metadata"
JSON_MAX_LAENGE = 45  # Google kürzt längere Namen ab etwa dieser Länge

def json_index(ordner):
    """Ordnet jeder JSON-Datei (Name ohne Endung, Nummer wie "(1)") ihren Pfad zu."""
    index = {}
    for datei in os.listdir(ordner):
        if datei.lower().endswith(".json"):
            name, nummer = re.fullmatch(r"(.*?)(\(\d+\))?", datei[:-5].lower(), re.S).groups()
            index[(name, nummer or "")] = os.path.join(ordner, datei)
    return index

def finde_json(dateiname, index):
    if not index:
        return None
    stamm, ext = os.path.splitext(dateiname.lower())
    kandidaten = [(stamm + ext, "")]
    # Google Fotos: "bild(1).jpg" gehört zu "bild.jpg(1).json"
    nummeriert = re.fullmatch(r"(.+)(\(\d+\))", stamm, re.S)
    if nummeriert:
        kandidaten.append((nummeriert.group(1) + ext, nummeriert.group(2)))
    # Bearbeitete Kopien teilen sich die JSON-Datei mit dem Original
    for name, nummer in list(kandidaten):
        kurz = re.sub(r"-(bearbeitet|edited)$", "", os.path.splitext(name)[0])
        kandidaten.append((kurz + ext, nummer))

    for name, nummer in kandidaten:
        voll = name + JSON_ZUSATZ
        for laenge in range(len(voll), min(len(name), JSON_MAX_LAENGE) - 1, -1):
            pfad = index.get((voll[:laenge], nummer))
            if pfad:
                return pfad
    return None

def json_datum(json_pfad):
    try:
        with open(json_pfad, encoding="utf-8") as f:
            zeitstempel = int(json.load(f)["photoTakenTime"]["timestamp"])
        return datetime.fromtimestamp(zeitstempel) if zeitstempel else None
    except Exception:
        return None

UNSICHER = "Änderungsdatum"

def ermittle_datum(pfad, json_pfad=None):
    """Liefert (Datum, Quelle) – die verlässlichste Quelle zuerst."""
    datei = os.path.basename(pfad)
    if datei.lower().endswith(BILD_ENDUNGEN):
        datum = bild_datum(pfad)
    else:
        datum = video_datum(pfad)
    if datum:
        return datum, "Metadaten"
    datum = json_datum(json_pfad) if json_pfad else None
    if datum:
        return datum, "Google-JSON"
    datum = dateiname_datum(datei)
    if datum:
        return datum, "Dateiname"
    return fallback_datum(pfad), UNSICHER

# ===============================
# UMBENENNEN
# ===============================
def neuer_dateiname(datum, originalname):
    name, ext = os.path.splitext(originalname)
    datum_str = datum.strftime("%Y-%m-%d")

    # Bereits korrekt formatiert? → unverändert
    if re.match(r"^\d{4}-\d{2}-\d{2}(_.+)?$", name):
        return originalname

    # Nur Zahlenreihe → komplett ersetzen
    if re.match(r"^\d+$", name) or re.match(r"^\d{8}_\d{6}$", name):
        return f"{datum_str}{ext}"

    # Sonst: Datum + Originalname
    return f"{datum_str}_{name}{ext}"

# ===============================
# DATEIEN SAMMELN UND VERSCHIEBEN
# ===============================
def norm(pfad):
    return os.path.normcase(os.path.realpath(pfad))

def sammle_dateien(quellordner, zielordner):
    """Liste (Ordner, Mediendateien). Ein Zielordner innerhalb der Quelle wird ausgelassen."""
    quelle, ziel = norm(quellordner), norm(zielordner)
    ergebnis = []
    for root, ordner, files in os.walk(quellordner):
        if quelle != ziel:
            ordner[:] = [o for o in ordner if norm(os.path.join(root, o)) != ziel]
        medien = [f for f in files if f.lower().endswith(BILD_ENDUNGEN + VIDEO_ENDUNGEN)]
        if medien:
            ergebnis.append((root, medien))
    return ergebnis

def freier_pfad(pfad):
    name, ext = os.path.splitext(pfad)
    counter = 1
    while os.path.exists(pfad):
        pfad = f"{name}_{counter}{ext}"
        counter += 1
    return pfad

def verschiebe(quelle, ziel):
    """Verschiebt ganz oder gar nicht: Bei einem Fehler bleibt nur das Original."""
    try:
        os.rename(quelle, ziel)
        return
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
    # Anderes Laufwerk: erst vollständig kopieren, dann das Original löschen
    teil = freier_pfad(ziel + ".part")
    try:
        shutil.copy2(quelle, teil)
        os.rename(teil, ziel)
        teil = ziel
        os.unlink(quelle)
    except OSError:
        if os.path.exists(teil) and os.path.exists(quelle):
            os.unlink(teil)
        raise

# ===============================
# SORTIERFUNKTION
# ===============================
def sortiere(quellordner, zielordner, status_callback,
             progress_callback, fertig_callback, umbenennen_aktiv):

    statistik = defaultdict(int)
    fehler = []
    unsicher = 0
    unveraendert = 0
    verarbeitet = 0

    ordnerliste = sammle_dateien(quellordner, zielordner)
    gesamt = sum(len(medien) for _, medien in ordnerliste)
    progress_callback(0, gesamt)

    if not MediaInfo.can_parse():
        status_callback("Achtung: MediaInfo fehlt, Videodaten können nicht gelesen werden")

    for root, medien in ordnerliste:
        try:
            index = json_index(root)
        except OSError:
            index = {}
        json_ziele = {}      # JSON-Pfad → [(Originalname, neuer Pfad)]
        json_behalten = set()  # wird noch von einer liegengebliebenen Datei gebraucht

        for file in medien:
            pfad = os.path.join(root, file)
            json_pfad = finde_json(file, index)
            try:
                datum, quelle = ermittle_datum(pfad, json_pfad)

                # Jahr + Monat (Zahl + Name), z.B. "2024/01_January"
                jahr = str(datum.year)
                monat = f"{datum.month:02d}_{datum.strftime('%B')}"
                zielpfad = os.path.join(zielordner, jahr, monat)
                zielname = neuer_dateiname(datum, file) if umbenennen_aktiv else file
                ziel_dateipfad = os.path.join(zielpfad, zielname)

                if norm(ziel_dateipfad) == norm(pfad):
                    unveraendert += 1
                    json_behalten.add(json_pfad)
                    status_callback(f"Schon richtig: {file}")
                else:
                    os.makedirs(zielpfad, exist_ok=True)
                    ziel_dateipfad = freier_pfad(ziel_dateipfad)
                    verschiebe(pfad, ziel_dateipfad)
                    statistik[f"{jahr}/{monat}"] += 1
                    if quelle == UNSICHER:
                        unsicher += 1
                    if json_pfad:
                        json_ziele.setdefault(json_pfad, []).append((file, ziel_dateipfad))
                    status_callback(f"Verschoben: {file} → {jahr}/{monat} ({quelle})")
            except Exception as e:
                fehler.append(file)
                json_behalten.add(json_pfad)
                status_callback(f"FEHLER, übersprungen: {file} ({e})")

            verarbeitet += 1
            progress_callback(verarbeitet, gesamt)

        # JSON-Dateien erst jetzt mitnehmen, da sich mehrere Bilder eine teilen können
        for json_pfad, ziele in json_ziele.items():
            if json_pfad in json_behalten:
                continue
            _, ziel = min(ziele, key=lambda z: len(z[0]))  # Original vor "-bearbeitet"
            try:
                verschiebe(json_pfad, freier_pfad(ziel + ".json"))
            except OSError as e:
                status_callback(f"JSON nicht verschoben: {os.path.basename(json_pfad)} ({e})")

    fertig_callback(statistik, fehler, unsicher, unveraendert)

# ===============================
# GUI CALLBACKS
# ===============================
# Tkinter darf nur im Hauptthread benutzt werden. Der Sortier-Thread legt
# seine Meldungen deshalb hier ab, und verarbeite_meldungen() zeigt sie an.
meldungen = queue.Queue()

def im_hauptthread(funktion):
    return lambda *args: meldungen.put((funktion, args))

def verarbeite_meldungen():
    try:
        for _ in range(100):  # begrenzt, damit die GUI bedienbar bleibt
            funktion, args = meldungen.get_nowait()
            funktion(*args)
    except queue.Empty:
        pass
    finally:
        app.after(50, verarbeite_meldungen)

def status(text):
    status_box.configure(state="normal")
    status_box.insert("end", text + "\n")
    status_box.see("end")
    status_box.configure(state="disabled")

def update_progress(verarbeitet, gesamt):
    progressbar.set(verarbeitet / gesamt if gesamt else 0)
    progress_label.configure(text=f"Fortschritt: {verarbeitet} / {gesamt}")

def zeige_zusammenfassung(statistik, fehler, unsicher, unveraendert):
    start_button.configure(state="normal")
    text = "📊 Sortierung abgeschlossen\n\n"
    for ordner, anzahl in sorted(statistik.items()):
        text += f"{ordner}: {anzahl} Dateien\n"
    text += f"\nVerschoben: {sum(statistik.values())} Dateien"
    if unveraendert:
        text += f"\nSchon richtig einsortiert: {unveraendert}"
    if unsicher:
        text += f"\nNur nach Änderungsdatum sortiert (bitte prüfen): {unsicher}"
    if fehler:
        text += f"\n\n⚠️ Nicht verschoben: {len(fehler)}\n" + "\n".join(fehler[:10])
        if len(fehler) > 10:
            text += "\n… (alle in der Statusanzeige)"
        messagebox.showwarning("Zusammenfassung", text)
    else:
        messagebox.showinfo("Zusammenfassung", text)

def zeige_abbruch(text):
    start_button.configure(state="normal")
    messagebox.showerror("Fehler", f"Sortierung abgebrochen:\n{text}")

# ===============================
# ORDNER AUSWÄHLEN
# ===============================
def waehle_quellordner():
    pfad = filedialog.askdirectory()
    if pfad:
        quellordner.set(pfad)

def waehle_zielordner():
    pfad = filedialog.askdirectory()
    if pfad:
        zielordner.set(pfad)

# ===============================
# SORTIERUNG STARTEN
# ===============================
def start_sortierung():
    if not quellordner.get() or not zielordner.get():
        messagebox.showerror("Fehler", "Bitte Quell- und Zielordner auswählen")
        return

    if not os.path.isdir(quellordner.get()):
        messagebox.showerror("Fehler", "Der Quellordner existiert nicht")
        return

    start_button.configure(state="disabled")

    status_box.configure(state="normal")
    status_box.delete("1.0", "end")
    status_box.configure(state="disabled")

    progressbar.set(0)
    progress_label.configure(text="Fortschritt: 0 / 0")

    args = (
        quellordner.get(),
        zielordner.get(),
        im_hauptthread(status),
        im_hauptthread(update_progress),
        im_hauptthread(zeige_zusammenfassung),
        umbenennen_var.get()
    )

    def arbeite():
        try:
            sortiere(*args)
        except Exception as e:
            im_hauptthread(zeige_abbruch)(str(e))

    threading.Thread(target=arbeite, daemon=True).start()

# ===============================
# GUI INITIALISIERUNG
# ===============================
ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

app = ctk.CTk()
app.title("MediaSorter – Foto & Video Organizer")
app.geometry("650x500")

quellordner = ctk.StringVar()
zielordner = ctk.StringVar()
umbenennen_var = ctk.BooleanVar(value=True)

# GUI LAYOUT
ctk.CTkLabel(app, text="Quellordner (Bilder & Videos):").pack(pady=(20, 5))
ctk.CTkEntry(app, textvariable=quellordner, width=500).pack()
ctk.CTkButton(app, text="Ordner auswählen", command=waehle_quellordner).pack(pady=5)

ctk.CTkLabel(app, text="Zielordner:").pack(pady=(20, 5))
ctk.CTkEntry(app, textvariable=zielordner, width=500).pack()
ctk.CTkButton(app, text="Zielordner auswählen", command=waehle_zielordner).pack(pady=5)

# Checkbox für Umbenennen
ctk.CTkCheckBox(
    app,
    text="Dateien umbenennen (YYYY-MM-DD_Originalname)",
    variable=umbenennen_var
).pack(pady=(10, 10))

# Start-Button
start_button = ctk.CTkButton(app, text="Sortierung starten", command=start_sortierung)
start_button.pack(pady=10)

# Status-Box
status_box = ctk.CTkTextbox(app, height=120)
status_box.pack(fill="both", padx=20, pady=(0, 5))
status_box.configure(state="disabled")

# Fortschrittsanzeige
progress_label = ctk.CTkLabel(app, text="Fortschritt: 0 / 0")
progress_label.pack(pady=(0, 5))
progressbar = ctk.CTkProgressBar(app, width=500)
progressbar.pack(pady=(0, 20))
progressbar.set(0)

# GUI starten
verarbeite_meldungen()
app.mainloop()
