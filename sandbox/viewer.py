#!/usr/bin/python3
"""Open search results, text or an image on the sandbox X display."""

import json
import os
import sys
import time
from pathlib import Path

if Path(sys.argv[0]).name == "show-file":
    for _ in range(15):
        if Path(sys.argv[1]).is_file():
            break
        time.sleep(0.1)
    path = Path(sys.argv[1]).resolve()
    if (
        not path.is_relative_to(Path("/home/agent/workspace").resolve())
        or not path.is_file()
        or path.stat().st_size > 3000000
    ):
        sys.exit("Choose a workspace file under 3 MB.")
    if path.suffix.lower() not in (
        ".png",
        ".jpg",
        ".jpeg",
        ".txt",
        ".md",
        ".csv",
        ".json",
    ):
        sys.exit("Supported files: PNG, JPEG, Markdown, text, CSV or JSON.")
    Path(os.environ["CF_VIEW"]).write_text(json.dumps({"path": str(path)}))
    sys.exit()

import tkinter as tk

from PIL import Image, ImageTk

root = tk.Tk()
root.withdraw()
root.geometry("894x484+32+27")
root.configure(bg="white")
last = None


def label(text, size, color, weight="normal"):
    tk.Label(
        root,
        text=text,
        font=("DejaVu Sans", size, weight),
        bg="white",
        fg=color,
        anchor="w",
    ).pack(fill="x", padx=25, pady=1)


def refresh():
    global last
    root.after(250, refresh)
    marker = Path(os.environ["CF_VIEW"])
    if not marker.exists():
        return
    raw = marker.read_text()
    if last == raw:
        return
    data = json.loads(raw)
    ready = marker.with_suffix(".ready")
    ready.unlink(missing_ok=True)
    last = raw
    for w in root.winfo_children():
        w.destroy()
    root.deiconify()
    root.lift()
    if "path" in data:
        p = Path(data["path"])
        root.title(p.name + "   •   Cloudfolk Viewer")
        if p.suffix.lower() in (".png", ".jpg", ".jpeg"):
            img = Image.open(p)
            img.thumbnail((890, 480))
            root.image = ImageTk.PhotoImage(img)
            tk.Label(root, image=root.image, bg="white").pack(expand=True)
        else:
            label(p.name, 16, "#1a3057", "bold")
            text = tk.Text(
                root,
                wrap="word",
                font=("DejaVu Sans", 13),
                fg="#243853",
                relief="flat",
                padx=22,
                pady=10,
            )
            text.insert("1.0", p.read_text(errors="replace")[:12000])
            text.pack(fill="both", expand=True)
    else:
        root.title("Cloudfolk Search   •   " + data["source"])
        label(" ", 4, "white")
        label(data["query"], 20, "#182a4c", "bold")
        for i, (title, url) in enumerate(data["hits"]):
            label(" ", 4, "white")
            label(str(i + 1) + "    " + title, 13, "#2359ac", "bold")
            label("       " + url, 10, "#267563")
    root.update_idletasks()
    ready.touch()


root.after(100, refresh)
root.mainloop()
