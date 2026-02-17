import os
import shutil
from datetime import datetime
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
    except:
        pass
    return None

def video_datum(pfad):
    try:
        media_info = MediaInfo.parse(pfad)
        for track in media_info.tracks:
            if track.track_type == "General" and track.encoded_date:
                return datetime.strptime(
                    track.encoded_date.replace("UTC ", ""),
                    "%Y-%m-%d %H:%M:%S"
                )
    except:
        pass
    return None

def fallback_datum(pfad):
    return datetime.fromtimestamp(os.path.getmtime(pfad))

# ===============================
# UMBENENNEN
# ===============================
def neuer_dateiname(datum, originalname):
    name, ext = os.path.splitext(originalname)
    datum_str = datum.strftime("%Y-%m-%d")
    
    # Bereits korrekt formatiert? → unverändert
    if re.match(r"^\d{4}-\d{2}-\d{2}_.+", originalname):
        return originalname
    
    # Nur Zahlenreihe → komplett ersetzen
    if re.match(r"^\d+$", name) or re.match(r"^\d{8}_\d{6}$", name):
        return f"{datum_str}{ext}"
    
    # Sonst: Datum + Originalname
    return f"{datum_str}_{name}{ext}"

# ===============================
# DATEIEN ZÄHLEN
# ===============================
def zaehle_dateien(quellordner):
    count = 0
    for root, _, files in os.walk(quellordner):
        for file in files:
            if file.lower().endswith(BILD_ENDUNGEN + VIDEO_ENDUNGEN):
                count += 1
    return count

# ===============================
# SORTIERFUNKTION
# ===============================
def sortiere(quellordner, zielordner, status_callback,
             progress_callback, fertig_callback,
             gesamt_dateien, umbenennen_aktiv):

    statistik = defaultdict(int)
    verarbeitet = 0

    for root, _, files in os.walk(quellordner):
        for file in files:
            if file.lower().endswith(BILD_ENDUNGEN + VIDEO_ENDUNGEN):
                pfad = os.path.join(root, file)

                datum = None
                if file.lower().endswith(BILD_ENDUNGEN):
                    datum = bild_datum(pfad)
                elif file.lower().endswith(VIDEO_ENDUNGEN):
                    datum = video_datum(pfad)

                if datum is None:
                    datum = fallback_datum(pfad)

                # Jahr + Monat (Zahl + Name)
                jahr = str(datum.year)
                monat_num = datum.month
                monat_name = datum.strftime("%B")
                monat = f"{monat_num:02d}_{monat_name}"  # z.B. "01_January"

                zielpfad = os.path.join(zielordner, jahr, monat)
                os.makedirs(zielpfad, exist_ok=True)

                # optional umbenennen
                zielname = file
                if umbenennen_aktiv:
                    zielname = neuer_dateiname(datum, file)

                ziel_dateipfad = os.path.join(zielpfad, zielname)

                # Duplikate vermeiden
                counter = 1
                while os.path.exists(ziel_dateipfad):
                    name, ext = os.path.splitext(zielname)
                    ziel_dateipfad = os.path.join(zielpfad, f"{name}_{counter}{ext}")
                    counter += 1

                # Datei verschieben
                shutil.move(pfad, ziel_dateipfad)

                statistik[f"{jahr}/{monat}"] += 1
                verarbeitet += 1

                status_callback(f"Verschoben: {file}")
                progress_callback(verarbeitet, gesamt_dateien)

    fertig_callback(statistik, verarbeitet)

# ===============================
# GUI CALLBACKS
# ===============================
def status(text):
    status_box.configure(state="normal")
    status_box.insert("end", text + "\n")
    status_box.see("end")
    status_box.configure(state="disabled")

def update_progress(verarbeitet, gesamt):
    def gui_update():
        progress = verarbeitet / gesamt if gesamt else 0
        progressbar.set(progress)
        progress_label.configure(text=f"Fortschritt: {verarbeitet} / {gesamt}")
    app.after(0, gui_update)

def zeige_zusammenfassung(statistik, gesamt):
    text = "📊 Sortierung abgeschlossen\n\n"
    for ordner, anzahl in sorted(statistik.items()):
        text += f"{ordner}: {anzahl} Dateien\n"
    text += f"\nGesamt: {gesamt} Dateien"
    messagebox.showinfo("Zusammenfassung", text)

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

    status_box.configure(state="normal")
    status_box.delete("1.0", "end")
    status_box.configure(state="disabled")

    progressbar.set(0)
    progress_label.configure(text="Fortschritt: 0 / 0")

    gesamt = zaehle_dateien(quellordner.get())
    progress_label.configure(text=f"Fortschritt: 0 / {gesamt}")

    threading.Thread(
        target=sortiere,
        args=(
            quellordner.get(),
            zielordner.get(),
            status,
            update_progress,
            zeige_zusammenfassung,
            gesamt,
            umbenennen_var.get()
        ),
        daemon=True
    ).start()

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
ctk.CTkButton(app, text="Sortierung starten", command=start_sortierung).pack(pady=10)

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
app.mainloop()
