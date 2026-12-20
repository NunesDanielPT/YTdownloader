# -*- coding: utf-8 -*-
"""
YT Downloader — descarrega vídeos do YouTube nas resoluções disponíveis
ou só o áudio (MP3 / WAV / M4A).

Motor: yt-dlp (executável oficial) + Deno (resolve os desafios JS do YouTube)
+ FFmpeg (junta vídeo/áudio e converte). Na primeira execução em Windows as
ferramentas são descarregadas automaticamente para
%LOCALAPPDATA%\\YTDownloader\\bin.

Só usa a biblioteca padrão do Python (tkinter, urllib, subprocess...).
"""

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_NAME = "YT Downloader"
VERSION = "1.3.0"
ENC_NAMES = {"h264_nvenc": "NVIDIA", "h264_qsv": "Intel Quick Sync", "h264_amf": "AMD", "libx264": "processador, x264"}
REPO = "NunesDanielPT/YTdownloader"
IS_WIN = os.name == "nt"

BASE_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "YTDownloader"
BIN_DIR = BASE_DIR / "bin"
CONFIG_FILE = BASE_DIR / "config.json"

TOOL_URLS = {
    "yt-dlp": "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe",
    "deno": "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip",
    "ffmpeg": "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
}

CREATE_NO_WINDOW = 0x08000000 if IS_WIN else 0


def resource(rel: str) -> Path:
    """Caminho de um ficheiro incluído (funciona a correr do .py e do .exe do PyInstaller)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

NAME_TEMPLATES = [
    ("title_res", "Título [resolução]"),
    ("title", "Título"),
    ("channel_title", "Canal - Título [resolução]"),
    ("date_title", "Data - Título [resolução]"),
]


def output_template(key, height=None):
    res = f" [{height}p]" if height else ""
    base = {
        "title": "%(title)s",
        "channel_title": "%(uploader)s - %(title)s" + res,
        "date_title": "%(upload_date>%Y-%m-%d)s - %(title)s" + res,
    }.get(key, "%(title)s" + res)
    return base + ".%(ext)s"


def version_tuple(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.findall(r"\d+", str(v))[:3])


def latest_release():
    """Última release no GitHub: {version, url do instalador, page, notes}."""
    headers = {"User-Agent": f"{APP_NAME}/{VERSION}", "Accept": "application/vnd.github+json"}
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
        ver = data["tag_name"].lstrip("v")
        asset = next((a for a in data.get("assets", [])
                      if re.match(r"^YTDownloader-Setup-.*\.exe$", a["name"])), None)
        return {"version": ver, "page": data.get("html_url"), "notes": data.get("body") or "",
                "url": asset["browser_download_url"] if asset else
                f"https://github.com/{REPO}/releases/download/v{ver}/YTDownloader-Setup-{ver}.exe"}
    except Exception:
        # sem API (limite de pedidos): segue o redirecionamento da página "latest"
        req = urllib.request.Request(f"https://github.com/{REPO}/releases/latest", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as r:
            ver = r.geturl().rstrip("/").rsplit("/", 1)[-1].lstrip("v")
        if not version_tuple(ver):
            raise
        return {"version": ver, "page": f"https://github.com/{REPO}/releases/tag/v{ver}", "notes": "",
                "url": f"https://github.com/{REPO}/releases/download/v{ver}/YTDownloader-Setup-{ver}.exe"}


# --------------------------------------------------------------------------- #
#  Ferramentas externas
# --------------------------------------------------------------------------- #
def exe(name: str) -> str:
    return f"{name}.exe" if IS_WIN else name


def tool_path(name: str):
    """Procura primeiro na pasta bin da app, depois no PATH."""
    local = BIN_DIR / exe(name)
    if local.exists():
        return str(local)
    return shutil.which(name)


def missing_tools():
    return [t for t in ("yt-dlp", "deno", "ffmpeg", "ffprobe") if not tool_path(t)]


def http_download(url: str, dest: Path, progress_cb=None):
    req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{VERSION}"})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(1024 * 256)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress_cb:
                progress_cb(done, total)
    os.replace(tmp, dest)


def install_tools(log, progress, with_ffplay=False):
    """Descarrega o que faltar para BIN_DIR (só Windows)."""
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    need = missing_tools()

    def prog(label):
        def cb(done, total):
            pct = done / total * 100 if total else 0
            progress(pct, f"A descarregar {label}… {done / 1e6:.0f} / {total / 1e6:.0f} MB")
        return cb

    if "yt-dlp" in need:
        log("A descarregar yt-dlp…")
        http_download(TOOL_URLS["yt-dlp"], BIN_DIR / "yt-dlp.exe", prog("yt-dlp"))

    if "deno" in need:
        log("A descarregar Deno (necessário para o YouTube)…")
        z = BIN_DIR / "deno.zip"
        http_download(TOOL_URLS["deno"], z, prog("Deno"))
        with zipfile.ZipFile(z) as zf:
            for m in zf.namelist():
                if m.lower().endswith("deno.exe"):
                    with zf.open(m) as src, open(BIN_DIR / "deno.exe", "wb") as dst:
                        shutil.copyfileobj(src, dst)
        z.unlink(missing_ok=True)

    if "ffmpeg" in need or "ffprobe" in need or with_ffplay:
        log("A descarregar FFmpeg (pode demorar, ~150 MB)…")
        z = BIN_DIR / "ffmpeg.zip"
        http_download(TOOL_URLS["ffmpeg"], z, prog("FFmpeg"))
        with zipfile.ZipFile(z) as zf:
            for m in zf.namelist():
                low = m.lower()
                for name in ("ffmpeg.exe", "ffprobe.exe", "ffplay.exe"):
                    if low.endswith("/bin/" + name):
                        with zf.open(m) as src, open(BIN_DIR / name, "wb") as dst:
                            shutil.copyfileobj(src, dst)
        z.unlink(missing_ok=True)


def kill_tree(p):
    if p and p.poll() is None:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                           capture_output=True, creationflags=CREATE_NO_WINDOW)
        else:
            p.terminate()


def run_capture(args, timeout=None):
    return subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=CREATE_NO_WINDOW, timeout=timeout,
    )


def ytdlp_base_args():
    args = [tool_path("yt-dlp"), "--no-playlist", "--encoding", "utf-8", "--color", "no_color"]
    deno = tool_path("deno")
    if deno:
        args += ["--js-runtimes", f"deno:{deno}"]
    ff = tool_path("ffmpeg")
    if ff:
        args += ["--ffmpeg-location", str(Path(ff).parent)]
    return args


# --------------------------------------------------------------------------- #
#  Análise de formatos
# --------------------------------------------------------------------------- #
def codec_name(vcodec: str) -> str:
    v = (vcodec or "").lower()
    if v.startswith("avc1") or v.startswith("h264"):
        return "H.264"
    if v.startswith("vp09") or v.startswith("vp9"):
        return "VP9"
    if v.startswith("av01"):
        return "AV1"
    if v.startswith(("hev1", "hvc1", "h265")):
        return "HEVC"
    return vcodec or "?"


def fmt_size(b):
    if not b:
        return "—"
    if b >= 1e9:
        return f"~{b / 1e9:.2f} GB"
    return f"~{b / 1e6:.0f} MB"


def fmt_duration(s):
    if not s:
        return "—"
    s = int(s)
    h, m, sec = s // 3600, (s % 3600) // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def est_size(f, duration):
    size = f.get("filesize") or f.get("filesize_approx")
    if not size and f.get("tbr") and duration:
        size = f["tbr"] * 1000 / 8 * duration
    return size or 0


def res_label(w, h):
    short = min(w, h) if w and h else h
    names = {4320: "8K", 2160: "4K", 1440: "1440p (2K)"}
    return names.get(short, f"{short}p")


def build_options(info, prefer_h264=True):
    """Devolve lista de opções [(id, tipo, qualidade, codec, fps, tamanho, spec)]."""
    fmts = info.get("formats") or []
    duration = info.get("duration") or 0

    audios = [f for f in fmts if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    aac = [a for a in audios if (a.get("acodec") or "").startswith("mp4a")]
    best_audio = max(aac or audios, key=lambda a: a.get("abr") or 0, default=None)
    audio_size = est_size(best_audio, duration) if best_audio else 0

    by_h = {}
    for f in fmts:
        if f.get("vcodec") in (None, "none") or not f.get("height"):
            continue
        by_h.setdefault(f["height"], []).append(f)

    opts = []
    for h in sorted(by_h, reverse=True):
        group = by_h[h]
        h264 = [f for f in group if codec_name(f.get("vcodec")) == "H.264"]
        if prefer_h264:
            # igual ao "-S vcodec:h264" do yt-dlp: H.264 se houver, senão o codec mais "leve" (VP9 antes de AV1)
            rank = {"H.264": 0, "VP9": 1, "HEVC": 2, "AV1": 3}
            best_rank = min(rank.get(codec_name(f.get("vcodec")), 9) for f in group)
            pool = [f for f in group if rank.get(codec_name(f.get("vcodec")), 9) == best_rank]
        else:
            pool = group
        pick = max(pool, key=lambda f: f.get("tbr") or 0)
        fps = max((f.get("fps") or 0) for f in group)
        codecs = sorted({codec_name(f.get("vcodec")) for f in group})
        codec_txt = codec_name(pick.get("vcodec"))
        if len(codecs) > 1:
            codec_txt += "  (" + "/".join(codecs) + ")"
        size = est_size(pick, duration)
        if pick.get("acodec") in (None, "none"):
            size += audio_size
        opts.append({
            "kind": "video", "height": h,
            "cols": ("Vídeo MP4", res_label(pick.get("width"), h), codec_txt,
                     f"{fps:g}" if fps else "—", fmt_size(size)),
        })

    abr_src = (best_audio or {}).get("abr") or 0
    for kbps in (320, 256, 192, 128):
        opts.append({"kind": "mp3", "kbps": kbps,
                     "cols": ("Áudio MP3", f"{kbps} kbps", "MP3", "—",
                              fmt_size(kbps * 1000 / 8 * duration) if duration else "—")})
    opts.append({"kind": "m4a", "cols": ("Áudio M4A", f"original ({abr_src:.0f} kbps)" if abr_src else "original",
                                         "AAC (sem reconversão)", "—", fmt_size(audio_size))})
    opts.append({"kind": "wav", "cols": ("Áudio WAV", "48 kHz / 16 bit", "PCM (edição)", "—",
                                         fmt_size(48000 * 2 * 2 * duration) if duration else "—")})
    return opts


# --------------------------------------------------------------------------- #
#  Interface
# --------------------------------------------------------------------------- #
class App(tk.Tk):
    BG, PANEL, FG, MUTED, ACCENT = "#16181d", "#1f2229", "#e8e8ea", "#8b8f99", "#ff2b2b"

    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} {VERSION}")
        self.geometry("920x760")
        self.minsize(780, 640)
        self.configure(bg=self.BG)
        try:
            if IS_WIN:
                self.iconbitmap(default=str(resource("assets/icon.ico")))
            else:
                self._icon = tk.PhotoImage(file=str(resource("assets/icon.png")))
                self.iconphoto(True, self._icon)
        except Exception:
            pass

        self.q = queue.Queue()
        self.proc = None
        self.preview_procs = []
        self.thumb_img = None
        self.cancelled = False
        self.info = None
        self.options = []
        self.cfg = self.load_cfg()

        self.var_url = tk.StringVar()
        self.var_dir = tk.StringVar(value=self.cfg.get("dir") or str(Path.home() / "Downloads"))
        self.var_h264 = tk.BooleanVar(value=self.cfg.get("prefer_h264", True))
        self.var_convert = tk.BooleanVar(value=self.cfg.get("convert_h264", False))
        self.var_status = tk.StringVar(value="Pronto.")
        self.var_info = tk.StringVar(value="Cola um link do YouTube e carrega em Analisar.")
        self.var_title = tk.StringVar(value="")

        self.style()
        self.build()
        self.after(100, self.poll)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.release = None
        self.after(300, self.check_tools)
        self.after(1500, self.startup_checks)

    def startup_checks(self):
        if self.cfg.get("check_updates", True):
            self.check_app_update()
        if not missing_tools():
            self.auto_ytdlp_update()

    # ---------- config ----------
    def load_cfg(self):
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_cfg(self):
        try:
            BASE_DIR.mkdir(parents=True, exist_ok=True)
            self.cfg.update({"dir": self.var_dir.get(), "prefer_h264": self.var_h264.get(),
                             "convert_h264": self.var_convert.get()})
            CONFIG_FILE.write_text(json.dumps(self.cfg, indent=2), encoding="utf-8")
        except Exception:
            pass

    # ---------- UI ----------
    def style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=self.BG, foreground=self.FG, fieldbackground=self.PANEL,
                    bordercolor="#2c3038", font=("Segoe UI", 10))
        s.configure("TFrame", background=self.BG)
        s.configure("TLabel", background=self.BG, foreground=self.FG)
        s.configure("Muted.TLabel", foreground=self.MUTED)
        s.configure("Title.TLabel", font=("Segoe UI Semibold", 16))
        s.configure("VTitle.TLabel", font=("Segoe UI Semibold", 12))
        s.configure("TEntry", fieldbackground=self.PANEL, foreground=self.FG, insertcolor=self.FG, padding=6)
        s.configure("TButton", background="#2a2e37", foreground=self.FG, padding=(12, 6), borderwidth=0)
        s.map("TButton", background=[("active", "#353a45"), ("disabled", "#22252c")],
              foreground=[("disabled", "#5c606a")])
        s.configure("Accent.TButton", background=self.ACCENT, foreground="white", font=("Segoe UI Semibold", 10))
        s.map("Accent.TButton", background=[("active", "#ff5252"), ("disabled", "#5a2a2a")])
        s.configure("TCheckbutton", background=self.BG, foreground=self.FG)
        s.map("TCheckbutton", background=[("active", self.BG)])
        s.configure("Treeview", background=self.PANEL, fieldbackground=self.PANEL, foreground=self.FG,
                    rowheight=26, borderwidth=0)
        s.configure("Treeview.Heading", background="#2a2e37", foreground=self.FG, relief="flat")
        s.map("Treeview", background=[("selected", self.ACCENT)], foreground=[("selected", "white")])
        s.configure("TNotebook", background=self.BG, borderwidth=0)
        s.configure("TNotebook.Tab", background="#2a2e37", foreground=self.FG, padding=(10, 6), borderwidth=0)
        s.map("TNotebook.Tab", background=[("selected", self.ACCENT)], foreground=[("selected", "white")])
        s.configure("TCombobox", fieldbackground=self.PANEL, background="#2a2e37", foreground=self.FG,
                    arrowcolor=self.FG, padding=4)
        s.map("TCombobox", fieldbackground=[("readonly", self.PANEL)], foreground=[("readonly", self.FG)])
        self.option_add("*TCombobox*Listbox.background", self.PANEL)
        self.option_add("*TCombobox*Listbox.foreground", self.FG)
        s.configure("Horizontal.TProgressbar", troughcolor=self.PANEL, background=self.ACCENT, thickness=12)

    def build(self):
        pad = {"padx": 14}
        self.header = tk.Frame(self, bg=self.BG)
        self.header.pack(fill="x", pady=(12, 8), **pad)
        try:
            self.head_img = tk.PhotoImage(file=str(resource("assets/icon.png"))).subsample(8)
            tk.Label(self.header, image=self.head_img, bg=self.BG).pack(side="left", padx=(0, 8))
        except Exception:
            pass
        tk.Label(self.header, text="YT", bg=self.BG, fg=self.FG, font=("Segoe UI Semibold", 16)).pack(side="left")
        tk.Label(self.header, text="DOWNLOADER", bg=self.BG, fg=self.ACCENT,
                 font=("Segoe UI Black", 16)).pack(side="left")
        tk.Label(self.header, text=f"  v{VERSION}", bg=self.BG, fg=self.MUTED, font=("Segoe UI", 9))\
            .pack(side="left", pady=(6, 0))
        ttk.Button(self.header, text="⚙  Definições", command=self.open_settings).pack(side="right")
        self.banner = tk.Frame(self, bg=self.ACCENT)

        row = ttk.Frame(self); row.pack(fill="x", **pad)
        self.ent_url = ttk.Entry(row, textvariable=self.var_url)
        self.ent_url.pack(side="left", fill="x", expand=True)
        self.ent_url.bind("<Return>", lambda e: self.analyze())
        ttk.Button(row, text="Colar", command=self.paste).pack(side="left", padx=(6, 0))
        self.btn_analyze = ttk.Button(row, text="Analisar", style="Accent.TButton", command=self.analyze)
        self.btn_analyze.pack(side="left", padx=(6, 0))

        card = ttk.Frame(self); card.pack(fill="x", pady=(10, 6), **pad)
        self.thumb = tk.Label(card, bg=self.PANEL, width=40, height=10, cursor="hand2",
                              text="sem pré-visualização", fg=self.MUTED, font=("Segoe UI", 9))
        self.thumb.pack(side="left")
        self.thumb.bind("<Button-1>", lambda e: self.preview())
        side = ttk.Frame(card); side.pack(side="left", fill="both", expand=True, padx=(12, 0))
        ttk.Label(side, textvariable=self.var_title, style="VTitle.TLabel", wraplength=540, justify="left")\
            .pack(anchor="w")
        ttk.Label(side, textvariable=self.var_info, style="Muted.TLabel", wraplength=540, justify="left")\
            .pack(anchor="w", pady=(4, 8))
        pv = ttk.Frame(side); pv.pack(anchor="w", side="bottom", fill="x")
        self.btn_preview = ttk.Button(pv, text="▶  Pré-visualizar", command=self.preview, state="disabled")
        self.btn_preview.pack(side="left")
        self.btn_stop_pv = ttk.Button(pv, text="■  Parar", command=self.stop_preview, state="disabled")
        self.btn_stop_pv.pack(side="left", padx=6)
        self.btn_web = ttk.Button(pv, text="Abrir no browser", command=self.open_web, state="disabled")
        self.btn_web.pack(side="left")
        ttk.Label(side, text="Pré-visualiza a linha selecionada · Espaço pausa · F ecrã inteiro · Esc fecha",
                  style="Muted.TLabel").pack(anchor="w", side="bottom", pady=(0, 6))

        tf = ttk.Frame(self); tf.pack(fill="both", expand=True, **pad)
        cols = ("tipo", "qual", "codec", "fps", "size")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", selectmode="browse")
        for c, t, w in zip(cols, ("Tipo", "Qualidade", "Codec", "FPS", "Tamanho est."),
                           (120, 150, 230, 60, 110)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w" if c in ("tipo", "qual", "codec") else "center")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.download())

        opt = ttk.Frame(self); opt.pack(fill="x", pady=(8, 0), **pad)
        ttk.Checkbutton(opt, text="Preferir H.264 (compatível com Premiere / Resolve / TVs)",
                        variable=self.var_h264, command=self.refresh_options).pack(anchor="w")
        ttk.Checkbutton(opt, text="Converter para H.264 se o vídeo vier em VP9/AV1 (1440p/4K) — mais lento",
                        variable=self.var_convert, command=self.save_cfg).pack(anchor="w")

        d = ttk.Frame(self); d.pack(fill="x", pady=(8, 0), **pad)
        ttk.Label(d, text="Guardar em:").pack(side="left")
        ttk.Entry(d, textvariable=self.var_dir).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(d, text="Escolher…", command=self.pick_dir).pack(side="left")
        ttk.Button(d, text="Abrir pasta", command=self.open_dir).pack(side="left", padx=(6, 0))

        b = ttk.Frame(self); b.pack(fill="x", pady=(10, 0), **pad)
        self.btn_dl = ttk.Button(b, text="⬇  Descarregar", style="Accent.TButton", command=self.download)
        self.btn_dl.pack(side="left")
        self.btn_cancel = ttk.Button(b, text="Cancelar", command=self.cancel, state="disabled")
        self.btn_cancel.pack(side="left", padx=6)
        ttk.Label(b, text="Criado por Daniel Nunes", style="Muted.TLabel").pack(side="right")

        self.pb = ttk.Progressbar(self, mode="determinate", maximum=100)
        self.pb.pack(fill="x", pady=(10, 2), **pad)
        ttk.Label(self, textvariable=self.var_status, style="Muted.TLabel").pack(anchor="w", **pad)

        self.log_box = tk.Text(self, height=6, bg="#101216", fg="#9aa0aa", relief="flat",
                               font=("Consolas", 9), wrap="word", state="disabled")
        self.log_box.pack(fill="x", pady=(6, 12), **pad)

    # ---------- helpers ----------
    def post(self, kind, *data):
        self.q.put((kind, data))

    def poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "log":
                    self.log_box.configure(state="normal")
                    self.log_box.insert("end", data[0] + "\n")
                    self.log_box.see("end")
                    self.log_box.configure(state="disabled")
                elif kind == "status":
                    self.var_status.set(data[0])
                elif kind == "progress":
                    pct, txt = data
                    self.pb.configure(mode="determinate"); self.pb.stop()
                    self.pb["value"] = pct
                    if txt:
                        self.var_status.set(txt)
                elif kind == "busy":
                    self.pb.configure(mode="indeterminate"); self.pb.start(12)
                    self.var_status.set(data[0])
                elif kind == "info":
                    self.on_info(data[0])
                elif kind == "done":
                    self.set_busy(False)
                    self.pb.stop(); self.pb.configure(mode="determinate")
                    self.pb["value"] = 100 if data[0] else 0
                    self.var_status.set(data[1])
                    if data[0] and data[2]:
                        wd = self.cfg.get("when_done", "notify")
                        if wd == "open":
                            self.open_dir()
                        elif wd == "notify":
                            messagebox.showinfo(APP_NAME, data[1])
                    elif not data[0] and data[2]:
                        messagebox.showerror(APP_NAME, data[1])
                elif kind == "call":
                    data[0]()
        except queue.Empty:
            pass
        self.after(80, self.poll)

    def log(self, msg):
        self.post("log", msg)

    def set_busy(self, busy):
        st = "disabled" if busy else "normal"
        for w in (self.btn_analyze, self.btn_dl):
            w.configure(state=st)
        self.btn_cancel.configure(state="normal" if busy else "disabled")

    def paste(self):
        try:
            self.var_url.set(self.clipboard_get().strip())
        except tk.TclError:
            pass

    def pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.var_dir.get() or str(Path.home()))
        if d:
            self.var_dir.set(d); self.save_cfg()

    def open_dir(self):
        d = self.var_dir.get()
        if not os.path.isdir(d):
            return
        if IS_WIN:
            os.startfile(d)
        else:
            subprocess.Popen(["xdg-open" if sys.platform != "darwin" else "open", d])

    def on_close(self):
        self.save_cfg()
        self.cancel()
        self.stop_preview()
        self.destroy()

    # ---------- definições ----------
    def open_settings(self, tab=0):
        if getattr(self, "settings_win", None) and self.settings_win.winfo_exists():
            self.settings_win.lift(); self.settings_nb.select(tab)
            return
        w = tk.Toplevel(self)
        self.settings_win = w
        w.title(f"Definições · {APP_NAME}")
        w.configure(bg=self.BG)
        w.geometry("600x500")
        w.resizable(False, False)
        w.transient(self)
        try:
            if IS_WIN:
                w.iconbitmap(str(resource("assets/icon.ico")))
        except Exception:
            pass
        nb = ttk.Notebook(w)
        self.settings_nb = nb
        nb.pack(fill="both", expand=True, padx=12, pady=12)
        g, u, a = (ttk.Frame(nb, padding=16) for _ in range(3))
        nb.add(g, text="  Geral  "); nb.add(u, text="  Atualizações  "); nb.add(a, text="  Sobre  ")

        # --- Geral
        def combo(parent, label, key, choices, row):
            ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=6)
            names = [c[1] for c in choices]
            var = tk.StringVar(value=dict(choices).get(self.cfg.get(key, choices[0][0]), names[0]))
            cb = ttk.Combobox(parent, textvariable=var, values=names, state="readonly", width=36)
            cb.grid(row=row, column=1, sticky="w", padx=(12, 0))
            cb.bind("<<ComboboxSelected>>",
                    lambda e: (self.cfg.__setitem__(key, choices[names.index(var.get())][0]), self.save_cfg()))

        combo(g, "Nome dos ficheiros", "name_tpl", NAME_TEMPLATES, 0)
        combo(g, "Quando terminar", "when_done",
              [("notify", "Mostrar aviso"), ("open", "Abrir a pasta"), ("nothing", "Não fazer nada")], 1)
        combo(g, "Conversão para H.264", "encoder",
              [("auto", "Automático (placa NVIDIA, Intel ou AMD se houver)"), ("cpu", "Só processador (x264)")], 2)
        ttk.Label(g, text="Pasta de destino").grid(row=3, column=0, sticky="w", pady=6)
        df = ttk.Frame(g); df.grid(row=3, column=1, sticky="we", padx=(12, 0))
        ttk.Entry(df, textvariable=self.var_dir, width=28).pack(side="left")
        ttk.Button(df, text="…", width=3, command=self.pick_dir).pack(side="left", padx=4)

        ttk.Separator(g).grid(row=4, column=0, columnspan=2, sticky="we", pady=14)
        ttk.Label(g, text="Ferramentas", style="VTitle.TLabel").grid(row=5, column=0, sticky="w")
        self.var_tools = tk.StringVar(value="a verificar…")
        ttk.Label(g, textvariable=self.var_tools, style="Muted.TLabel", justify="left")\
            .grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 8))
        var_auto_yt = tk.BooleanVar(value=self.cfg.get("auto_ytdlp", True))
        ttk.Checkbutton(g, text="Atualizar o yt-dlp automaticamente ao abrir (1 vez por dia)", variable=var_auto_yt,
                        command=lambda: (self.cfg.__setitem__("auto_ytdlp", var_auto_yt.get()), self.save_cfg()))\
            .grid(row=7, column=0, columnspan=2, sticky="w")
        tb = ttk.Frame(g); tb.grid(row=8, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Button(tb, text="Atualizar yt-dlp", command=self.update_ytdlp).pack(side="left")
        ttk.Button(tb, text="Abrir pasta das ferramentas",
                   command=lambda: BIN_DIR.exists() and os.startfile(BIN_DIR) if IS_WIN else None)\
            .pack(side="left", padx=6)
        threading.Thread(target=self.read_tool_versions, daemon=True).start()

        # --- Atualizações
        ttk.Label(u, text="Versão instalada").grid(row=0, column=0, sticky="w")
        ttk.Label(u, text=VERSION, style="VTitle.TLabel").grid(row=0, column=1, sticky="w", padx=12)
        var_chk = tk.BooleanVar(value=self.cfg.get("check_updates", True))
        ttk.Checkbutton(u, text="Procurar atualizações ao abrir", variable=var_chk,
                        command=lambda: (self.cfg.__setitem__("check_updates", var_chk.get()), self.save_cfg()))\
            .grid(row=1, column=0, columnspan=2, sticky="w", pady=(14, 8))
        self.var_upd = tk.StringVar(value="")
        ub = ttk.Frame(u); ub.grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Button(ub, text="Procurar atualizações", command=lambda: self.check_app_update(manual=True))\
            .pack(side="left")
        ttk.Label(ub, textvariable=self.var_upd, style="Muted.TLabel").pack(side="left", padx=10)
        ttk.Button(u, text="Ver novidades de todas as versões",
                   command=lambda: webbrowser.open(f"https://github.com/{REPO}/releases"))\
            .grid(row=3, column=0, columnspan=2, sticky="w", pady=(14, 0))

        # --- Sobre
        try:
            self.about_img = tk.PhotoImage(file=str(resource("assets/icon.png"))).subsample(2)
            tk.Label(a, image=self.about_img, bg=self.BG).grid(row=0, column=0, rowspan=2, sticky="nw")
        except Exception:
            pass
        name = tk.Frame(a, bg=self.BG); name.grid(row=0, column=1, sticky="sw", padx=16)
        tk.Label(name, text="YT", bg=self.BG, fg=self.FG, font=("Segoe UI Semibold", 22)).pack(side="left")
        tk.Label(name, text="DOWNLOADER", bg=self.BG, fg=self.ACCENT, font=("Segoe UI Black", 22)).pack(side="left")
        ttk.Label(a, text=f"Versão {VERSION}", style="Muted.TLabel").grid(row=1, column=1, sticky="nw", padx=16)
        ttk.Label(a, wraplength=540, justify="left",
                  text="Descarrega vídeos do YouTube na resolução que quiseres (até 4K/8K) ou só o áudio em "
                       "MP3, M4A ou WAV, com pré-visualização antes de descarregar.")\
            .grid(row=2, column=0, columnspan=2, sticky="w", pady=(18, 14))
        ttk.Label(a, text="Criado por").grid(row=3, column=0, columnspan=2, sticky="w")
        ttk.Label(a, text="Daniel Nunes", style="VTitle.TLabel").grid(row=4, column=0, columnspan=2, sticky="w")
        link = tk.Label(a, text="github.com/NunesDanielPT", bg=self.BG, fg="#6ea8ff", cursor="hand2",
                        font=("Segoe UI", 10, "underline"))
        link.grid(row=5, column=0, columnspan=2, sticky="w")
        link.bind("<Button-1>", lambda e: webbrowser.open("https://github.com/NunesDanielPT"))
        ttk.Label(a, wraplength=540, justify="left", style="Muted.TLabel",
                  text="Usa o yt-dlp (Unlicense), o FFmpeg (GPL) e o Deno (MIT), descarregados como programas "
                       "separados. Usa a app para conteúdo teu, com licença livre, ou que tenhas autorização "
                       "para descarregar.")\
            .grid(row=6, column=0, columnspan=2, sticky="w", pady=(18, 0))
        nb.select(tab)

    def read_tool_versions(self):
        def ver(args, rx=None):
            try:
                out = run_capture(args, timeout=20).stdout.strip().splitlines()[0]
                if rx:
                    m = re.search(rx, out)
                    out = m.group(1) if m else out
                return out
            except Exception:
                return "não instalado"
        lines = []
        if tool_path("yt-dlp"):
            lines.append(f"yt-dlp  {ver([tool_path('yt-dlp'), '--version'])}")
        if tool_path("ffmpeg"):
            ff_ver = ver([tool_path("ffmpeg"), "-version"], r"version (\S+)")
            lines.append(f"FFmpeg  {ff_ver[:40]}")
        if tool_path("deno"):
            deno_ver = ver([tool_path("deno"), "--version"], r"deno (\S+)")
            lines.append(f"Deno  {deno_ver}")
        lines.append("FFplay  " + ("instalado" if tool_path("ffplay") else "não instalado (pede-se ao pré-visualizar)"))
        txt = "\n".join(lines) or "Ainda não instaladas."
        self.post("call", lambda: hasattr(self, "var_tools") and self.var_tools.set(txt))

    # ---------- atualizações da app ----------
    def auto_ytdlp_update(self):
        """Atualiza o yt-dlp em segundo plano, no máximo uma vez por dia."""
        if not self.cfg.get("auto_ytdlp", True) or not (BIN_DIR / exe("yt-dlp")).exists():
            return
        if time.time() - self.cfg.get("ytdlp_checked", 0) < 20 * 3600:
            return
        self.cfg["ytdlp_checked"] = time.time()
        self.save_cfg()

        def work():
            try:
                r = run_capture([str(BIN_DIR / exe("yt-dlp")), "-U"], timeout=300)
                last = ((r.stdout + r.stderr).strip().splitlines() or [""])[-1]
                self.log("yt-dlp: " + last)
            except Exception as e:
                self.log(f"yt-dlp: não foi possível atualizar ({e})")
        threading.Thread(target=work, daemon=True).start()

    def check_app_update(self, manual=False):
        if manual and hasattr(self, "var_upd"):
            self.var_upd.set("a procurar…")

        def work():
            try:
                rel = latest_release()
                if version_tuple(rel["version"]) > version_tuple(VERSION):
                    self.release = rel
                    self.post("call", self.show_update_banner)
                    msg = f"Há uma versão nova: {rel['version']}"
                else:
                    msg = "Tens a versão mais recente."
            except Exception:
                msg = "Não foi possível verificar atualizações."
            if manual:
                self.post("call", lambda: hasattr(self, "var_upd") and self.var_upd.set(msg))
        threading.Thread(target=work, daemon=True).start()

    def show_update_banner(self):
        r = self.release
        for c in self.banner.winfo_children():
            c.destroy()
        tk.Label(self.banner, text=f"  ⬆  Há uma versão nova do YT Downloader: {r['version']}  (tens a {VERSION})",
                 bg=self.ACCENT, fg="white", font=("Segoe UI Semibold", 10)).pack(side="left", pady=6)
        tk.Button(self.banner, text="Mais tarde", command=self.banner.pack_forget, relief="flat",
                  bg="#b71c1c", fg="white", activebackground="#c62828", bd=0, padx=10)\
            .pack(side="right", padx=(0, 8), pady=5)
        tk.Button(self.banner, text="Atualizar agora", command=self.do_self_update, relief="flat",
                  bg="white", fg=self.ACCENT, activebackground="#ffe5e5", bd=0, padx=10,
                  font=("Segoe UI Semibold", 9)).pack(side="right", padx=8, pady=5)
        if r.get("notes"):
            tk.Button(self.banner, text="Novidades", command=lambda: messagebox.showinfo(
                f"Novidades da versão {r['version']}", r["notes"][:1500]), relief="flat",
                bg="#b71c1c", fg="white", activebackground="#c62828", bd=0, padx=10).pack(side="right", pady=5)
        self.banner.pack(fill="x", after=self.header, padx=14, pady=(0, 4))

    def do_self_update(self):
        r = self.release
        if self.proc is not None:
            return messagebox.showwarning(APP_NAME, "Há um download a decorrer. Espera que termine ou cancela-o.")
        if not getattr(sys, "frozen", False) or not IS_WIN:
            return webbrowser.open(r["page"])
        self.banner.pack_forget()
        self.set_busy(True)
        dest = Path(os.environ.get("TEMP", BASE_DIR)) / f"YTDownloader-Setup-{r['version']}.exe"

        def work():
            try:
                http_download(r["url"], dest, lambda d, t: self.post(
                    "progress", d / t * 100 if t else 0, f"A descarregar a atualização {r['version']}… "
                                                         f"{d / 1e6:.0f} / {t / 1e6:.0f} MB"))
                subprocess.Popen([str(dest), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                                  "/CLOSEAPPLICATIONS", "/RELAUNCH=1"], creationflags=CREATE_NO_WINDOW)
                self.post("call", self.on_close)
            except Exception as e:
                self.post("done", False, f"Não foi possível atualizar: {e}", True)
        threading.Thread(target=work, daemon=True).start()

    # ---------- ferramentas ----------
    def check_tools(self):
        miss = missing_tools()
        if not miss:
            self.log("Ferramentas OK: " + ", ".join(f"{t} → {tool_path(t)}" for t in ("yt-dlp", "deno", "ffmpeg")))
            return
        if not IS_WIN:
            messagebox.showwarning(APP_NAME, "Instala no sistema: " + ", ".join(miss))
            return
        self.set_busy(True)
        self.log("A instalar ferramentas em falta: " + ", ".join(miss) + " em " + str(BIN_DIR))

        def work():
            try:
                install_tools(self.log, lambda p, t: self.post("progress", p, t))
                self.post("done", True, "Ferramentas instaladas. Pronto a usar.", False)
            except Exception as e:
                self.post("done", False, f"Falha a instalar ferramentas: {e}", True)
        threading.Thread(target=work, daemon=True).start()

    def update_ytdlp(self):
        if not tool_path("yt-dlp"):
            return self.check_tools()
        self.set_busy(True)
        self.post("busy", "A atualizar yt-dlp…")

        def work():
            r = run_capture([tool_path("yt-dlp"), "-U"], timeout=300)
            out = (r.stdout + r.stderr).strip()
            self.log(out)
            self.post("done", r.returncode == 0, out.splitlines()[-1] if out else "Concluído.", False)
        threading.Thread(target=work, daemon=True).start()

    # ---------- análise ----------
    def analyze(self):
        url = self.var_url.get().strip()
        if not url:
            return
        if missing_tools():
            return self.check_tools()
        self.set_busy(True)
        self.tree.delete(*self.tree.get_children())
        self.post("busy", "A analisar o vídeo…")
        self.stop_preview()
        self.info = None
        self.var_title.set("")
        self.var_info.set("…")
        self.thumb_img = None
        self.thumb.configure(image="", text="a carregar…", width=40, height=10)
        for w in (self.btn_preview, self.btn_web):
            w.configure(state="disabled")

        def work():
            try:
                r = run_capture(ytdlp_base_args() + ["-J", url], timeout=180)
                if r.returncode != 0 or not r.stdout.strip():
                    err = [l for l in r.stderr.splitlines() if "ERROR" in l] or r.stderr.splitlines()[-3:]
                    raise RuntimeError("\n".join(err) or "yt-dlp não devolveu dados.")
                for l in r.stderr.splitlines():
                    if "WARNING" in l:
                        self.log(l)
                self.post("info", json.loads(r.stdout))
                self.post("done", True, "Escolhe a qualidade e carrega em Descarregar.", False)
            except Exception as e:
                self.post("call", lambda: (self.var_info.set("Não foi possível analisar este link."),
                                           self.thumb.configure(text="sem pré-visualização")))
                self.post("done", False, f"Erro: {e}", True)
        threading.Thread(target=work, daemon=True).start()

    def on_info(self, info):
        self.info = info
        self.var_title.set(info.get("title") or "?")
        parts = [info.get("uploader") or info.get("channel") or "", fmt_duration(info.get("duration"))]
        if info.get("view_count"):
            parts.append(f"{info['view_count']:,} visualizações".replace(",", " "))
        d = info.get("upload_date") or ""
        if len(d) == 8:
            parts.append(f"{d[6:]}/{d[4:6]}/{d[:4]}")
        self.var_info.set("   ·   ".join(p for p in parts if p))
        for w in (self.btn_preview, self.btn_web):
            w.configure(state="normal")
        self.refresh_options()
        threading.Thread(target=self.load_thumb, args=(info,), daemon=True).start()

    # ---------- pré-visualização ----------
    def load_thumb(self, info):
        """Descarrega a miniatura e converte-a para PNG com o FFmpeg (o tkinter não lê JPG/WebP)."""
        thumbs = [t for t in (info.get("thumbnails") or []) if t.get("url")]
        thumbs.sort(key=lambda t: t.get("preference") or 0, reverse=True)
        cands = [t["url"] for t in thumbs if ".jpg" in t["url"]] or [t["url"] for t in thumbs]
        if info.get("thumbnail"):
            cands.insert(0, info["thumbnail"])
        ff = tool_path("ffmpeg")
        if not ff or not cands:
            return self.post("call", lambda: self.thumb.configure(text="sem miniatura"))
        BASE_DIR.mkdir(parents=True, exist_ok=True)
        src, png = BASE_DIR / "thumb_src", BASE_DIR / "thumb.png"
        for url in cands[:4]:
            try:
                http_download(url, src)
                png.unlink(missing_ok=True)
                r = run_capture([ff, "-y", "-v", "error", "-i", str(src), "-vf",
                                 "scale=288:162:force_original_aspect_ratio=decrease,"
                                 "pad=288:162:(ow-iw)/2:(oh-ih)/2:color=0x1f2229",
                                 "-frames:v", "1", str(png)], timeout=30)
                if r.returncode == 0 and png.exists():
                    def show():
                        self.thumb_img = tk.PhotoImage(file=str(png))
                        self.thumb.configure(image=self.thumb_img, text="", width=288, height=162)
                    return self.post("call", show)
            except Exception:
                continue
        self.post("call", lambda: self.thumb.configure(text="sem miniatura"))

    def open_web(self):
        if self.info:
            webbrowser.open(self.info.get("webpage_url") or self.var_url.get().strip())

    def selected_option(self):
        sel = self.tree.selection()
        if sel:
            return self.options[int(sel[0])]
        return next((o for o in self.options if o["kind"] == "video"), None)

    def preview(self):
        if not self.info:
            return
        if not tool_path("ffplay"):
            if not IS_WIN:
                return self.open_web()
            if not messagebox.askyesno(APP_NAME, "Para pré-visualizar é preciso o FFplay, que vem no pacote do "
                                                 "FFmpeg (~150 MB). Descarregar agora?"):
                return
            self.set_busy(True)

            def work():
                try:
                    install_tools(self.log, lambda p, t: self.post("progress", p, t), with_ffplay=True)
                    ok = bool(tool_path("ffplay"))
                    self.post("done", ok, "FFplay instalado." if ok else "O pacote não trouxe o FFplay.", False)
                    self.post("call", self.preview if ok else self.open_web)
                except Exception as e:
                    self.post("done", False, f"Falha a descarregar o FFplay: {e}", True)
            threading.Thread(target=work, daemon=True).start()
            return

        opt = self.selected_option()
        if not opt:
            return
        self.stop_preview()
        url = self.info.get("webpage_url") or self.var_url.get().strip()
        if opt["kind"] == "video":
            h = opt["height"]
            sort = "vcodec:h264,acodec:aac" if self.var_h264.get() else "acodec:aac"
            fmt_args = ["-f", f"bv*[height={h}]+ba/b[height={h}]", "-S", sort]
            label = opt["cols"][1]
        else:
            fmt_args = ["-f", "ba/b"]
            label = "áudio"
        title = f"Pré-visualização · {self.info.get('title', '')} [{label}]"
        try:
            yt = subprocess.Popen(ytdlp_base_args() + ["-q", "--no-warnings", *fmt_args, "-o", "-", url],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  creationflags=CREATE_NO_WINDOW)
            play = [tool_path("ffplay"), "-hide_banner", "-loglevel", "error", "-autoexit",
                    "-window_title", title]
            if opt["kind"] == "video":
                play += ["-x", "1280", "-y", "720"]
            else:
                play += ["-showmode", "1", "-x", "900", "-y", "300"]
            fp = subprocess.Popen(play + ["-i", "-"], stdin=yt.stdout, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            yt.stdout.close()
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Não foi possível pré-visualizar: {e}")
            return
        self.preview_procs = [yt, fp]
        self.btn_stop_pv.configure(state="normal")
        self.var_status.set(f"A pré-visualizar ({label})… a janela abre dentro de alguns segundos.")
        self.after(1000, self.watch_preview)

    def watch_preview(self):
        procs = self.preview_procs
        if not procs:
            return
        if procs[1].poll() is not None:  # janela do ffplay fechada
            self.stop_preview()
            self.var_status.set("Pré-visualização terminada.")
        else:
            self.after(1000, self.watch_preview)

    def stop_preview(self):
        procs, self.preview_procs = self.preview_procs, []
        for p in procs:
            kill_tree(p)
        try:
            self.btn_stop_pv.configure(state="disabled")
        except Exception:
            pass


    def refresh_options(self):
        self.save_cfg()
        if not self.info:
            return
        self.options = build_options(self.info, self.var_h264.get())
        self.tree.delete(*self.tree.get_children())
        for i, o in enumerate(self.options):
            self.tree.insert("", "end", iid=str(i), values=o["cols"])
        if self.options:
            self.tree.selection_set("0")

    # ---------- download ----------
    def download(self):
        sel = self.tree.selection()
        if not self.info or not sel:
            return messagebox.showinfo(APP_NAME, "Analisa um link e escolhe uma opção primeiro.")
        out = self.var_dir.get().strip()
        try:
            Path(out).mkdir(parents=True, exist_ok=True)
        except Exception:
            return messagebox.showerror(APP_NAME, "Pasta de destino inválida.")
        self.save_cfg()
        opt = self.options[int(sel[0])]
        url = self.info.get("webpage_url") or self.var_url.get().strip()
        args = ytdlp_base_args() + [
            "--newline", "--progress", "--no-mtime",
            "--progress-template",
            "download:PROG %(progress.downloaded_bytes)s %(progress.total_bytes)s "
            "%(progress.total_bytes_estimate)s %(progress.speed)s %(progress.eta)s",
            "--print", "after_move:FILE %(filepath)s",
            "-P", out,
        ]
        if opt["kind"] == "video":
            h = opt["height"]
            sort = "vcodec:h264,acodec:aac" if self.var_h264.get() else "acodec:aac"
            args += ["-f", f"bv*[height={h}]+ba/b[height={h}]", "-S", sort,
                     "--merge-output-format", "mp4", "--embed-metadata",
                     "-o", output_template(self.cfg.get("name_tpl"), h)]
        elif opt["kind"] == "mp3":
            args += ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", f"{opt['kbps']}K",
                     "--embed-thumbnail", "--convert-thumbnails", "jpg", "--embed-metadata",
                     "-o", output_template(self.cfg.get("name_tpl"))]
        elif opt["kind"] == "m4a":
            args += ["-f", "ba[ext=m4a]/ba", "-x", "--audio-format", "m4a", "--embed-metadata",
                     "-o", output_template(self.cfg.get("name_tpl"))]
        elif opt["kind"] == "wav":
            args += ["-f", "ba/b", "-x", "--audio-format", "wav",
                     "--postprocessor-args", "ExtractAudio:-ar 48000 -sample_fmt s16",
                     "-o", output_template(self.cfg.get("name_tpl"))]
        args.append(url)

        self.cancelled = False
        self.set_busy(True)
        self.post("progress", 0, "A iniciar…")
        convert = opt["kind"] == "video" and self.var_convert.get()
        threading.Thread(target=self.run_download, args=(args, convert), daemon=True).start()

    def run_download(self, args, convert):
        files, last_err, stage, last_pct = [], "", 1, 0.0
        try:
            self.proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW, bufsize=1)
            for raw in self.proc.stdout:
                line = ANSI_RE.sub("", raw).strip()
                if not line:
                    continue
                if line.startswith("PROG "):
                    p = line.split()[1:]
                    num = lambda x: float(x) if x not in ("NA", "None") else 0.0
                    done, total, est, speed, eta = (num(x) for x in (p + ["NA"] * 5)[:5])
                    total = total or est
                    pct = done / total * 100 if total else 0
                    if pct + 20 < last_pct:
                        stage += 1  # começou o 2.º ficheiro (áudio)
                    last_pct = pct
                    part = "vídeo" if stage == 1 else "áudio"
                    self.post("progress", pct,
                              f"A descarregar ({part})  {pct:5.1f}%   {speed / 1e6:.1f} MB/s   "
                              f"faltam {fmt_duration(eta) if eta else '—'}")
                elif line.startswith("FILE "):
                    files.append(line[5:])
                else:
                    if "ERROR" in line:
                        last_err = line
                    if "[Merger]" in line or "[ExtractAudio]" in line or "[EmbedThumbnail]" in line:
                        self.post("busy", "A processar com FFmpeg…")
                    self.log(line)
            code = self.proc.wait()
            self.proc = None
            if self.cancelled:
                return self.post("done", False, "Cancelado.", False)
            if code != 0:
                return self.post("done", False, last_err or f"yt-dlp terminou com código {code}", True)

            if convert:
                for f in files:
                    self.convert_h264(f)
                    if self.cancelled:
                        return self.post("done", False, "Cancelado.", False)

            name = Path(files[-1]).name if files else "ficheiro"
            self.post("done", True, f"Concluído: {name}", True)
        except Exception as e:
            self.post("done", False, f"Erro: {e}", True)

    def convert_h264(self, path):
        ffprobe, ffmpeg = tool_path("ffprobe"), tool_path("ffmpeg")
        r = run_capture([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                         "stream=codec_name:format=duration", "-of", "json", path])
        try:
            data = json.loads(r.stdout)
            codec = data["streams"][0]["codec_name"]
            dur = float(data["format"].get("duration") or 0)
        except Exception:
            return
        if codec == "h264":
            self.log("Já está em H.264 — sem conversão.")
            return
        tmp = str(Path(path).with_suffix(".h264tmp.mp4"))
        encoders = [
            # Placa gráfica primeiro (NVIDIA, Intel, AMD); se nenhuma servir, o processador.
            ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0", "-pix_fmt", "yuv420p"],
            ["-c:v", "h264_qsv", "-preset", "slow", "-global_quality", "20", "-pix_fmt", "nv12"],
            ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "19", "-qp_p", "21", "-qp_b", "23", "-pix_fmt", "nv12"],
            ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"],
        ]
        if self.cfg.get("encoder") == "cpu":
            encoders = encoders[-1:]
        for enc in encoders:
            self.log(f"A converter {codec.upper()} → H.264 ({ENC_NAMES[enc[1]]})…")
            cmd = [ffmpeg, "-y", "-hide_banner", "-i", path, *enc,
                   "-c:a", "copy", "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", tmp]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                         creationflags=CREATE_NO_WINDOW)
            for line in self.proc.stdout:
                if line.startswith("out_time_us=") and dur:
                    try:
                        t = int(line.split("=")[1]) / 1e6
                        self.post("progress", min(t / dur * 100, 100),
                                  f"A converter para H.264 ({ENC_NAMES[enc[1]]})  {t / dur * 100:5.1f}%")
                    except ValueError:
                        pass
            code = self.proc.wait()
            self.proc = None
            if self.cancelled:
                Path(tmp).unlink(missing_ok=True)
                return
            if code == 0:
                os.replace(tmp, path)
                self.log("Conversão concluída.")
                return
            Path(tmp).unlink(missing_ok=True)
            if enc[1] != "libx264":
                self.log(f"{ENC_NAMES[enc[1]]} não disponível neste PC — a tentar a seguinte.")
        self.log("Falha na conversão — mantido o ficheiro original.")

    def cancel(self):
        self.cancelled = True
        kill_tree(self.proc)


if __name__ == "__main__":
    if IS_WIN:
        try:  # ícone próprio na barra de tarefas (em vez do do Python)
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NunesDanielPT.YTDownloader")
        except Exception:
            pass
    if "--selftest" in sys.argv:  # usado no GitHub Actions: constrói a janela e as definições e sai
        app = App()
        app.update()
        app.open_settings()
        for i in range(3):
            app.settings_nb.select(i); app.update()
        app.release = {"version": "9.9.9", "url": "", "page": "", "notes": "teste"}
        app.show_update_banner(); app.update()
        app.on_info({"title": "Teste", "uploader": "Canal", "duration": 61, "view_count": 1234,
                     "upload_date": "20260101", "formats": [
                         {"vcodec": "avc1.64", "acodec": "none", "height": 1080, "width": 1920, "fps": 30, "tbr": 4000},
                         {"vcodec": "none", "acodec": "mp4a.40.2", "abr": 128}]})
        app.update()
        app.destroy()
        print("SELFTEST_OK")
        sys.exit(0)
    App().mainloop()
