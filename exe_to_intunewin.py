"""
EXE to IntuneWin Converter - v2.0 (Fixed + Enhanced)
- Fixes 404 download error with fallback URLs
- Better error handling throughout
- Cleaner UI with status indicators
- Auto-retry download logic
"""

import os, sys, shutil, threading, subprocess, tempfile
from pathlib import Path
from tkinter import (Tk, Frame, Label, Entry, Button, StringVar,
                     filedialog, messagebox, scrolledtext, ttk, Canvas)

# ── URLs (primary + fallback) ─────────────────────────────────────────────────
TOOL_NAME  = "IntuneWinAppUtil.exe"
TOOL_URLS  = [
    "https://github.com/microsoft/Microsoft-Win32-Content-Prep-Tool/raw/master/IntuneWinAppUtil.exe",
    "https://github.com/microsoft/Microsoft-Win32-Content-Prep-Tool/releases/latest/download/IntuneWinAppUtil.exe",
]

# ── Palette ───────────────────────────────────────────────────────────────────
BG      = "#0b0e18"
BG2     = "#12162a"
BG3     = "#1a2035"
BG4     = "#222845"
ACCENT  = "#5c9fff"
ACCENT2 = "#1a3a80"
FG      = "#dce4f5"
FG_DIM  = "#5a6a8a"
FG_LOG  = "#8fa8cc"
BTN     = "#1c3060"
BTN_H   = "#254080"
GREEN   = "#3ddc84"
RED     = "#ff5c72"
YELLOW  = "#ffd166"
ORANGE  = "#ff9f43"


def download_with_fallback(urls: list, dest: str, log_fn) -> bool:
    """Try each URL in order. Return True on first success."""
    import urllib.request, urllib.error
    for url in urls:
        try:
            log_fn(f"  Trying: {url}")
            urllib.request.urlretrieve(url, dest)
            log_fn(f"  Downloaded OK  →  {dest}", GREEN)
            return True
        except urllib.error.HTTPError as e:
            log_fn(f"  HTTP {e.code} — trying next source…", YELLOW)
        except Exception as e:
            log_fn(f"  Failed: {e}", YELLOW)
    return False


class ToolStatus(Frame):
    """Small status pill showing tool state."""
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=BG, **kw)
        self.dot  = Label(self, text="●", bg=BG, fg=FG_DIM, font=("Segoe UI", 10))
        self.text = Label(self, text="Not found", bg=BG, fg=FG_DIM, font=("Segoe UI", 8))
        self.dot.pack(side="left")
        self.text.pack(side="left", padx=(2,0))

    def set(self, msg, color):
        self.dot.config(fg=color)
        self.text.config(text=msg, fg=color)


class App(Tk):
    def __init__(self):
        super().__init__()
        self.title("EXE → IntuneWin Converter  v2.0")
        self.geometry("720x600")
        self.resizable(False, False)
        self.configure(bg=BG)

        self.exe_path = StringVar()
        self.out_dir  = StringVar()
        self.tool_var = StringVar()

        s = ttk.Style(self)
        s.theme_use("default")
        s.configure("TProgressbar",
                     troughcolor=BG4, background=ACCENT,
                     bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT,
                     thickness=6)

        self._build_ui()
        self._detect_tool()

    # ── UI ────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Header
        hdr = Frame(self, bg=BG2, height=70)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        Label(hdr, text="⬡  EXE → IntuneWin", bg=BG2, fg=ACCENT,
              font=("Consolas", 18, "bold")).pack(side="left", padx=20, pady=16)
        Label(hdr, text="Win32 Intune Package Builder", bg=BG2, fg=FG_DIM,
              font=("Segoe UI", 9)).pack(side="left")
        self.status_pill = Label(hdr, text="● Ready", bg=BG2, fg=GREEN,
                                  font=("Segoe UI", 9, "bold"))
        self.status_pill.pack(side="right", padx=20)

        # Separator
        Frame(self, bg=ACCENT2, height=1).pack(fill="x")

        body = Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=20, pady=16)

        # ── Input rows ────────────────────────────────────────────────────────
        self._row(body, "① INSTALLER  (.exe)", self.exe_path, self._pick_exe)

        Label(body, text="② OUTPUT FOLDER  (leave blank = same as EXE)",
              bg=BG, fg=FG_DIM, font=("Segoe UI", 8, "bold"),
              anchor="w").pack(fill="x", pady=(10,2))
        r2 = Frame(body, bg=BG); r2.pack(fill="x")
        self.out_entry = Entry(r2, textvariable=self.out_dir, bg=BG3, fg=FG,
                               insertbackground=FG, font=("Consolas", 9),
                               relief="flat", bd=6)
        self.out_entry.pack(side="left", fill="x", expand=True, padx=(0,6))
        Button(r2, text="Browse…", bg=BTN, fg="white", activebackground=BTN_H,
               font=("Segoe UI", 9), relief="flat", cursor="hand2",
               width=9, command=self._pick_out).pack(side="left")

        # Tool row
        Label(body, text="③ IntuneWinAppUtil.exe  (auto-downloaded if missing)",
              bg=BG, fg=FG_DIM, font=("Segoe UI", 8, "bold"),
              anchor="w").pack(fill="x", pady=(10,2))
        r3 = Frame(body, bg=BG); r3.pack(fill="x")
        self.tool_entry = Entry(r3, textvariable=self.tool_var, bg=BG3, fg=FG,
                                insertbackground=FG, font=("Consolas", 9),
                                relief="flat", bd=6)
        self.tool_entry.pack(side="left", fill="x", expand=True, padx=(0,6))
        Button(r3, text="Browse…", bg=BTN, fg="white", activebackground=BTN_H,
               font=("Segoe UI", 9), relief="flat", cursor="hand2",
               width=9, command=self._pick_tool).pack(side="left")

        self.tool_status = ToolStatus(body)
        self.tool_status.pack(anchor="w", pady=(3,0))

        # ── Action buttons ────────────────────────────────────────────────────
        btn_row = Frame(body, bg=BG); btn_row.pack(fill="x", pady=(14,6))

        self.diag_btn = Button(btn_row, text="🔍  DIAGNOSE",
                               bg=BG4, fg=YELLOW, activebackground=BG3,
                               font=("Segoe UI", 10, "bold"), relief="flat",
                               cursor="hand2", height=2, command=self._diagnose)
        self.diag_btn.pack(side="left", fill="x", expand=True, padx=(0,6))

        self.dl_btn = Button(btn_row, text="⬇  DOWNLOAD TOOL",
                             bg=BG4, fg=ORANGE, activebackground=BG3,
                             font=("Segoe UI", 10, "bold"), relief="flat",
                             cursor="hand2", height=2, command=self._download_tool_only)
        self.dl_btn.pack(side="left", fill="x", expand=True, padx=(0,6))

        self.conv_btn = Button(btn_row, text="▶  CONVERT",
                               bg=ACCENT2, fg="white", activebackground=BTN_H,
                               font=("Segoe UI", 10, "bold"), relief="flat",
                               cursor="hand2", height=2, command=self._start)
        self.conv_btn.pack(side="left", fill="x", expand=True)

        # Progress bar
        self.pb = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.pb.pack(fill="x", pady=(4,6))

        # Log
        Label(body, text="OUTPUT LOG", bg=BG, fg=FG_DIM,
              font=("Segoe UI", 8, "bold"), anchor="w").pack(fill="x")
        self.log = scrolledtext.ScrolledText(
            body, height=9, bg="#070a12", fg=FG_LOG,
            font=("Consolas", 9), relief="flat", bd=0,
            selectbackground=ACCENT2, state="disabled")
        self.log.pack(fill="both", expand=True, pady=(2,0))

    def _row(self, parent, title, var, cmd):
        Label(parent, text=title, bg=BG, fg=FG_DIM,
              font=("Segoe UI", 8, "bold"), anchor="w").pack(fill="x", pady=(4,2))
        row = Frame(parent, bg=BG); row.pack(fill="x")
        Entry(row, textvariable=var, bg=BG3, fg=FG,
              insertbackground=FG, font=("Consolas", 9),
              relief="flat", bd=6).pack(side="left", fill="x", expand=True, padx=(0,6))
        Button(row, text="Browse…", bg=BTN, fg="white", activebackground=BTN_H,
               font=("Segoe UI", 9), relief="flat", cursor="hand2",
               width=9, command=cmd).pack(side="left")

    # ── File pickers ──────────────────────────────────────────────────────────
    def _pick_exe(self):
        p = filedialog.askopenfilename(title="Select EXE installer",
                                       filetypes=[("EXE", "*.exe"), ("All", "*.*")])
        if p:
            self.exe_path.set(p)
            if not self.out_dir.get():
                self.out_dir.set(str(Path(p).parent))

    def _pick_out(self):
        p = filedialog.askdirectory(title="Select output folder")
        if p: self.out_dir.set(p)

    def _pick_tool(self):
        p = filedialog.askopenfilename(title="Select IntuneWinAppUtil.exe",
                                       filetypes=[("EXE", "*.exe"), ("All", "*.*")])
        if p:
            self.tool_var.set(p)
            self.tool_status.set("Ready (manual)", GREEN)

    def _detect_tool(self):
        candidates = [
            Path(sys.argv[0]).parent / TOOL_NAME,
            Path(__file__).parent / TOOL_NAME,
            Path.home() / "Downloads" / TOOL_NAME,
        ]
        for t in candidates:
            if t.exists():
                self.tool_var.set(str(t))
                self.tool_status.set(f"Found: {t.name}", GREEN)
                self._log(f"Tool detected: {t}", GREEN)
                return
        self.tool_status.set("Not found — will auto-download", YELLOW)
        self._log("IntuneWinAppUtil.exe not found locally. Will download on Convert.", YELLOW)

    # ── Logging ───────────────────────────────────────────────────────────────
    def _log(self, msg, color=None):
        self.log.configure(state="normal")
        idx = self.log.index("end-1c")
        self.log.insert("end", msg + "\n")
        if color:
            end = self.log.index("end-1c")
            tag = f"c{color.replace('#','')}"
            self.log.tag_configure(tag, foreground=color)
            self.log.tag_add(tag, idx, end)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _prog(self, v):
        self.pb["value"] = max(0, min(100, v * 100))
        self.update_idletasks()

    def _set_status(self, text, color=FG):
        self.status_pill.config(text=f"● {text}", fg=color)

    # ── Validation ────────────────────────────────────────────────────────────
    def _validate(self):
        exe = self.exe_path.get().strip()
        if not exe or not Path(exe).is_file():
            messagebox.showerror("No EXE selected", "Please select a valid .exe installer file.")
            return None, None
        out = self.out_dir.get().strip() or str(Path(exe).parent)
        self.out_dir.set(out)
        return exe, out

    def _lock_ui(self, locked=True):
        state = "disabled" if locked else "normal"
        for w in (self.diag_btn, self.dl_btn, self.conv_btn):
            w.config(state=state)

    # ── Diagnose ──────────────────────────────────────────────────────────────
    def _diagnose(self):
        exe, _ = self._validate()
        if not exe: return
        self._clear_log()
        self._log("─" * 58, ACCENT)
        self._log("  DIAGNOSTIC  —  Files in source folder", YELLOW)
        self._log("─" * 58, ACCENT)

        src = Path(exe).parent
        files = [f for f in src.rglob("*") if f.is_file()]
        total = sum(f.stat().st_size for f in files)

        self._log(f"\n  Folder : {src}")
        self._log(f"  Files  : {len(files)}")
        self._log(f"  Total  : {total/1_048_576:.2f} MB\n")

        for f in sorted(files, key=lambda x: -x.stat().st_size)[:25]:
            mb   = f.stat().st_size / 1_048_576
            rel  = f.relative_to(src)
            mark = "  ◄ YOUR EXE" if f == Path(exe) else ""
            col  = GREEN if f == Path(exe) else (RED if mb > 50 else FG_LOG)
            self._log(f"  {mb:8.2f} MB   {rel}{mark}", col)

        if len(files) > 25:
            self._log(f"\n  … and {len(files)-25} more files", YELLOW)

        self._log(f"\n  Only the selected EXE will be isolated to a temp")
        self._log(f"  folder before conversion — nothing else is included.", GREEN)
        self._log(f"\n  Estimated .intunewin size: "
                  f"~{Path(exe).stat().st_size/1_048_576*1.3:.1f} MB")
        self._log("─" * 58, ACCENT)

    # ── Download tool only ────────────────────────────────────────────────────
    def _download_tool_only(self):
        self._lock_ui(True)
        self._clear_log()
        self._set_status("Downloading tool…", YELLOW)
        threading.Thread(target=self._do_download_tool, daemon=True).start()

    def _do_download_tool(self):
        dest = str(Path(sys.argv[0]).parent / TOOL_NAME)
        self._log("Downloading IntuneWinAppUtil.exe…")
        ok = download_with_fallback(TOOL_URLS, dest, self._log)
        if ok:
            self.tool_var.set(dest)
            self.tool_status.set("Downloaded & ready", GREEN)
            self._set_status("Tool ready", GREEN)
            messagebox.showinfo("Downloaded", f"Saved to:\n{dest}")
        else:
            self._set_status("Download failed", RED)
            self._log("\nAll download sources failed.", RED)
            self._log("Download manually from:", YELLOW)
            self._log("  https://github.com/microsoft/Microsoft-Win32-Content-Prep-Tool/releases", YELLOW)
            messagebox.showerror("Download Failed",
                "Could not download IntuneWinAppUtil.exe.\n\n"
                "Download it manually from:\n"
                "github.com/microsoft/Microsoft-Win32-Content-Prep-Tool/releases\n\n"
                "Then use Browse… to point to it.")
        self._lock_ui(False)

    # ── Convert ───────────────────────────────────────────────────────────────
    def _start(self):
        exe, out = self._validate()
        if not exe: return
        os.makedirs(out, exist_ok=True)
        self._lock_ui(True)
        self._clear_log()
        self._prog(0)
        self._set_status("Converting…", YELLOW)
        threading.Thread(target=self._convert, args=(exe, out), daemon=True).start()

    def _convert(self, exe, out):
        tmp = None
        try:
            # ── Step 1: Resolve tool ──────────────────────────────────────────
            tool = self.tool_var.get().strip()
            if not tool or not Path(tool).is_file():
                self._log("Tool not found locally — downloading…", YELLOW)
                self._prog(0.05)
                dest = str(Path(sys.argv[0]).parent / TOOL_NAME)
                ok   = download_with_fallback(TOOL_URLS, dest, self._log)
                if not ok:
                    raise RuntimeError(
                        "Could not download IntuneWinAppUtil.exe.\n"
                        "Use the DOWNLOAD TOOL button or Browse to set it manually.")
                tool = dest
                self.tool_var.set(tool)
                self.tool_status.set("Downloaded", GREEN)

            self._prog(0.15)
            self._log(f"Tool     : {tool}", GREEN)

            # ── Step 2: Isolate EXE in temp folder ───────────────────────────
            tmp = tempfile.mkdtemp(prefix="intunewin_")
            shutil.copy2(exe, tmp)

            exe_name = Path(exe).name
            exe_mb   = Path(exe).stat().st_size / 1_048_576
            tmp_files = list(Path(tmp).iterdir())

            self._log(f"EXE      : {exe_name}  ({exe_mb:.2f} MB)")
            self._log(f"Temp     : {tmp}")
            self._log(f"Output   : {out}")
            self._log(f"Isolated : {len(tmp_files)} file(s) in temp  (expected: 1)")

            if len(tmp_files) != 1:
                self._log("WARNING: temp folder has unexpected files!", YELLOW)

            self._prog(0.30)

            # ── Step 3: Run conversion ────────────────────────────────────────
            cmd = [tool, "-c", tmp, "-s", exe_name, "-o", out, "-q"]
            self._log(f"\nRunning: {' '.join(cmd)}\n")
            self._prog(0.45)

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600,
                cwd=tmp
            )
            self._prog(0.85)

            for line in (result.stdout or "").strip().splitlines():
                self._log(f"  {line}")
            for line in (result.stderr or "").strip().splitlines():
                self._log(f"  ! {line}", YELLOW)

            # ── Step 4: Find output ───────────────────────────────────────────
            hits = list(Path(out).glob("*.intunewin"))
            expected = Path(out) / f"{Path(exe).stem}.intunewin"
            out_file = expected if expected.exists() else (hits[0] if hits else None)

            self._prog(1.0)

            if out_file and out_file.exists():
                dst_mb = out_file.stat().st_size / 1_048_576
                ratio  = dst_mb / exe_mb if exe_mb > 0 else 0
                col    = GREEN if ratio < 3 else YELLOW

                self._log("\n" + "─" * 58, ACCENT)
                self._log(f"  Original : {exe_mb:.2f} MB", FG)
                self._log(f"  Package  : {dst_mb:.2f} MB  ({ratio:.1f}×)", col)
                self._log(f"  Output   : {out_file}", GREEN)
                self._log("─" * 58, ACCENT)

                if ratio > 3:
                    self._log("⚠ Ratio > 3× is unusual — run DIAGNOSE.", YELLOW)

                self._set_status("Done ✓", GREEN)
                messagebox.showinfo("Conversion Complete",
                    f"Package created successfully!\n\n"
                    f"File: {out_file.name}\n"
                    f"Size: {dst_mb:.2f} MB  ({ratio:.1f}× of original)\n\n"
                    f"Upload in Intune:\n"
                    f"Apps → Windows → Add → Windows app (Win32)")
            else:
                rc = result.returncode
                self._log(f"\n✗ No .intunewin created  (exit code: {rc})", RED)
                if rc == 0:
                    self._log("Exit code is 0 but no output file — check output folder permissions.", YELLOW)
                self._set_status("Failed", RED)
                messagebox.showerror("Conversion Failed",
                    f"No .intunewin file was produced (exit code: {rc}).\n"
                    f"Check the log for details.")

        except RuntimeError as e:
            self._log(f"\n✗ {e}", RED)
            self._set_status("Error", RED)
            messagebox.showerror("Error", str(e))

        except subprocess.TimeoutExpired:
            self._log("✗ Conversion timed out (>10 min).", RED)
            self._set_status("Timeout", RED)
            messagebox.showerror("Timeout", "Conversion took too long and was cancelled.")

        except FileNotFoundError as e:
            self._log(f"✗ File not found: {e}", RED)
            self._set_status("Error", RED)
            messagebox.showerror("File Not Found", str(e))

        except Exception as e:
            self._log(f"✗ Unexpected error: {e}", RED)
            self._set_status("Error", RED)
            messagebox.showerror("Unexpected Error", str(e))

        finally:
            if tmp and Path(tmp).exists():
                shutil.rmtree(tmp, ignore_errors=True)
                self._log("Temp folder cleaned up.")
            self._lock_ui(False)
            self._prog(0)


if __name__ == "__main__":
    App().mainloop()
