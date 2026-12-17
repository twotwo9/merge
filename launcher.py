# -*- coding: utf-8 -*-
"""출장소 통합 업무 프로그램 시작 화면: 각 프로그램을 별도 프로세스로 실행한다."""
import os
import io
import re
import sys
import json
import shutil
import string
import struct
import base64
import subprocess
import tkinter as tk
import tkinter.font as tkfont
from fractions import Fraction
from tkinter import ttk, messagebox, filedialog, colorchooser

try:
    from PIL import Image, ImageTk      # 있으면 로고를 부드럽게 확대/축소(없어도 동작)
except ImportError:
    Image = ImageTk = None

# ───────── 설정 ─────────
CLOSE_AFTER_LAUNCH = False   # False: 시작 화면 유지 / True: 실행 후 닫기
WINDOW_SIZE = (500, 360)
MIN_SIZE = (440, 330)
DEFAULT_FONT_FAMILY = "맑은 고딕"
FONT_SIZE_RANGE = (8, 24)          # 본문 글꼴 크기 범위
TITLE_SIZE_RANGE = (10, 48)
TITLE_LINES = ("치수과 출장소", "통합 업무 프로그램")
TITLE_GAP_X = 24                   # 로고와 제목 글자 사이 간격(px)
TITLE_GAP_Y = 12                   # 제목 윗줄과 아랫줄 사이 간격(px)
TITLE_COLOR = "#1a5fb4"
TAB_SELECTED_COLOR = "#1a5fb4"     # 선택된 탭 글자색 (제목 색과 별개)
FAIL_CHECK_MS = 1500         # 실행 직후 이 시간 안에 비정상 종료하면 오류 안내

# 글꼴 폴더 (위에서부터 차례로 찾는다). 드라이브 글자나 절대 경로는 쓰지 않고 "상대 경로"만 적는다.
#  - launcher 가 있는 폴더(BASE_DIR)에서 시작해, 위쪽 폴더로 한 단계씩 올라가며 그 경로가 있는지 찾는다.
#  - 아래 예시의 [드라이브]는 launcher 가 실제로 놓인 드라이브(C:, D:, E: ...)가 자동으로 들어간다는 뜻이다.
#    예) launcher 가 [드라이브]\...\merge 폴더에 있을 때
#        "font"        → [드라이브]\...\merge\font
#        "merge\font"  → [드라이브]\...\merge\font   (한 단계 위 폴더에서 merge\font 를 발견)
#  - 앞에 \ 를 붙인 경로(\git_data\xxx)만 모든 드라이브에서 찾는다.
FONT_FOLDERS = [r"merge\font", "font", "fonts"]
FONT_EXTS = (".ttf", ".otf", ".ttc")

# 로고
LOGO_MASTER_PX = 400
LOGO_CHOICES = [48, 64, 80, 96, 112, 128, 160, 192, 224, 256, 300]   # 목록에서 선택
LOGO_PV_CHOICES = [96, 128, 160, 180, 220, 260, 300, 360]   # 로고 탭 미리보기 크기 목록
LOGO_PV_RANGE = (64, 400)
LOGO_MIN = 32
LOGO_MAX = 1000              # 300 초과는 직접 입력 (화면 높이에 따라 더 제한됨)
WIN_W_RANGE = (MIN_SIZE[0], 1400)
WIN_H_RANGE = (MIN_SIZE[1], 1000)
DEFAULT_SETTINGS = {"win_w": 500, "win_h": 360, "logo": 300,
                    "font": "08서울남산체 M", "font_size": 11,
                    "title_font": "08서울남산체 B", "title_size": 31, "title_size2": 23, "title_bold": False,   # 제목 1줄 / 2줄 글자 크기
                    "title_color": "#ff8000", "title_color2": "#1a5fb4",   # 제목 1줄 / 2줄 글자 색
                    "body_color": "#000000",                               # 본문 글자 색
                    "caption_color": "#1f3a5f",                            # 창 제목 표시줄 색
                    "topmost": False,                                      # 모든 창 맨 위에 표시
                    "logo_preview": 220,                                    # 로고 탭 미리보기 크기(px)
                    "logo_data": "",                                       # 사용자 로고(PNG base64). 비우면 내장 로고
                    "font_folder": ""}                                     # 지정 글꼴 폴더 (비우면 FONT_FOLDERS만 사용)

# 프로그램 추가 시 이 목록에만 한 줄 추가하면 버튼이 생긴다.
#  folder : 폴더 경로. 드라이브 글자 없이 \git_data\xxx 로 쓰면 모든 드라이브에서 찾는다.
#  script : 폴더 안의 .py (A 방식) / exe : 폴더 안의 .exe (B 방식, launcher가 exe일 때)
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
SETTINGS_PATH = os.path.join(BASE_DIR, "launcher_settings.json")
IS_WIN = os.name == "nt"


def candidate_drives():
    """launcher 가 있는 드라이브를 먼저, 그다음 A~Z."""
    drives = [os.path.splitdrive(BASE_DIR)[0]]
    if IS_WIN:
        drives += [f"{ch}:" for ch in string.ascii_uppercase]
    seen, out = set(), []
    for d in drives:
        if d and d.upper() not in seen:
            seen.add(d.upper())
            out.append(d)
    return out


def resolve_folder(folder, filename):
    """드라이브 글자와 무관하게 '\\git_data\\xxx' 형태의 폴더를 찾는다."""
    if os.path.splitdrive(folder)[0]:
        if os.path.isfile(os.path.join(folder, filename)):
            return folder
    rel = os.path.splitdrive(folder)[1].lstrip("\\/")
    for d in candidate_drives():
        cand = os.path.join(d + os.sep, rel)
        if os.path.isfile(os.path.join(cand, filename)):
            return cand
    return os.path.join(BASE_DIR, rel)


def resolve_dirs(folder):
    """폴더 경로에서 실제로 존재하는 폴더 목록을 돌려준다.
    드라이브 글자 있음: 그대로 / \\로 시작: 모든 드라이브에서 /
    그 외(상대 경로): launcher 폴더부터 위쪽 폴더로 올라가며 찾는다."""
    if os.path.splitdrive(folder)[0]:
        cands = [folder]
    elif folder.startswith(("\\", "/")):
        rel = folder.lstrip("\\/")
        cands = [os.path.join(d + os.sep, rel) for d in candidate_drives()]
    else:
        cands, cur = [], BASE_DIR
        for _ in range(12):                      # 위쪽 폴더로 최대 12단계
            cands.append(os.path.join(cur, folder))
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    out = []
    for c in cands:
        c = os.path.normpath(c)
        if os.path.isdir(c) and c not in out:
            out.append(c)
    return out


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


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    raw = {}
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            raw = {}
    except (OSError, ValueError):
        raw = {}
    for k in ("win_w", "win_h", "logo", "font_size", "title_size", "title_size2"):
        if isinstance(raw.get(k), int) and not isinstance(raw.get(k), bool):
            s[k] = raw[k]
    for k in ("font", "title_font"):
        if isinstance(raw.get(k), str) and raw[k].strip():
            s[k] = raw[k].strip()
    if isinstance(raw.get("font_folder"), str):
        s["font_folder"] = raw["font_folder"].strip()
    for k in ("title_color", "title_color2", "body_color", "caption_color"):
        if isinstance(raw.get(k), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", raw[k].strip()):
            s[k] = raw[k].strip().lower()
    if isinstance(raw.get("logo_preview"), int) and not isinstance(raw.get("logo_preview"), bool):
        s["logo_preview"] = max(LOGO_PV_RANGE[0], min(LOGO_PV_RANGE[1], raw["logo_preview"]))
    if isinstance(raw.get("logo_data"), str):
        s["logo_data"] = "".join(raw["logo_data"].split())
    if isinstance(raw.get("topmost"), bool):
        s["topmost"] = raw["topmost"]
    if isinstance(raw.get("title_bold"), bool):
        s["title_bold"] = raw["title_bold"]
    s["win_w"] = max(WIN_W_RANGE[0], min(WIN_W_RANGE[1], s["win_w"]))
    s["win_h"] = max(WIN_H_RANGE[0], min(WIN_H_RANGE[1], s["win_h"]))
    s["logo"] = max(LOGO_MIN, min(LOGO_MAX, s["logo"]))
    s["font_size"] = max(FONT_SIZE_RANGE[0], min(FONT_SIZE_RANGE[1], s["font_size"]))
    for k in ("title_size", "title_size2"):
        s[k] = max(TITLE_SIZE_RANGE[0], min(TITLE_SIZE_RANGE[1], s[k]))
    return s


def save_settings(s):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=1)
        return None
    except OSError as e:
        return str(e)


# ── 글꼴 파일 ──
def read_font_names(path):
    """글꼴 파일(ttf/otf/ttc)의 이름표(name table)에서 글꼴 이름 후보를 읽는다. 영어 이름이 먼저."""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            off = 0
            if head[:4] == b"ttcf":
                f.seek(12)
                off = struct.unpack(">I", f.read(4))[0]
                f.seek(off)
                head = f.read(12)
            num = struct.unpack(">H", head[4:6])[0]
            f.seek(off + 12)
            dirdata = f.read(16 * num)
            table = None
            for i in range(num):
                e = 16 * i
                if dirdata[e:e + 4] == b"name":
                    table = struct.unpack(">II", dirdata[e + 8:e + 16])
            if not table:
                return []
            f.seek(table[0])
            data = f.read(table[1])
        count, strofs = struct.unpack(">HH", data[2:6])
        cands = []
        for i in range(count):
            r = 6 + 12 * i
            pid, eid, lid, nid, ln, so = struct.unpack(">6H", data[r:r + 12])
            if nid not in (1, 4, 16):
                continue
            raw = data[strofs + so:strofs + so + ln]
            if pid in (0, 3):
                name = raw.decode("utf-16-be", "ignore")
            elif pid == 1:
                name = raw.decode("mac-roman", "ignore")
            else:
                continue
            rank = (0 if (pid == 3 and lid == 0x409) else 1 if pid == 3 else 2, 0 if nid == 1 else 1)
            if name.strip():
                cands.append((rank, name.strip()))
        out = []
        for _, n in sorted(cands):
            if n not in out:
                out.append(n)
        return out
    except Exception:
        return []


def folder_setting_value(path):
    """고른 폴더를 설정에 저장할 값으로 바꾼다. 같은 드라이브면 launcher 위치 기준 상대 경로(PC가 바뀌어도 안전),
    다른 드라이브면 드라이브 포함 경로."""
    path = os.path.normpath(path)
    try:
        return os.path.relpath(path, BASE_DIR)
    except ValueError:
        return path


def swatch_fg(color):
    """배경색 위에서 잘 보이는 글자색(검정/흰색)."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#000000" if (r * 299 + g * 587 + b * 114) / 1000 > 140 else "#ffffff"


def set_titlebar_color(win, color):
    """창 제목 표시줄 색을 바꾼다. Windows 11 은 지정한 색, Windows 10 은 색 대신 어두운/밝은 제목줄로 구분한다."""
    if not IS_WIN:
        return False
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
        dark = swatch_fg(color) == "#ffffff"

        def attr(code, val):
            v = ctypes.c_int(val)
            return ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, code, ctypes.byref(v), ctypes.sizeof(v))

        ok = attr(35, r | (g << 8) | (b << 16)) == 0            # 제목줄 색 (Win11)
        if ok:
            attr(36, 0xFFFFFF if dark else 0x000000)             # 제목줄 글자색
            attr(34, r | (g << 8) | (b << 16))                   # 테두리 색
        elif attr(20, int(dark)) != 0:                           # Win10: 어두운 제목줄 모드
            attr(19, int(dark))
        return ok
    except Exception:
        return False


def make_logo_data(path):
    """그림 파일 → 설정 파일에 넣을 PNG(base64) 문자열. 실패하면 예외를 낸다.
    Pillow 가 있으면 jpg/bmp/webp 등도 받아 정사각형(투명 여백)·최대 LOGO_MASTER_PX 로 줄이고,
    없으면 PNG/GIF 만 받는다."""
    if Image is not None:
        im = Image.open(path).convert("RGBA")
        im.thumbnail((LOGO_MASTER_PX, LOGO_MASTER_PX), Image.LANCZOS)
        side = max(im.size)
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
        buf = io.BytesIO()
        canvas.save(buf, "PNG", optimize=True)
        raw = buf.getvalue()
    else:
        with open(path, "rb") as f:
            raw = f.read()
        if not (raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[:4] == b"GIF8"):
            raise ValueError("Pillow 가 없어 PNG 또는 GIF 파일만 쓸 수 있습니다. (pip install pillow 하면 jpg 등도 가능)")
        if len(raw) > 700 * 1024:
            raise ValueError("파일이 너무 큽니다. (700KB 이하 PNG/GIF 를 쓰거나 Pillow 를 설치하세요)")
    return base64.b64encode(raw).decode("ascii")


def has_hangul(text):
    return any("\uac00" <= ch <= "\ud7a3" for ch in text)


def display_name(names):
    """목록에 보일 이름: 한글 이름이 있으면 그것, 없으면 첫 이름."""
    return next((n for n in names if has_hangul(n)), names[0])


def register_font_file(path):
    """설치하지 않은 글꼴 파일을 이 프로그램에서만 쓰도록 등록한다. (Windows)"""
    if not IS_WIN or not os.path.isfile(path):
        return False
    try:
        import ctypes
        return ctypes.windll.gdi32.AddFontResourceExW(path, 0x10, 0) > 0   # FR_PRIVATE
    except Exception:
        return False


def min_width_for_logo(logo):
    """로고 + 제목 글자가 한 줄에 들어가는 최소 너비."""
    return max(MIN_SIZE[0], logo + 330)


def min_height_for_logo(logo):
    """로고가 커져도 버튼이 잘리지 않게 하는 최소 높이."""
    return max(MIN_SIZE[1], logo + 190 + 30 * max(len(PROGRAMS) - 2, 0))


class AppToplevel(tk.Toplevel):
    """이 프로그램에서 새로 만드는 모든 창의 기반 클래스.
    제목 표시줄 색을 메인 화면(설정의 caption_color)과 자동으로 똑같이 맞춘다.
    → 앞으로 새 창은 tk.Toplevel 대신 AppToplevel 을 상속해서 만들 것."""

    def __init__(self, app, **kw):
        super().__init__(app, **kw)
        self.app = app
        self.bind("<Map>", self._on_map, add="+")

    def _on_map(self, event):
        if event.widget is self:
            self.apply_titlebar()

    def apply_titlebar(self):
        set_titlebar_color(self, self.app.settings["caption_color"])


class SettingsDialog(AppToplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("설정")
        self.transient(app)
        self.resizable(False, False)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=12, pady=(12, 6))
        tab = ttk.Frame(nb, padding=16)
        nb.add(tab, text="화면 설정")
        ftab = ttk.Frame(nb, padding=16)
        nb.add(ftab, text="글꼴")

        s = app.settings
        self.v_w = tk.StringVar(value=str(s["win_w"]))
        self.v_h = tk.StringVar(value=str(s["win_h"]))
        self.v_logo = tk.StringVar(value=str(s["logo"]))
        rows = [
            ("창 너비 (px)", ttk.Spinbox(tab, from_=WIN_W_RANGE[0], to=WIN_W_RANGE[1],
                                       increment=10, width=8, textvariable=self.v_w),
             f"{WIN_W_RANGE[0]}~{WIN_W_RANGE[1]}"),
            ("창 높이 (px)", ttk.Spinbox(tab, from_=WIN_H_RANGE[0], to=WIN_H_RANGE[1],
                                       increment=10, width=8, textvariable=self.v_h),
             f"{WIN_H_RANGE[0]}~{WIN_H_RANGE[1]}"),
        ]
        for i, (text, widget, hint) in enumerate(rows):
            ttk.Label(tab, text=text).grid(row=i, column=0, sticky="w", pady=6)
            widget.grid(row=i, column=1, padx=(6, 8), pady=6, sticky="w")
            ttk.Label(tab, text=hint, foreground="#666666").grid(row=i, column=2, sticky="w")

        # ── 화면 설정 탭의 로고 항목 ──
        self.pending_logo = s.get("logo_data", "")
        self.v_logo_stat = tk.StringVar()
        self.v_pvsize = tk.StringVar(value=str(s.get("logo_preview", 220)))
        tab.columnconfigure(2, weight=1)          # 남는 폭은 오른쪽 열이 가져가 라벨-입력칸 간격이 벌어지지 않게
        lf = ttk.LabelFrame(tab, text="로고", padding=10)
        lf.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        ttk.Label(lf, text="로고 크기 (px)").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Combobox(lf, values=LOGO_CHOICES, width=7, textvariable=self.v_logo
                     ).grid(row=0, column=1, padx=8, pady=4, sticky="w")
        ttk.Label(lf, text=f"목록 {LOGO_CHOICES[0]}~{LOGO_CHOICES[-1]} / 직접 입력 {LOGO_MIN}~{LOGO_MAX}",
                  foreground="#666666").grid(row=0, column=2, sticky="w")
        ttk.Label(lf, text="로고를 크게 하면 창 높이가 자동으로 늘어납니다.",
                  foreground="#666666").grid(row=1, column=0, columnspan=3, sticky="w")
        ttk.Separator(lf, orient="horizontal").grid(row=2, column=0, columnspan=3, sticky="ew", pady=8)
        ttk.Label(lf, textvariable=self.v_logo_stat).grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Label(lf, text="미리보기 크기 (px)").grid(row=4, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(lf, values=LOGO_PV_CHOICES, width=7, textvariable=self.v_pvsize
                     ).grid(row=4, column=1, padx=8, pady=(6, 0), sticky="w")
        ttk.Label(lf, text=f"{LOGO_PV_RANGE[0]}~{LOGO_PV_RANGE[1]} (이 창의 미리보기만 바뀜)",
                  foreground="#666666").grid(row=4, column=2, pady=(6, 0), sticky="w")
        self.pvf = tk.Frame(lf, bg="white", relief="solid", bd=1)
        self.pvf.grid(row=5, column=0, columnspan=3, pady=8)
        self.pvf.grid_propagate(False)
        self.pvf.columnconfigure(0, weight=1)
        self.pvf.rowconfigure(0, weight=1)
        self.pv_logo = tk.Label(self.pvf, bg="white")
        self.pv_logo.grid(row=0, column=0)
        lb = ttk.Frame(lf)
        lb.grid(row=6, column=0, columnspan=3)
        ttk.Button(lb, text="로고 이미지 선택", command=self.choose_logo).pack(side="left")
        ttk.Button(lb, text="기본 로고로 변경", command=self.clear_logo).pack(side="left", padx=6)
        exts = ("png, jpg, jpeg, gif, bmp, webp, ico" if Image is not None
                else "png, gif  (jpg 등은 Pillow 설치 필요)")
        ttk.Label(lf, text=f"사용 가능한 파일: {exts}\n선택한 그림은 설정 파일(launcher_settings.json)에 내장되므로 원본 그림 파일을 지워도 됩니다.\n"
                           "정사각형이 아니면 투명 여백을 넣어 가운데 맞춥니다. 저장을 눌러야 적용됩니다.",
                  foreground="#666666", justify="left").grid(row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.v_pvsize.trace_add("write", lambda *_: self.refresh_logo_tab())
        self.refresh_logo_tab()

        # ── 글꼴 탭 ──
        self.v_font = tk.StringVar(value=s["font"])
        self.v_fsize = tk.StringVar(value=str(s["font_size"]))
        self.v_tfont = tk.StringVar(value=s["title_font"])
        self.v_tsize = tk.StringVar(value=str(s["title_size"]))
        self.v_tsize2 = tk.StringVar(value=str(s["title_size2"]))
        self.v_tbold = tk.BooleanVar(value=s["title_bold"])
        self.v_tcolor = tk.StringVar(value=s["title_color"])
        self.v_tcolor2 = tk.StringVar(value=s["title_color2"])
        self.v_bcolor = tk.StringVar(value=s["body_color"])
        self.v_ccolor = tk.StringVar(value=s["caption_color"])
        self.v_tstat = tk.StringVar()
        self.v_bstat = tk.StringVar()

        self.v_dirs = tk.StringVar()
        ttk.Label(ftab, textvariable=self.v_dirs, wraplength=540, justify="left"
                  ).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(ftab, text="글꼴을 찾는 순서: ① 글꼴 폴더 → ② Windows에 설치된 글꼴 → ③ 기본 글꼴",
                  foreground="#666666").grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 8))

        ttk.Label(ftab, text="[제목] " + " / ".join(TITLE_LINES)).grid(row=2, column=0, columnspan=4, sticky="w")
        ttk.Label(ftab, text="글꼴").grid(row=3, column=0, sticky="w", pady=4)
        self.cb_tfont = ttk.Combobox(ftab, width=30, textvariable=self.v_tfont)
        self.cb_tfont.grid(row=3, column=1, columnspan=3, padx=10, pady=4, sticky="w")
        ttk.Label(ftab, textvariable=self.v_tstat, foreground="#666666"
                  ).grid(row=4, column=1, columnspan=3, padx=10, sticky="w")
        ttk.Checkbutton(ftab, text="제목 굵게", variable=self.v_tbold, command=self.update_preview
                        ).grid(row=5, column=0, columnspan=4, sticky="w", pady=4)

        ttk.Separator(ftab, orient="horizontal").grid(row=6, column=0, columnspan=4, sticky="ew", pady=8)
        ttk.Label(ftab, text="[본문] 버튼 · 상태 · 설정 창").grid(row=7, column=0, columnspan=4, sticky="w")
        ttk.Label(ftab, text="글꼴").grid(row=8, column=0, sticky="w", pady=4)
        self.cb_font = ttk.Combobox(ftab, width=30, textvariable=self.v_font)
        self.cb_font.grid(row=8, column=1, columnspan=3, padx=10, pady=4, sticky="w")
        ttk.Label(ftab, textvariable=self.v_bstat, foreground="#666666"
                  ).grid(row=9, column=1, columnspan=3, padx=10, sticky="w")
        self.pending_folder = s.get("font_folder", "")
        fb = ttk.Frame(ftab)
        fb.grid(row=11, column=0, columnspan=4, pady=(10, 2), sticky="w")
        ttk.Button(fb, text="글꼴 폴더 지정...", command=self.choose_folder).pack(side="left")
        ttk.Button(fb, text="지정 해제", command=self.clear_folder).pack(side="left", padx=6)
        ttk.Button(fb, text="글꼴 파일 추가 (복사)...", command=self.add_font_file).pack(side="left")

        self.pv_title_font = tkfont.Font(family=app.f_title.actual("family"), size=s["title_size"],
                                         weight="bold" if s["title_bold"] else "normal")
        self.pv_title_font2 = tkfont.Font(family=app.f_title.actual("family"), size=s["title_size2"],
                                          weight="bold" if s["title_bold"] else "normal")
        self.pv_body_font = tkfont.Font(family=app.f_base.actual("family"), size=s["font_size"])
        cf = ttk.Frame(ftab)
        cf.grid(row=12, column=0, columnspan=4, pady=(8, 0), sticky="w")
        ttk.Label(cf, text="글자 색 / 크기").grid(row=0, column=0, sticky="w")
        ttk.Label(cf, text=f"제목 1줄 ({TITLE_LINES[0]})").grid(row=0, column=1, padx=(10, 6), sticky="w")
        self.btn_tcolor = tk.Button(cf, width=9, command=lambda: self.pick_color("title"))
        self.btn_tcolor.grid(row=0, column=2, pady=2)
        ttk.Label(cf, text=f"제목 2줄 ({TITLE_LINES[1]})").grid(row=1, column=1, padx=(10, 6), sticky="w")
        self.btn_tcolor2 = tk.Button(cf, width=9, command=lambda: self.pick_color("title2"))
        self.btn_tcolor2.grid(row=1, column=2, pady=2)
        ttk.Label(cf, text="본문 (버튼·상태)").grid(row=2, column=1, padx=(10, 6), sticky="w")
        self.btn_bcolor = tk.Button(cf, width=9, command=lambda: self.pick_color("body"))
        self.btn_bcolor.grid(row=2, column=2, pady=2)
        for r_, var_, rng_ in ((0, self.v_tsize, TITLE_SIZE_RANGE), (1, self.v_tsize2, TITLE_SIZE_RANGE),
                               (2, self.v_fsize, FONT_SIZE_RANGE)):
            sz = ttk.Frame(cf)
            sz.grid(row=r_, column=3, padx=(14, 0), sticky="w")
            ttk.Label(sz, text="크기").pack(side="left")
            ttk.Spinbox(sz, from_=rng_[0], to=rng_[1], width=5, textvariable=var_).pack(side="left", padx=4)
            ttk.Label(sz, text=f"pt ({rng_[0]}~{rng_[1]})", foreground="#666666").pack(side="left")
        ttk.Label(cf, text="창 제목 표시줄").grid(row=3, column=1, padx=(10, 6), sticky="w")
        self.btn_ccolor = tk.Button(cf, width=9, command=lambda: self.pick_color("caption"))
        self.btn_ccolor.grid(row=3, column=2, pady=2)
        self.pv_title = tk.Frame(ftab, bg="white", relief="solid", bd=1)
        self.pv_title.grid(row=13, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        self.pv_title_labels = []
        for i, line in enumerate(TITLE_LINES):
            lb = tk.Label(self.pv_title, text=line, font=self.pv_title_font2 if i else self.pv_title_font,
                          fg=s["title_color2" if i else "title_color"], bg="white")
            lb.pack(pady=(TITLE_GAP_Y if i else 6, 6 if i else 0))
            self.pv_title_labels.append(lb)
        self.pv_body = tk.Label(ftab, text="차량운행일지 작성 / CCTV촬영 일괄처리  가나다 ABC 123",
                                font=self.pv_body_font, bg="white", fg=s["body_color"], relief="solid", bd=1, pady=6)
        self.pv_body.grid(row=14, column=0, columnspan=4, sticky="ew", pady=(4, 0))

        for cb in (self.cb_tfont, self.cb_font):
            cb.bind("<<ComboboxSelected>>", self.update_preview)
            cb.bind("<KeyRelease>", self.update_preview)
        self.v_fsize.trace_add("write", self.update_preview)
        self.v_tsize.trace_add("write", self.update_preview)
        self.v_tsize2.trace_add("write", self.update_preview)
        self.refresh_font_list()
        self.update_preview()

        btns = ttk.Frame(self, padding=(12, 0, 12, 12))
        btns.pack(fill="x")
        ttk.Button(btns, text="기본값", command=self.reset).pack(side="left")
        ttk.Button(btns, text="취소", command=self.cancel).pack(side="right")
        ttk.Button(btns, text="저장", command=self.save).pack(side="right", padx=6)

        self.bind("<Escape>", lambda e: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.update_idletasks()
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_width()) // 2
        y = app.winfo_rooty() + (app.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        # 열었을 때나 탭을 바꿀 때는 입력칸에 커서가 없게 하고, 입력칸을 직접 클릭했을 때만 편집 상태가 된다.
        nb.bind("<<NotebookTabChanged>>", lambda e: self.focus_set())
        self.bind("<Button-1>", self._click_focus, add="+")
        self.after_idle(self.focus_set)

    INPUT_CLASSES = ("TEntry", "TSpinbox", "TCombobox", "Entry", "Spinbox", "Text")

    def _click_focus(self, event):
        """입력칸이 아닌 곳(빈 바탕, 라벨, 버튼 등)을 클릭하면 커서를 없앤다."""
        try:
            if event.widget.winfo_class() not in self.INPUT_CLASSES:
                self.focus_set()
        except tk.TclError:
            pass

    # ── 글꼴 탭 동작 ──
    def refresh_font_list(self):
        names = self.app.all_font_names()
        self.cb_tfont.config(values=names)
        self.cb_font.config(values=names)
        labels = self.app.font_dir_labels
        rule = "설정한 글꼴 폴더: " + ", ".join(([self.pending_folder] if self.pending_folder else []) + FONT_FOLDERS)
        rule += "  (launcher 위치에서 위쪽 폴더로 올라가며 찾음)"
        if labels:
            state = f"찾은 글꼴 폴더: {', '.join(labels)}  (글꼴 {len(self.app.folder_names)}개)"
        else:
            state = "찾은 글꼴 폴더: 없음 → '글꼴 폴더 지정'으로 글꼴이 있는 폴더를 고르세요 (그 전까지는 설치된 글꼴/기본 글꼴 사용)"
        self.v_dirs.set(f"{rule}\n{state}")

    def choose_folder(self):
        start = self.app.font_dirs[0] if self.app.font_dirs else BASE_DIR
        path = filedialog.askdirectory(parent=self, title="글꼴이 들어 있는 폴더 선택", initialdir=start)
        if not path:
            return
        self.pending_folder = folder_setting_value(path)
        self.app.reindex_fonts(user_folder=self.pending_folder)   # 저장 전에도 목록에 바로 보이게
        self.refresh_font_list()
        self.update_preview()
        files = []
        try:
            files = [f for f in sorted(os.listdir(path), key=str.lower)
                     if f.lower().endswith(FONT_EXTS) and os.path.isfile(os.path.join(path, f))]
        except OSError as e:
            messagebox.showerror("글꼴 폴더 지정", f"폴더를 읽지 못했습니다.\n{e}", parent=self)
            return
        if files:
            names = []
            for f in files:
                nm = display_name(read_font_names(os.path.join(path, f)) or [os.path.splitext(f)[0]])
                if nm not in names:
                    names.append(nm)
            dup = f"\n(같은 이름의 글꼴 파일이 있어 {len(files)}개 중 {len(names)}종으로 표시됩니다)" if len(names) < len(files) else ""
            messagebox.showinfo("글꼴 폴더 지정",
                                f"글꼴 파일 {len(files)}개를 찾았습니다.{dup}\n"
                                f"글꼴: {', '.join(names[:8])}\n\n"
                                f"저장 시 '{self.pending_folder}'로 기억합니다.\n"
                                "제목·본문 글꼴 칸의 목록에서 쓸 글꼴을 고르세요.", parent=self)
        else:
            messagebox.showwarning("글꼴 폴더 지정",
                                   "이 폴더 바로 아래에서 글꼴 파일(.ttf .otf .ttc)을 찾지 못했습니다.\n"
                                   "하위 폴더는 검색하지 않으니 글꼴이 바로 들어 있는 폴더를 고르세요.", parent=self)

    def clear_folder(self):
        self.pending_folder = ""
        self.app.reindex_fonts(user_folder="")
        self.refresh_font_list()
        self.update_preview()

    def cancel(self):
        self.app.reindex_fonts()                    # 저장 안 한 폴더 지정은 되돌린다
        self.destroy()

    def preview_size(self):
        try:
            return max(LOGO_PV_RANGE[0], min(LOGO_PV_RANGE[1], int(self.v_pvsize.get())))
        except ValueError:
            return None

    def refresh_logo_tab(self):
        box = self.preview_size()
        if box is None:                               # 입력 중(숫자 아님)에는 그대로 둔다
            return
        self.pvf.config(width=box + 10, height=box + 10)
        data = self.pending_logo
        try:
            if data:
                raw = base64.b64decode(data)
                if Image is not None:
                    im = Image.open(io.BytesIO(raw)).convert("RGBA").resize((box, box), Image.LANCZOS)
                    self.pv_logo_img = ImageTk.PhotoImage(im)
                else:
                    self.pv_logo_img = self.fit_photo(tk.PhotoImage(data=data), box)
            else:
                if Image is not None:
                    im = Image.open(io.BytesIO(base64.b64decode(LOGO_MASTER_B64))).convert("RGBA")
                    self.pv_logo_img = ImageTk.PhotoImage(im.resize((box, box), Image.LANCZOS))
                else:
                    self.pv_logo_img = self.fit_photo(tk.PhotoImage(data=LOGO_MASTER_B64), box)
            self.pv_logo.config(image=self.pv_logo_img)
            self.v_logo_stat.set("현재 로고: 사용자 지정 그림 (설정 파일에 내장)" if data else "현재 로고: 기본 로고 (프로그램에 내장)")
        except Exception:
            self.pending_logo = ""
            self.pv_logo.config(image="")
            self.v_logo_stat.set("저장된 로고를 읽지 못해 기본 로고를 사용합니다.")

    @staticmethod
    def fit_photo(img, box):
        """Pillow 없이 PhotoImage 를 대략 box 크기로 맞춘다."""
        r = Fraction(box, max(img.width(), img.height())).limit_denominator(12)
        return img if r == 1 else img.zoom(r.numerator).subsample(r.denominator)

    def choose_logo(self):
        types = ([("그림 파일", "*.png *.jpg *.jpeg *.gif *.bmp *.webp *.ico"), ("모든 파일", "*.*")]
                 if Image is not None else [("PNG/GIF 그림", "*.png *.gif"), ("모든 파일", "*.*")])
        path = filedialog.askopenfilename(parent=self, title="로고 그림 선택", filetypes=types)
        if not path:
            return
        try:
            data = make_logo_data(path)
        except Exception as e:
            messagebox.showerror("로고 변경", f"그림을 불러오지 못했습니다.\n\n{e}", parent=self)
            return
        self.pending_logo = data
        self.refresh_logo_tab()

    def clear_logo(self):
        self.pending_logo = ""
        self.refresh_logo_tab()

    def pick_color(self, kind):
        var, name = {"title": (self.v_tcolor, "제목 1줄"), "title2": (self.v_tcolor2, "제목 2줄"),
                     "body": (self.v_bcolor, "본문"), "caption": (self.v_ccolor, "창 제목 표시줄")}[kind]
        res = colorchooser.askcolor(color=var.get(), parent=self, title=f"{name} 글자 색")
        if res and res[1]:
            var.set(res[1].lower())
            self.update_preview()

    def update_preview(self, *_):
        for btn, var in ((self.btn_tcolor, self.v_tcolor), (self.btn_tcolor2, self.v_tcolor2),
                         (self.btn_bcolor, self.v_bcolor), (self.btn_ccolor, self.v_ccolor)):
            btn.config(text=var.get(), bg=var.get(), activebackground=var.get(), fg=swatch_fg(var.get()))
        for lb, var in zip(self.pv_title_labels, (self.v_tcolor, self.v_tcolor2)):
            lb.config(fg=var.get())
        self.pv_body.config(fg=self.v_bcolor.get())
        for var, stat, pv, size_var, rng in (
                (self.v_tfont, self.v_tstat, self.pv_title_font, self.v_tsize, TITLE_SIZE_RANGE),
                (self.v_font, self.v_bstat, self.pv_body_font, self.v_fsize, FONT_SIZE_RANGE)):
            name = var.get().strip()
            if not name:
                continue
            fam, src = self.app.ensure_family(name)
            stat.set(f"→ {src}: {fam}" if src != "기본 글꼴" else f"→ 찾을 수 없어 기본 글꼴({fam}) 사용")
            try:
                size = int(size_var.get())
            except ValueError:
                continue
            if rng[0] <= size <= rng[1]:
                extra = {"weight": "bold" if self.v_tbold.get() else "normal"} if pv is self.pv_title_font else {}
                pv.configure(family=fam, size=size, **extra)
        try:
            size2 = int(self.v_tsize2.get())
        except ValueError:
            size2 = None
        if size2 is not None and TITLE_SIZE_RANGE[0] <= size2 <= TITLE_SIZE_RANGE[1]:
            self.pv_title_font2.configure(family=self.pv_title_font.actual("family"), size=size2,
                                          weight="bold" if self.v_tbold.get() else "normal")

    def add_font_file(self):
        path = filedialog.askopenfilename(
            parent=self, title="글꼴 파일 선택",
            filetypes=[("글꼴 파일", "*.ttf *.otf *.ttc"), ("모든 파일", "*.*")])
        if not path:
            return
        err = None
        dest = self.app.copy_font_to_folder(path)
        if isinstance(dest, Exception):
            messagebox.showerror("글꼴 추가 실패", f"글꼴 폴더로 복사하지 못했습니다.\n\n{path}\n{dest}", parent=self)
            return
        names = read_font_names(dest)
        self.refresh_font_list()
        if not names:
            messagebox.showinfo("안내", f"복사했지만 파일에서 글꼴 이름을 읽지 못했습니다.\n"
                                        f"{os.path.join(self.app.font_dir_label(dest), os.path.basename(dest))}", parent=self)
            return
        name = display_name(names)
        self.v_font.set(name)
        self.v_tfont.set(name)
        self.update_preview()
        where = os.path.join(self.app.font_dir_label(dest), os.path.basename(dest))
        messagebox.showinfo("글꼴 추가", f"글꼴 폴더에 복사했습니다.\n{where}\n\n글꼴 이름: {name}\n"
                                         "(본문·제목 칸에 모두 넣었습니다. 각각 다시 고를 수 있습니다.)", parent=self)

    def reset(self):
        self.v_w.set(str(DEFAULT_SETTINGS["win_w"]))
        self.v_h.set(str(DEFAULT_SETTINGS["win_h"]))
        self.v_logo.set(str(DEFAULT_SETTINGS["logo"]))
        self.v_font.set(DEFAULT_SETTINGS["font"])
        self.v_fsize.set(str(DEFAULT_SETTINGS["font_size"]))
        self.v_tfont.set(DEFAULT_SETTINGS["title_font"])
        self.v_tsize.set(str(DEFAULT_SETTINGS["title_size"]))
        self.v_tsize2.set(str(DEFAULT_SETTINGS["title_size2"]))
        self.v_tbold.set(DEFAULT_SETTINGS["title_bold"])
        self.v_tcolor.set(DEFAULT_SETTINGS["title_color"])
        self.v_tcolor2.set(DEFAULT_SETTINGS["title_color2"])
        self.v_bcolor.set(DEFAULT_SETTINGS["body_color"])
        self.v_ccolor.set(DEFAULT_SETTINGS["caption_color"])
        self.v_pvsize.set(str(DEFAULT_SETTINGS["logo_preview"]))
        self.clear_logo()
        self.update_preview()

    def save(self):
        try:
            w, h, logo = int(self.v_w.get()), int(self.v_h.get()), int(self.v_logo.get())
        except ValueError:
            messagebox.showerror("입력 오류", "너비, 높이, 로고 크기는 숫자로 입력하세요.", parent=self)
            return
        if not (WIN_W_RANGE[0] <= w <= WIN_W_RANGE[1] and WIN_H_RANGE[0] <= h <= WIN_H_RANGE[1]):
            messagebox.showerror("입력 오류",
                                 f"너비는 {WIN_W_RANGE[0]}~{WIN_W_RANGE[1]}, "
                                 f"높이는 {WIN_H_RANGE[0]}~{WIN_H_RANGE[1]} 범위로 입력하세요.",
                                 parent=self)
            return
        max_logo = min(LOGO_MAX, self.app.winfo_screenheight() - 220)
        if not (LOGO_MIN <= logo <= max_logo):
            messagebox.showerror("입력 오류",
                                 f"로고 크기는 {LOGO_MIN}~{max_logo} 범위로 입력하세요.\n"
                                 f"(이 화면 높이 기준 최대 {max_logo}px)", parent=self)
            return
        fam, tfam = self.v_font.get().strip(), self.v_tfont.get().strip()
        try:
            fsize, tsize, tsize2 = int(self.v_fsize.get()), int(self.v_tsize.get()), int(self.v_tsize2.get())
        except ValueError:
            fsize = tsize = tsize2 = -1
        if (not fam or not tfam or not (FONT_SIZE_RANGE[0] <= fsize <= FONT_SIZE_RANGE[1])
                or not (TITLE_SIZE_RANGE[0] <= tsize <= TITLE_SIZE_RANGE[1])
                or not (TITLE_SIZE_RANGE[0] <= tsize2 <= TITLE_SIZE_RANGE[1])):
            messagebox.showerror("입력 오류",
                                 f"글꼴 이름을 입력하고, 크기는 본문 {FONT_SIZE_RANGE[0]}~{FONT_SIZE_RANGE[1]}, "
                                 f"제목 {TITLE_SIZE_RANGE[0]}~{TITLE_SIZE_RANGE[1]}로 입력하세요.", parent=self)
            return
        self.app.settings.update({"win_w": w, "win_h": h, "logo": logo,
                                  "font": fam, "font_size": fsize,
                                  "title_font": tfam, "title_size": tsize, "title_size2": tsize2,
                                  "title_bold": bool(self.v_tbold.get()),
                                  "title_color": self.v_tcolor.get(), "title_color2": self.v_tcolor2.get(),
                                  "body_color": self.v_bcolor.get(), "caption_color": self.v_ccolor.get(),
                                  "logo_data": self.pending_logo,
                                  "logo_preview": self.preview_size() or DEFAULT_SETTINGS["logo_preview"],
                                  "font_folder": self.pending_folder})
        err = save_settings(self.app.settings)
        self.app.reindex_fonts()
        self.app.apply_fonts()
        self.app.apply_colors()
        self.app.apply_titlebar()
        self.app.apply_logo_source(self.pending_logo)
        self.app.set_logo_size(logo)
        self.app.apply_window_size(w, h)
        if err:
            messagebox.showwarning("저장 실패",
                                   f"설정은 적용했지만 파일에 저장하지 못했습니다.\n\n{SETTINGS_PATH}\n{err}",
                                   parent=self.app)
        self.destroy()


class Launcher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("통합 업무 프로그램")
        self.settings = load_settings()
        self.registered = set()                      # 이 프로그램에 등록한 글꼴 파일
        self.reindex_fonts()
        body_fam, _ = self.ensure_family(self.settings["font"])
        title_fam, _ = self.ensure_family(self.settings["title_font"])
        self.f_base = tkfont.Font(name="LauncherBase", family=body_fam, size=self.settings["font_size"])
        self.f_title = tkfont.Font(name="LauncherTitle", family=title_fam, size=self.settings["title_size"],
                                   weight="bold" if self.settings["title_bold"] else "normal")
        self.f_title2 = tkfont.Font(name="LauncherTitle2", family=title_fam, size=self.settings["title_size2"],
                                    weight="bold" if self.settings["title_bold"] else "normal")
        self.option_add("*Font", "LauncherBase")
        style = ttk.Style(self)
        style.configure(".", font="LauncherBase")    # 테마는 바꾸지 않음(기본 Windows)
        style.configure("Run.TButton", font="LauncherBase", padding=(10, 8))
        self.f_tab = tkfont.Font(name="LauncherTab", family=body_fam, weight="bold",
                                 size=self.settings["font_size"] + 2)
        style.configure("TNotebook", tabmargins=(4, 6, 4, 0))
        style.configure("TNotebook.Tab", font="LauncherTab", padding=(32, 12))   # 탭을 크고 굵게
        style.map("TNotebook.Tab",
                  foreground=[("selected", TAB_SELECTED_COLOR), ("!selected", "#555555")],
                  padding=[("selected", (36, 14))])                               # 선택된 탭은 더 크게
        self.apply_fonts()

        self.minsize(*MIN_SIZE)
        self._logo_size = self.settings["logo"]
        self.apply_window_size(self.settings["win_w"], self.settings["win_h"])

        self.load_logo_source(self.settings.get("logo_data", ""))
        self.apply_icon()
        self.title_box = tk.Frame(self)
        self.title_box.pack(pady=(20, 12))
        self.title_lbl = tk.Label(self.title_box)          # 로고 이미지
        self.title_lbl.pack(side="left", padx=(0, TITLE_GAP_X))
        title_txt = tk.Frame(self.title_box)
        title_txt.pack(side="left")
        self.title_labels = []
        for i, line in enumerate(TITLE_LINES):
            lb = tk.Label(title_txt, text=line, font="LauncherTitle2" if i else "LauncherTitle",
                          fg=self.settings["title_color2" if i else "title_color"])
            lb.pack(pady=(TITLE_GAP_Y if i else 0, 0))
            self.title_labels.append(lb)
        self.set_logo_size(self.settings["logo"])

        footer = ttk.Frame(self, padding=(24, 0, 24, 12))
        footer.pack(side="bottom", fill="x")
        ttk.Button(footer, text="설정", command=self.open_settings).pack(side="left")
        self.v_top = tk.BooleanVar(value=self.settings["topmost"])
        ttk.Checkbutton(footer, text="모든 창 맨 위에 표시", variable=self.v_top,
                        command=self.toggle_topmost).pack(side="left", padx=(12, 0))
        self.attributes("-topmost", self.v_top.get())
        ttk.Button(footer, text="프로그램 종료", command=self.destroy).pack(side="right")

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

        self.apply_colors()
        self.apply_titlebar()
        self.after(1000, self.poll)

    # ── 글꼴 ──
    def reindex_fonts(self, user_folder=None):
        """글꼴 폴더의 파일을 훑어 {글꼴 이름(소문자): (파일, 이름 후보들)} 표를 만든다.
        사용자가 지정한 폴더(설정의 font_folder)를 먼저, 그다음 FONT_FOLDERS 를 찾는다."""
        if user_folder is None:
            user_folder = self.settings.get("font_folder", "")
        folders = ([user_folder] if user_folder else []) + FONT_FOLDERS
        self.font_dirs = []
        self.font_dir_labels = []                    # 각 폴더를 찾은 설정 이름 (예: merge\font)
        for folder in folders:
            for d in resolve_dirs(folder):
                if d not in self.font_dirs:
                    self.font_dirs.append(d)
                    self.font_dir_labels.append(folder)
        self.folder_fonts = {}
        self.folder_names = []                       # 목록에 보일 이름
        for d in self.font_dirs:
            try:
                files = sorted(os.listdir(d), key=str.lower)
            except OSError:
                continue
            for fn in files:
                p = os.path.join(d, fn)
                if not (fn.lower().endswith(FONT_EXTS) and os.path.isfile(p)):
                    continue
                names = read_font_names(p) or [os.path.splitext(fn)[0]]   # 이름표를 못 읽으면 파일명 사용
                if display_name(names) not in self.folder_names:
                    self.folder_names.append(display_name(names))
                for n in names:
                    self.folder_fonts.setdefault(n.lower(), (p, names))

    def font_dir_label(self, path):
        """파일이 들어 있는 글꼴 폴더를 설정에 적은 이름(상대 경로)으로 보여 준다."""
        folder = os.path.dirname(os.path.abspath(path))
        for d, label in zip(self.font_dirs, self.font_dir_labels):
            if os.path.abspath(d) == folder:
                return label
        return "font"

    def all_font_names(self):
        fams = {f for f in tkfont.families(self) if not f.startswith("@")}
        return sorted(fams | set(self.folder_names), key=str.lower)

    def family_works(self, name):
        try:
            return tkfont.Font(self, family=name, size=10).actual("family").lower() == name.lower()
        except tk.TclError:
            return False

    def ensure_family(self, want):
        """글꼴 이름을 실제로 쓸 수 있는 이름으로 바꾼다. (이름, 출처) 를 돌려준다.
        ① 글꼴 폴더의 파일 → ② Windows 에 설치된 글꼴 → ③ 기본 글꼴"""
        key = want.strip().lower()
        entry = self.folder_fonts.get(key)
        if entry:
            path, names = entry
            if path not in self.registered and register_font_file(path):
                self.registered.add(path)
            if path in self.registered:
                for n in [want.strip()] + names:
                    if self.family_works(n):
                        return n, "글꼴 폴더"
        installed = {f.lower(): f for f in tkfont.families(self)}
        if key in installed:
            return installed[key], "설치된 글꼴"
        if DEFAULT_FONT_FAMILY.lower() in installed:
            return installed[DEFAULT_FONT_FAMILY.lower()], "기본 글꼴"
        return tkfont.nametofont("TkDefaultFont").actual("family"), "기본 글꼴"

    def copy_font_to_folder(self, path):
        """선택한 글꼴 파일을 글꼴 폴더로 복사한다. 성공하면 새 경로, 실패하면 예외 객체."""
        try:
            if self.font_dirs:
                target = self.font_dirs[0]
            else:
                target = os.path.join(BASE_DIR, "font")
                os.makedirs(target, exist_ok=True)
            dest = os.path.join(target, os.path.basename(path))
            if os.path.abspath(dest) != os.path.abspath(path):
                shutil.copy2(path, dest)
            self.reindex_fonts()
            return dest
        except Exception as e:
            return e

    def toggle_topmost(self):
        on = bool(self.v_top.get())
        self.attributes("-topmost", on)
        self.settings["topmost"] = on
        save_settings(self.settings)

    def apply_titlebar(self):
        set_titlebar_color(self, self.settings["caption_color"])

    def apply_colors(self):
        s = self.settings
        for i, lb in enumerate(self.title_labels):
            lb.config(fg=s["title_color2" if i else "title_color"])
        style = ttk.Style(self)
        style.configure(".", foreground=s["body_color"])
        style.configure("Run.TButton", foreground=s["body_color"])
        style.map("TNotebook.Tab", foreground=[("selected", TAB_SELECTED_COLOR), ("!selected", "#555555")])

    def apply_fonts(self):
        s = self.settings
        fam, _ = self.ensure_family(s["font"])
        title_fam, _ = self.ensure_family(s["title_font"])
        self.f_base.configure(family=fam, size=s["font_size"])
        self.f_tab.configure(family=fam, size=s["font_size"] + 2)
        self.f_title.configure(family=title_fam, size=s["title_size"],
                               weight="bold" if s["title_bold"] else "normal")
        self.f_title2.configure(family=title_fam, size=s["title_size2"],
                                weight="bold" if s["title_bold"] else "normal")
        for nm in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
            try:
                tkfont.nametofont(nm).configure(family=fam, size=s["font_size"])
            except tk.TclError:
                pass

    # ── 로고 / 화면 ──
    def load_logo_source(self, b64):
        """로고 원본을 읽는다. 사용자 로고(설정 파일에 내장)가 없거나 깨졌으면 내장 로고를 쓴다."""
        for cand in ([b64] if b64 else []) + [LOGO_MASTER_B64]:
            try:
                master = tk.PhotoImage(data=cand)
                pil = (Image.open(io.BytesIO(base64.b64decode(cand))).convert("RGBA")
                       if Image is not None else None)
            except Exception:
                continue
            self.logo_master, self.logo_pil = master, pil
            self.logo_custom = bool(b64) and cand == b64
            return

    def apply_icon(self):
        """창 제목 표시줄(작업 표시줄) 아이콘. 사용자 로고와 관계없이 내장 캐릭터 그림을 쓴다."""
        try:
            self.icon_imgs = [tk.PhotoImage(data=TITLEBAR_ICON64_B64), tk.PhotoImage(data=TITLEBAR_ICON32_B64)]
            self.iconphoto(True, *self.icon_imgs)
        except Exception:
            pass

    def apply_logo_source(self, b64):
        self.load_logo_source(b64)
        self.apply_icon()
        self.set_logo_size(self._logo_size)

    def set_logo_size(self, size):
        if Image is not None and self.logo_pil is not None:   # Pillow가 있으면 정확한 크기로 부드럽게
            img = ImageTk.PhotoImage(self.logo_pil.resize((size, size), Image.LANCZOS))
        else:                                    # 없으면 정수 비율 근사(크기가 약간 다를 수 있음)
            r = Fraction(size, self.logo_master.width()).limit_denominator(12)
            img = self.logo_master
            if r != 1:
                img = img.zoom(r.numerator).subsample(r.denominator)
        self.logo_img = img                      # 참조 유지 필수
        self.title_lbl.config(image=img)
        self._logo_size = size

    def apply_window_size(self, w, h):
        logo = getattr(self, "_logo_size", self.settings["logo"])
        extra = (max(self.settings["font_size"] - 10, 0) * (8 + 6 * len(PROGRAMS))
                 + (max(self.settings["title_size"] - 18, 0) + max(self.settings["title_size2"] - 18, 0)) * 2
                 + TITLE_GAP_Y)
        h = max(h, min_height_for_logo(logo) + extra)
        w = max(w, min_width_for_logo(logo))
        w = min(w, self.winfo_screenwidth())
        h = min(h, self.winfo_screenheight())
        x = (self.winfo_screenwidth() - w) // 2
        y = max((self.winfo_screenheight() - h) // 2 - 20, 0)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def open_settings(self):
        SettingsDialog(self)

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
        env["PYTHONIOENCODING"] = "utf-8"      # 하위 프로그램 print의 한글/특수문자 오류 방지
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


LOGO_MASTER_B64 = (
    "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"
)
# 창 제목 표시줄/작업 표시줄 아이콘 (캐릭터 그림, PNG base64)
TITLEBAR_ICON64_B64 = (
    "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"
)
TITLEBAR_ICON32_B64 = (
    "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"
)


if __name__ == "__main__":
    Launcher().mainloop()
