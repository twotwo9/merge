# -*- coding: utf-8 -*-
"""dept_tools 시작 화면: 각 프로그램을 별도 프로세스로 실행한다."""
import os
import sys
import string
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox

# ───────── 설정 ─────────
CLOSE_AFTER_LAUNCH = False   # False: 시작 화면 유지 / True: 실행 후 닫기
WINDOW_SIZE = (480, 300)
MIN_SIZE = (420, 260)
FONT = ("맑은 고딕", 10)
TITLE_FONT = ("맑은 고딕", 18, "bold")
TITLE_COLOR = "#1a5fb4"
FAIL_CHECK_MS = 1500         # 실행 직후 이 시간 안에 비정상 종료하면 오류 안내

# 프로그램 추가 시 이 목록에만 한 줄 추가하면 버튼이 생긴다.
#  folder : dept_tools 기준 폴더 / script : 폴더 안의 .py (A 방식)
#  exe    : 폴더 안의 .exe (B 방식, launcher가 exe로 배포된 경우 사용)
PROGRAMS = [
    {"key": "car_log", "label": "차량운행일지 작성",
     "folder": r"\git_data\driving_log", "script": "main.py", "exe": "car_log.exe"},
    {"key": "cctv", "label": "CCTV촬영 일괄처리 / SHP파일 생성",
     "folder": r"\git_data\cctv_shp_copy", "script": "cctv_shp_copy.py", "exe": "cctv.exe"},
]
# ────────────────────────

FROZEN = getattr(sys, "frozen", False)
BASE_DIR = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")
IS_WIN = os.name == "nt"


def resolve_folder(folder, filename):
    """드라이브 글자와 무관하게 '\\git_data\\xxx' 형태의 폴더를 찾는다."""
    if os.path.splitdrive(folder)[0]:
        if os.path.isfile(os.path.join(folder, filename)):
            return folder
    rel = os.path.splitdrive(folder)[1].lstrip("\\/")
    drives = [os.path.splitdrive(BASE_DIR)[0]]
    if IS_WIN:
        drives += [f"{ch}:" for ch in string.ascii_uppercase]
    seen = set()
    for d in drives:
        if not d or d.upper() in seen:
            continue
        seen.add(d.upper())
        cand = os.path.join(d + os.sep, rel)
        if os.path.isfile(os.path.join(cand, filename)):
            return cand
    return os.path.join(BASE_DIR, rel)


def gui_python():
    """콘솔 창 없는 pythonw.exe 경로 (없으면 sys.executable)."""
    exe = sys.executable
    if IS_WIN:
        d, n = os.path.split(exe)
        if n.lower() == "python.exe":
            w = os.path.join(d, "pythonw.exe")
            if os.path.isfile(w):
                return w
    return exe


class Launcher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("부서 업무 프로그램")
        self.option_add("*Font", FONT)
        style = ttk.Style(self)
        style.configure(".", font=FONT)          # 테마는 바꾸지 않음(기본 Windows)
        style.configure("Run.TButton", font=FONT, padding=(10, 8))

        w, h = WINDOW_SIZE
        x = (self.winfo_screenwidth() - w) // 2
        y = (self.winfo_screenheight() - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(*MIN_SIZE)

        tk.Label(self, text="부서 업무 프로그램", font=TITLE_FONT,
                 fg=TITLE_COLOR).pack(pady=(20, 12))

        frame = ttk.Frame(self, padding=(24, 0))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)

        self.procs = {}      # key -> Popen
        self.status = {}     # key -> Label
        self.logs = {}       # key -> 로그 파일 핸들
        for i, p in enumerate(PROGRAMS):
            ttk.Button(frame, text=p["label"], style="Run.TButton",
                       command=lambda p=p: self.launch(p)
                       ).grid(row=i, column=0, sticky="ew", pady=5)
            lb = ttk.Label(frame, text="대기", width=8, anchor="e")
            lb.grid(row=i, column=1, padx=(8, 0))
            self.status[p["key"]] = lb

        self.after(1000, self.poll)

    # ── 상태 ──
    def running(self, key):
        pr = self.procs.get(key)
        return pr is not None and pr.poll() is None

    def poll(self):
        for p in PROGRAMS:
            k = p["key"]
            if k in self.procs and not self.running(k):
                self._close_log(k)
                del self.procs[k]
            self.status[k].config(text="실행 중" if self.running(k) else "대기")
        self.after(1000, self.poll)

    def _close_log(self, key):
        f = self.logs.pop(key, None)
        if f:
            try:
                f.close()
            except OSError:
                pass

    # ── 실행 ──
    def build_cmd(self, p):
        fname = p["exe"] if FROZEN else p["script"]
        folder = resolve_folder(p["folder"], fname)
        target = os.path.join(folder, fname)
        if FROZEN:
            return folder, target, [target]
        return folder, target, [gui_python(), target]

    def launch(self, p):
        key, label = p["key"], p["label"]
        if self.running(key):
            messagebox.showinfo("안내", f"'{label}'은(는) 이미 실행 중입니다.")
            return
        folder, target, cmd = self.build_cmd(p)
        if not os.path.isdir(folder):
            messagebox.showerror("폴더 없음", f"프로그램 폴더를 찾을 수 없습니다.\n\n{folder}")
            return
        if not os.path.isfile(target):
            messagebox.showerror("파일 없음", f"실행 파일을 찾을 수 없습니다.\n\n{target}")
            return
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            log = open(os.path.join(LOG_DIR, f"{key}.log"), "w", encoding="utf-8", errors="replace")
        except OSError:
            log = None
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"      # 하위 프로그램 print의 한글/특수문자(✔ 등) 오류 방지
        env["PYTHONUTF8"] = "1"
        kwargs = {"cwd": folder, "env": env, "stdin": subprocess.DEVNULL,
                  "stdout": log or subprocess.DEVNULL,
                  "stderr": log or subprocess.DEVNULL}
        if IS_WIN:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            pr = subprocess.Popen(cmd, **kwargs)
        except Exception as e:
            if log:
                log.close()
            messagebox.showerror("실행 실패",
                                 f"'{label}' 실행에 실패했습니다.\n\n경로: {target}\n"
                                 f"작업 폴더: {folder}\n원인: {e}")
            return
        self.procs[key] = pr
        if log:
            self.logs[key] = log
        self.status[key].config(text="실행 중")
        self.after(FAIL_CHECK_MS, lambda: self.check_early_exit(p, pr, target))
        if CLOSE_AFTER_LAUNCH:
            self.after(FAIL_CHECK_MS + 100, self.destroy)

    def check_early_exit(self, p, pr, target):
        code = pr.poll()
        if code not in (None, 0):
            messagebox.showerror("실행 오류",
                                 f"'{p['label']}'이(가) 시작 직후 종료되었습니다. (코드 {code})\n\n"
                                 f"경로: {target}\n로그: {os.path.join(LOG_DIR, p['key'] + '.log')}")


if __name__ == "__main__":
    Launcher().mainloop()
