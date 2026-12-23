"""Bộ quét các thư mục/tệp tạm có thể xóa để lấy lại dung lượng (macOS).

Chỉ dùng thư viện chuẩn của Python. Mọi mục được liệt kê đều là thứ mà ứng dụng
liên quan có thể tự tạo lại (cache, output build, gói phụ thuộc đã tải...).
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, asdict

HOME = os.path.realpath(os.path.expanduser("~"))
DATA_VOLUME = "/System/Volumes/Data" if os.path.isdir("/System/Volumes/Data") else "/"
MIN_SIZE = 1024 * 1024  # bỏ qua mục < 1 MB
MAX_DEPTH = 8

SAFE = "safe"        # xóa thoải mái, tự tạo lại
CAUTION = "caution"  # tạo lại được nhưng tốn công/tải lại lâu, hoặc cần xem trước

CAT_CACHE = "Cache ứng dụng (~/Library/Caches)"
CAT_XCODE = "Xcode & iOS Simulator"
CAT_ANDROID = "Android & Gradle"
CAT_PKG = "Cache trình quản lý gói (npm, Maven, CocoaPods…)"
CAT_ELECTRON = "Cache của ứng dụng Electron/Chromium"
CAT_AI = "Công cụ AI (Claude, Codex, Cursor, Gemini…)"
CAT_LOG = "Log"
CAT_TRASH = "Thùng rác"
CAT_NODE = "Dự án: node_modules"
CAT_BUILD = "Dự án: output build"
CAT_PROJ_OTHER = "Dự án: Pods, venv, cache công cụ"


@dataclass
class Item:
    id: str
    path: str
    category: str
    label: str
    level: str
    regen: str
    mode: str = "tree"      # tree: xóa cả thư mục | contents: chỉ xóa nội dung | runtime: xóa qua simctl
    size: int = -1          # byte; -1 = chưa đo
    mtime: float = 0.0
    ref: str = ""           # mode "runtime": mã định danh của runtime để xóa qua simctl
    within: str = ""        # ID của mục cha chứa mục này (vd cache nằm trong 1 simulator) — tránh cộng trùng
    note: str = ""


def _h(p: str) -> str:
    return hashlib.sha256(p.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def _home(*parts: str) -> str:
    return os.path.join(HOME, *parts)


def _listdir(path: str) -> list[os.DirEntry]:
    try:
        with os.scandir(path) as it:
            return [e for e in it]
    except OSError:
        return []


def _is_real_dir(e: os.DirEntry) -> bool:
    try:
        return e.is_dir(follow_symlinks=False)
    except OSError:
        return False


# ---------------------------------------------------------------------------
# 1) Vị trí cố định đã biết
#    (đường dẫn, kiểu, nhóm, mức, cách tạo lại, nhãn, ghi chú)
#    kiểu: self = cả thư mục là 1 mục | children = mỗi mục con là 1 mục
#          contents = 1 mục, khi xóa chỉ xóa nội dung
# ---------------------------------------------------------------------------
KNOWN = [
    (_home("Library/Caches"), "children", CAT_CACHE, SAFE,
     "Ứng dụng tự tạo lại khi chạy", "", "Nên thoát ứng dụng tương ứng trước khi xóa"),

    (_home("Library/Developer/Xcode/DerivedData"), "children", CAT_XCODE, SAFE,
     "Xcode build lại dự án", "DerivedData", ""),
    (_home("Library/Developer/Xcode/iOS DeviceSupport"), "children", CAT_XCODE, SAFE,
     "Xcode tải lại khi cắm thiết bị", "iOS DeviceSupport", ""),
    (_home("Library/Developer/Xcode/watchOS DeviceSupport"), "children", CAT_XCODE, SAFE,
     "Xcode tải lại khi cắm thiết bị", "watchOS DeviceSupport", ""),
    (_home("Library/Developer/Xcode/UserData/Previews"), "self", CAT_XCODE, SAFE,
     "Xcode tạo lại khi mở SwiftUI Preview", "SwiftUI Previews", ""),
    (_home("Library/Developer/Xcode/UserData/IB Support"), "self", CAT_XCODE, SAFE,
     "Xcode tạo lại khi mở Interface Builder", "IB Support", ""),
    (_home("Library/Developer/Xcode/DocumentationCache"), "self", CAT_XCODE, SAFE,
     "Xcode tạo lại", "DocumentationCache", ""),
    (_home("Library/Developer/Xcode/Archives"), "children", CAT_XCODE, CAUTION,
     "Phải Archive lại; dSYM của bản đã phát hành sẽ mất", "Archives",
     "Giữ lại archive của bản đang chạy trên Store nếu cần symbolicate crash"),
    (_home("Library/Developer/CoreSimulator/Caches"), "self", CAT_XCODE, SAFE,
     "Simulator tạo lại", "CoreSimulator Caches", ""),
    (_home("Library/Developer/XCTestDevices"), "children", CAT_XCODE, SAFE,
     "Xcode tạo lại khi chạy test", "XCTestDevices", ""),
    (_home("Library/Developer/DVTDownloads"), "self", CAT_XCODE, SAFE,
     "Xcode tải lại khi cần", "DVTDownloads", ""),

    (_home(".gradle/caches"), "children", CAT_ANDROID, SAFE,
     "Gradle tải/tạo lại ở lần build sau", "Gradle caches", ""),
    (_home(".gradle/wrapper/dists"), "children", CAT_ANDROID, SAFE,
     "Gradle wrapper tải lại bản phân phối", "Gradle wrapper", ""),
    (_home(".gradle/daemon"), "self", CAT_ANDROID, SAFE,
     "Gradle tạo lại", "Gradle daemon logs", ""),
    (_home(".android/cache"), "self", CAT_ANDROID, SAFE,
     "Android SDK tạo lại", "Android cache", ""),
    (_home(".android/avd"), "children", CAT_ANDROID, CAUTION,
     "Tạo lại emulator trong Device Manager", "Android Emulator",
     "Dữ liệu trong emulator sẽ mất"),
    (_home("Library/Android/sdk/system-images"), "children", CAT_ANDROID, CAUTION,
     "Tải lại qua SDK Manager", "Android system image", ""),

    (_home(".npm/_cacache"), "self", CAT_PKG, SAFE, "npm tải lại khi install", "npm cache", ""),
    (_home(".npm/_npx"), "self", CAT_PKG, SAFE, "npx tải lại khi chạy", "npx cache", ""),
    (_home(".yarn/berry/cache"), "self", CAT_PKG, SAFE, "yarn tải lại", "Yarn Berry cache", ""),
    (_home(".pnpm-store"), "self", CAT_PKG, SAFE, "pnpm tải lại", "pnpm store", ""),
    (_home("Library/pnpm/store"), "self", CAT_PKG, SAFE, "pnpm tải lại", "pnpm store", ""),
    (_home(".bun/install/cache"), "self", CAT_PKG, SAFE, "bun tải lại", "Bun cache", ""),
    (_home(".m2/repository"), "self", CAT_PKG, SAFE, "Maven tải lại khi build", "Maven repository",
     "Artifact từ Nexus nội bộ cần kết nối mạng nội bộ để tải lại"),
    (_home(".cocoapods/repos"), "children", CAT_PKG, SAFE, "pod repo update / pod install",
     "CocoaPods spec repo", ""),
    (_home(".pub-cache"), "self", CAT_PKG, SAFE, "flutter pub get", "Dart/Flutter pub cache",
     "Các gói 'dart pub global activate' phải cài lại"),
    (_home(".cargo/registry"), "self", CAT_PKG, SAFE, "cargo tải lại", "Cargo registry", ""),
    (_home("go/pkg/mod"), "self", CAT_PKG, SAFE, "go mod download", "Go module cache", ""),
    (_home(".nvm/.cache"), "self", CAT_PKG, SAFE, "nvm tải lại khi cài Node", "nvm cache", ""),
    (_home(".cache"), "children", CAT_PKG, SAFE, "Công cụ tương ứng tạo lại", "~/.cache", ""),

    # --- Công cụ AI. Chỉ liệt kê cache/bản tải về; KHÔNG đụng tới lịch sử hội thoại, bộ nhớ
    #     (memory), cấu hình hay thông tin đăng nhập (~/.claude/projects, ~/.codex/sessions…).
    (_home("Library/Application Support/Claude/vm_bundles"), "children", CAT_AI, CAUTION,
     "Claude tải lại máy ảo (hơn 10 GB) khi dùng lại Cowork/phiên cục bộ", "Claude desktop — máy ảo",
     "Thoát Claude trước khi xóa"),
    (_home("Library/Application Support/Claude/claude-code"), "children", CAT_AI, CAUTION,
     "Claude desktop tải lại bản Claude Code khi khởi động", "Claude desktop — bản Claude Code",
     "Thoát Claude trước khi xóa"),
    (_home("Library/Application Support/Claude/claude-code-vm"), "children", CAT_AI, CAUTION,
     "Claude desktop tải lại khi khởi động", "Claude desktop — Claude Code cho máy ảo",
     "Thoát Claude trước khi xóa"),
    (_home(".claude/plugins/cache"), "self", CAT_AI, CAUTION,
     "Claude Code tải lại plugin từ marketplace", "Claude Code — cache plugin",
     "Có thể phải cài/đồng bộ lại plugin"),
    (_home(".claude/file-history"), "self", CAT_AI, CAUTION,
     "Không tạo lại được", "Claude Code — lịch sử tệp (rewind)",
     "Mất khả năng hoàn tác tệp về các mốc của phiên cũ"),
    (_home(".claude/shell-snapshots"), "self", CAT_AI, SAFE,
     "Claude Code tạo lại mỗi phiên", "Claude Code — shell snapshots", ""),
    (_home(".claude/cache"), "self", CAT_AI, SAFE, "Claude Code tạo lại", "Claude Code — cache", ""),
    (_home(".claude/debug"), "self", CAT_AI, SAFE, "Claude Code ghi log mới", "Claude Code — debug log", ""),
    (_home(".codex/cache"), "self", CAT_AI, SAFE, "Codex tải lại", "Codex — cache", ""),
    (_home(".codex/.tmp"), "self", CAT_AI, SAFE, "Codex tạo lại", "Codex — tệp tạm", "Nên thoát Codex trước"),
    (_home(".codex/tmp"), "self", CAT_AI, SAFE, "Codex tạo lại", "Codex — tệp tạm", "Nên thoát Codex trước"),
    (_home(".codex/shell_snapshots"), "self", CAT_AI, SAFE, "Codex tạo lại mỗi phiên",
     "Codex — shell snapshots", ""),
    (_home(".codex/packages"), "children", CAT_AI, CAUTION,
     "Codex tải lại khi khởi động/cập nhật", "Codex — gói runtime", "Thoát Codex trước khi xóa"),
    (_home(".gemini/tmp"), "children", CAT_AI, CAUTION,
     "Không tạo lại được", "Gemini CLI — dữ liệu tạm theo dự án",
     "Chứa lịch sử chat và checkpoint của Gemini CLI cho dự án này"),
    (_home(".ollama/models"), "self", CAT_AI, CAUTION, "ollama pull lại model", "Ollama — model",
     "Tải lại có thể rất lâu"),
    (_home(".lmstudio/models"), "children", CAT_AI, CAUTION, "Tải lại model trong LM Studio",
     "LM Studio — model", "Tải lại có thể rất lâu"),

    (_home("Library/Logs"), "children", CAT_LOG, SAFE, "Ứng dụng ghi log mới", "Log", ""),
    (_home(".Trash"), "contents", CAT_TRASH, CAUTION,
     "Không khôi phục được sau khi dọn", "Thùng rác", "Tương đương Empty Trash"),
]

KNOWN_SELF_PATHS = {k[0] for k in KNOWN if k[1] == "self"}

ELECTRON_SUBDIRS = ["Cache", "Code Cache", "GPUCache", "CachedData", "CachedExtensionVSIXs",
                    "Service Worker/CacheStorage", "Service Worker/ScriptCache",
                    "GraphiteDawnCache", "DawnGraphiteCache", "DawnWebGPUCache", "Crashpad"]

# Cache nằm ở vị trí chung (~/Library/Caches, ~/.cache, Application Support) nhưng thuộc về
# công cụ AI thì được gom vào nhóm CAT_AI cho dễ chọn.
AI_NAME = re.compile(r"claude|anthropic|openai|codex|chatgpt|copilot|gemini|antigravity|windsurf|codeium"
                     r"|ollama|lmstudio|lm-studio|huggingface|^cursor|todesktop", re.I)
AI_SHARED_PARENTS = (_home("Library/Caches"), _home(".cache"))

# ---------------------------------------------------------------------------
# 2) Thư mục sinh ra trong các dự án code
#    tên -> (nhóm, nhãn, cách tạo lại, marker cần có ở thư mục cha, mơ hồ?)
#    "mơ hồ" = tên phổ biến (build, dist...) -> kiểm tra thêm bằng .gitignore
# ---------------------------------------------------------------------------
GRADLE = ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts")
PROJECT_RULES = {
    "node_modules": (CAT_NODE, "node_modules", "npm install / yarn / pnpm install", None, False),
    "Pods": (CAT_PROJ_OTHER, "CocoaPods Pods", "pod install", ("Podfile",), False),
    ".venv": (CAT_PROJ_OTHER, "Python venv", "python -m venv + pip install", ("@pyvenv",), False),
    "venv": (CAT_PROJ_OTHER, "Python venv", "python -m venv + pip install", ("@pyvenv",), False),
    ".gradle": (CAT_PROJ_OTHER, "Gradle cache của dự án", "Gradle tạo lại khi build", GRADLE, False),
    ".dart_tool": (CAT_PROJ_OTHER, "Dart tool cache", "flutter pub get", ("pubspec.yaml",), False),
    ".cxx": (CAT_BUILD, "Android NDK build", "Gradle build lại", None, False),
    ".next": (CAT_BUILD, "Next.js build", "next build / next dev", ("package.json",), False),
    ".nuxt": (CAT_BUILD, "Nuxt build", "nuxt build / nuxt dev", ("package.json",), False),
    ".turbo": (CAT_PROJ_OTHER, "Turborepo cache", "turbo tạo lại", None, False),
    ".parcel-cache": (CAT_PROJ_OTHER, "Parcel cache", "parcel tạo lại", None, False),
    ".angular": (CAT_PROJ_OTHER, "Angular cache", "ng build tạo lại", ("package.json",), False),
    ".build": (CAT_BUILD, "SwiftPM build", "swift build", ("Package.swift",), False),
    "DerivedData": (CAT_BUILD, "Xcode DerivedData trong dự án", "Xcode build lại", None, False),
    "build": (CAT_BUILD, "Thư mục build", "Build lại dự án",
              GRADLE + ("pubspec.yaml", "CMakeLists.txt", "package.json", "Podfile", "@xcodeproj"), True),
    "dist": (CAT_BUILD, "Thư mục dist", "Build lại dự án", ("package.json", "pyproject.toml", "setup.py"), True),
    "target": (CAT_BUILD, "Maven/Cargo target", "mvn package / cargo build", ("pom.xml", "Cargo.toml"), True),
    "bin": (CAT_BUILD, ".NET bin", "dotnet build", ("@csproj",), True),
    "obj": (CAT_BUILD, ".NET obj", "dotnet build", ("@csproj",), True),
}

# Không đi vào các thư mục này khi dò dự án
SKIP_TOP = {"Library", "Applications", "Pictures", "Music", "Movies", "Public",
            "Google Drive", "Calibre Library"}
SKIP_SUFFIX = (".app", ".framework", ".xcodeproj", ".xcworkspace", ".photoslibrary",
               ".bundle", ".xcassets", ".lproj")


def _has_marker(parent: str, names: set[str], markers) -> bool:
    if markers is None:
        return True
    for m in markers:
        if m == "@xcodeproj":
            if any(n.endswith(".xcodeproj") for n in names):
                return True
        elif m == "@csproj":
            if any(n.endswith((".csproj", ".fsproj", ".vbproj")) for n in names):
                return True
        elif m == "@pyvenv":
            return True  # kiểm tra pyvenv.cfg bên trong, xem _match
        elif m in names:
            return True
    return False


def _git_ignored(parent: str, name: str):
    """True: bị .gitignore | False: trong repo nhưng không ignore | None: không phải repo git."""
    try:
        r = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "-C", parent, "check-ignore", "-q", "--", name],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
            env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "GIT_OPTIONAL_LOCKS": "0"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return True if r.returncode == 0 else False if r.returncode == 1 else None


def _match_project_dir(parent: str, name: str, sibling_names: set[str]):
    rule = PROJECT_RULES.get(name)
    if not rule:
        return None
    cat, label, regen, markers, ambiguous = rule
    full = os.path.join(parent, name)
    if markers and "@pyvenv" in markers:
        if not os.path.isfile(os.path.join(full, "pyvenv.cfg")):
            return None
        return Item(_h(full), full, cat, label, CAUTION, regen,
                    note="Cần requirements/lockfile để cài lại đúng phiên bản")
    if not _has_marker(parent, sibling_names, markers):
        return None
    note = ""
    if ambiguous:
        ign = _git_ignored(parent, name)
        if ign is False:
            return None  # được git theo dõi -> nhiều khả năng là mã nguồn, không đụng tới
        if ign is None:
            note = "Không thuộc repo git — hãy xem qua trước khi xóa"
    return Item(_h(full), full, cat, label, SAFE, regen, note=note)


def _walk_projects(progress) -> list[Item]:
    found: list[Item] = []
    stack = [(HOME, 0)]
    seen = 0
    while stack:
        cur, depth = stack.pop()
        entries = _listdir(cur)
        dirs = [e for e in entries if _is_real_dir(e)]
        if not dirs:
            continue
        names = {e.name for e in entries}
        seen += 1
        if seen % 200 == 0:
            progress(f"Đang dò dự án… {seen} thư mục, tìm thấy {len(found)} mục")
        for e in dirs:
            n = e.name
            item = _match_project_dir(cur, n, names)
            if item:
                found.append(item)
                continue
            if n in PROJECT_RULES and n != "bin":  # tên artifact nhưng không khớp -> vẫn không đào sâu
                if n.startswith("."):
                    continue
            if n.startswith(".") or n.endswith(SKIP_SUFFIX):
                continue
            if depth == 0 and n in SKIP_TOP:
                continue
            if depth + 1 < MAX_DEPTH:
                stack.append((e.path, depth + 1))
    return found


SIM_DEVICES = _home("Library/Developer/CoreSimulator/Devices")
XCRUN = "/usr/bin/xcrun"
SIM_USED_BYTES = 64 * 1024 * 1024   # simulator chưa từng khởi động chỉ chiếm khoảng 18 MB
_UUID = re.compile(r"[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}")


def _simctl_json(*args: str):
    """Chạy `xcrun simctl … -j`; trả về None nếu không có Xcode hoặc lệnh lỗi."""
    try:
        r = subprocess.run([XCRUN, "simctl", *args, "-j"], capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _unused_runtimes() -> list[dict]:
    """Các runtime Simulator (iOS, watchOS…) mà không simulator nào có dữ liệu đang dùng.

    Runtime là ảnh đĩa cấp hệ thống, mỗi cái khoảng 7–9 GB. "Không dùng" = mọi simulator của
    runtime đó đều chưa từng được dùng (không có lastUsedAt, dữ liệu chỉ vài chục MB mặc định) và
    đang tắt — Xcode tự tạo sẵn các simulator như vậy cho mỗi runtime. Nếu không đọc được
    danh sách simulator thì coi như không có runtime nào thừa — thà bỏ sót còn hơn xóa nhầm.
    """
    runtimes, devices = _simctl_json("runtime", "list"), _simctl_json("list", "devices")
    if not isinstance(runtimes, dict) or not isinstance(devices, dict) or "devices" not in devices:
        return []
    used = {rid for rid, devs in devices["devices"].items()
            if any(d.get("state") != "Shutdown" or d.get("lastUsedAt")
                   or d.get("dataPathSize", 0) >= SIM_USED_BYTES for d in devs)}
    return [r for r in runtimes.values()
            if r.get("deletable") and r.get("state") == "Ready"
            and r.get("runtimeIdentifier") and r["runtimeIdentifier"] not in used
            and _UUID.fullmatch(str(r.get("identifier", "")))]


# Thư mục tạm (scratchpad) của các phiên Claude Code: /private/tmp/claude-<uid>/s/<id>/scratchpad.
# Đây là vị trí DUY NHẤT ngoài thư mục người dùng mà tiện ích được phép xóa, và chỉ xóa nội dung.
CLAUDE_TMP = f"/private/tmp/claude-{os.getuid()}/s"
_CLAUDE_SCRATCH = re.compile(re.escape(CLAUDE_TMP) + r"/[A-Za-z0-9_-]+/scratchpad")
SCRATCH_IDLE_SAFE = 3 * 86400    # im trên 3 ngày: coi như phiên đã xong
SCRATCH_BUSY = 3600              # có tệp vừa ghi trong 1 giờ: phiên đang chạy, không xóa


def _is_claude_scratch(path: str) -> bool:
    """True nếu path đúng là thư mục scratchpad thật (không symlink) thuộc về chính người dùng này."""
    if not _CLAUDE_SCRATCH.fullmatch(path):
        return False
    try:
        for p in (CLAUDE_TMP, os.path.dirname(path), path):
            st = os.lstat(p)
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
                return False
    except OSError:
        return False
    return os.path.realpath(path) == path


def _newest_mtime(path: str, depth: int = 2) -> float:
    """mtime mới nhất trong vài cấp đầu của path — đủ để ước lượng phiên còn hoạt động không."""
    newest = 0.0
    for e in _listdir(path):
        try:
            newest = max(newest, e.stat(follow_symlinks=False).st_mtime)
            if depth > 1 and e.is_dir(follow_symlinks=False):
                newest = max(newest, _newest_mtime(e.path, depth - 1))
        except OSError:
            pass
    return newest


def _recently_written(path: str, within: float, budget: int = 300_000) -> bool:
    """True nếu trong path có tệp/thư mục vừa được ghi trong `within` giây (duyệt sâu, có giới hạn).
    Hết giới hạn mà chưa duyệt xong thì trả về True — không chắc thì không xóa."""
    limit = time.time() - within
    stack = [path]
    while stack:
        for e in _listdir(stack.pop()):
            budget -= 1
            if budget < 0:
                return True
            try:
                if e.stat(follow_symlinks=False).st_mtime > limit:
                    return True
                if e.is_dir(follow_symlinks=False):
                    stack.append(e.path)
            except OSError:
                pass
    return False


def _claude_scratch_items() -> list[Item]:
    out = []
    now = time.time()
    for sess in _listdir(CLAUDE_TMP):
        pad = os.path.join(sess.path, "scratchpad")
        if not _is_claude_scratch(pad) or not _listdir(pad):
            continue
        newest = _newest_mtime(pad)
        idle = now - newest > SCRATCH_IDLE_SAFE
        note = ("Phiên đã im hơn 3 ngày" if idle else
                "Phiên có thể còn đang dùng — hỏi phiên đó trước khi xóa") + \
               "; tiện ích từ chối xóa nếu có tệp vừa ghi trong 1 giờ qua"
        out.append(Item(_h(pad), pad, CAT_AI, f"Claude Code — thư mục tạm của phiên: {sess.name}",
                        SAFE if idle else CAUTION, "Phiên tự tạo lại khi cần", mode="contents", note=note))
    return out


def _runtime_items() -> list[Item]:
    out = []
    for r in _unused_runtimes():
        platform = r["runtimeIdentifier"].rsplit(".", 1)[-1].split("-", 1)[0]
        label = f"Runtime {platform} {r.get('version', '?')} ({r.get('build', '?')})"
        note = "Không simulator nào đã dùng runtime này; cần quyền quản trị thì xóa trong Xcode"
        mtime = 0.0
        try:
            mtime = float(calendar.timegm(time.strptime(str(r.get("lastUsedAt"))[:19], "%Y-%m-%dT%H:%M:%S")))
        except ValueError:
            pass
        out.append(Item(_h("runtime:" + r["identifier"]), r.get("mountPath") or r.get("path") or r["identifier"],
                        CAT_XCODE, label, CAUTION, "Tải lại trong Xcode › Settings › Components",
                        mode="runtime", size=int(r.get("sizeBytes", 0)), mtime=mtime, note=note,
                        ref=r["identifier"]))
    return out


def _sim_running(path: str) -> bool:
    """True nếu path nằm trong một simulator không ở trạng thái tắt (device.plist: state 1 = Shutdown)."""
    if not path.startswith(SIM_DEVICES + os.sep):
        return False
    udid = path[len(SIM_DEVICES) + 1:].split(os.sep, 1)[0]
    try:
        with open(os.path.join(SIM_DEVICES, udid, "device.plist"), "rb") as f:
            return plistlib.load(f).get("state", 1) != 1
    except Exception:
        return False


def _sim_device_label(dev_dir: str) -> str:
    try:
        with open(os.path.join(dev_dir, "device.plist"), "rb") as f:
            d = plistlib.load(f)
        rt = str(d.get("runtime", "")).rsplit(".", 1)[-1]
        return f"Simulator: {d.get('name', '?')} ({rt})"
    except Exception:
        return "Simulator: " + os.path.basename(dev_dir)


def _collect_known() -> list[Item]:
    out: list[Item] = []
    for path, kind, cat, level, regen, label, note in KNOWN:
        if not os.path.isdir(path) or os.path.islink(path):
            continue
        if kind == "children":
            for e in _listdir(path):
                if e.is_symlink():
                    continue
                lab = f"{label}: {e.name}" if label else e.name
                is_ai = path in AI_SHARED_PARENTS and AI_NAME.search(e.name)
                out.append(Item(_h(e.path), e.path, CAT_AI if is_ai else cat, lab, level, regen, note=note))
        else:
            out.append(Item(_h(path), path, cat, label, level, regen,
                            mode="contents" if kind == "contents" else "tree", note=note))

    for e in _listdir(SIM_DEVICES):
        if _is_real_dir(e):
            label = _sim_device_label(e.path)
            out.append(Item(_h(e.path), e.path, CAT_XCODE, label, CAUTION,
                            "Tạo lại simulator trong Xcode",
                            note="App và dữ liệu đã cài trong simulator sẽ mất"))
            # cache bên trong simulator: xóa được mà vẫn giữ nguyên simulator, app và dữ liệu
            cache = os.path.join(e.path, "data", "Library", "Caches")
            if os.path.isdir(cache) and not os.path.islink(cache):
                out.append(Item(_h(cache), cache, CAT_XCODE, label.replace("Simulator:", "Cache trong simulator:", 1),
                                SAFE, "Simulator tự tạo lại khi chạy", mode="contents",
                                note="Giữ nguyên simulator, app và dữ liệu; chỉ xóa được khi simulator đang tắt",
                                within=_h(e.path)))

    out += _runtime_items()
    out += _claude_scratch_items()

    sup = _home("Library/Application Support")
    for app in _listdir(sup):
        if not _is_real_dir(app):
            continue
        for sub in ELECTRON_SUBDIRS:
            p = os.path.join(app.path, sub)
            if os.path.isdir(p) and not os.path.islink(p):
                cat = CAT_AI if AI_NAME.search(app.name) else CAT_ELECTRON
                out.append(Item(_h(p), p, cat, f"{app.name} — {sub}", SAFE,
                                "Ứng dụng tự tạo lại khi chạy",
                                note="Nên thoát ứng dụng trước khi xóa"))
    return out


def measure(path: str) -> int:
    """Dung lượng thực chiếm trên đĩa (byte) theo `du`."""
    try:
        r = subprocess.run(["/usr/bin/du", "-skx", "--", path], capture_output=True,
                           text=True, timeout=900, errors="replace")
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        return int(lines[-1].split("\t", 1)[0]) * 1024 if lines else 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0


def disk_info() -> dict:
    u = shutil.disk_usage(DATA_VOLUME)
    return {"total": u.total, "free": u.free, "used": u.total - u.free}


# ---------------------------------------------------------------------------
# Trạng thái dùng chung cho server
# ---------------------------------------------------------------------------
class Cleaner:
    def __init__(self, log_path: str | None = None):
        self.lock = threading.Lock()
        self.state = "idle"           # idle | scanning | deleting
        self.progress = ""
        self.items: dict[str, Item] = {}
        self.scanned_at = 0.0
        self.last_delete: dict | None = None
        self.log_path = log_path

    # -- quét ---------------------------------------------------------------
    def start(self, target, *args) -> bool:
        with self.lock:
            if self.state != "idle":
                return False
            self.state = "scanning" if target == self._scan else "deleting"
        threading.Thread(target=self._run, args=(target, *args), daemon=True).start()
        return True

    def _run(self, target, *args):
        try:
            target(*args)
        except Exception as ex:  # không để luồng nền chết âm thầm
            self.progress = f"Lỗi: {type(ex).__name__}: {ex}"
        finally:
            with self.lock:
                self.state = "idle"

    def start_scan(self) -> bool:
        return self.start(self._scan)

    def start_delete(self, ids: list[str]) -> bool:
        return self.start(self._delete, ids)

    def _set_progress(self, s: str):
        self.progress = s

    def _scan(self):
        self.last_delete = None
        self._set_progress("Đang liệt kê cache hệ thống và công cụ…")
        cands = _collect_known()
        cands += _walk_projects(self._set_progress)
        uniq = {c.id: c for c in cands}
        with self.lock:
            self.items = {}
        total = len(uniq)
        done = 0

        def work(it: Item):
            nonlocal done
            if it.mode != "runtime":   # runtime đã có dung lượng và ngày dùng cuối do simctl báo
                it.size = measure(it.path)
                try:
                    it.mtime = os.lstat(it.path).st_mtime
                except OSError:
                    pass
            with self.lock:
                done += 1
                if it.size >= MIN_SIZE:
                    self.items[it.id] = it
                self.progress = f"Đang đo dung lượng… {done}/{total}"

        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(work, uniq.values()))
        self.scanned_at = time.time()
        self._set_progress(f"Hoàn tất: {len(self.items)} mục ≥ 1 MB")

    # -- xóa ----------------------------------------------------------------
    @staticmethod
    def _path_ok(it: Item) -> str | None:
        """Kiểm tra lại ngay trước khi xóa. Trả về lý do từ chối, hoặc None nếu ổn."""
        p = os.path.abspath(it.path)
        parent = os.path.dirname(p)
        if it.mode == "contents" and _is_claude_scratch(p):
            if _recently_written(p, SCRATCH_BUSY):
                return "phiên Claude đang ghi vào thư mục này"
            return None
        if not p.startswith(HOME + os.sep):
            return "nằm ngoài thư mục người dùng"
        if os.path.islink(p) or os.path.realpath(parent) != parent:
            return "đường dẫn chứa symlink"
        if not os.path.lexists(p):
            return "không còn tồn tại"
        if _sim_running(p):
            return "simulator đang chạy"
        if it.mode == "tree":
            # không bao giờ xóa nguyên thư mục cấp 1 của HOME/Library, hay thư mục chuẩn của HOME
            if parent == os.path.join(HOME, "Library"):
                return "thư mục hệ thống của người dùng"
            # ngay dưới HOME chỉ cho phép thư mục artifact của dự án (node_modules…) hoặc
            # vị trí cache đã khai báo đích danh trong KNOWN (~/.pub-cache, ~/.pnpm-store)
            if (parent == HOME and os.path.basename(p) not in PROJECT_RULES
                    and p not in KNOWN_SELF_PATHS):
                return "thư mục cấp cao nhất của người dùng"
        return None

    @staticmethod
    def _rm(path: str, errors: list[str]):
        def onexc(func, p, _exc):
            # go/pkg/mod, Pods… có tệp chỉ-đọc: cấp quyền ghi rồi thử lại 1 lần
            try:
                os.chmod(os.path.dirname(p), stat.S_IRWXU)
                if not os.path.islink(p):
                    os.chmod(p, stat.S_IRWXU)
                func(p)
            except OSError as e2:
                if len(errors) < 3:
                    errors.append(f"{os.path.basename(p)}: {e2.strerror or e2}")
                else:
                    errors.append("")
        try:
            st = os.lstat(path)
        except OSError:
            return
        if stat.S_ISDIR(st.st_mode):
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=onexc)
            else:
                shutil.rmtree(path, onerror=onexc)
        else:
            try:
                os.unlink(path)
            except OSError as e:
                errors.append(f"{os.path.basename(path)}: {e.strerror or e}")

    @staticmethod
    def _delete_runtime(it: Item, errors: list[str]) -> str:
        """Xóa runtime qua simctl, sau khi kiểm tra lại rằng nó vẫn không được simulator nào dùng."""
        if it.ref not in {r["identifier"] for r in _unused_runtimes()}:
            errors.append("runtime đang được simulator dùng hoặc không còn tồn tại")
            return "skipped"
        try:
            r = subprocess.run([XCRUN, "simctl", "runtime", "delete", it.ref],
                               capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired) as e:
            errors.append(f"simctl: {e}")
            return "partial"
        fail = (r.stderr or r.stdout or "simctl không xóa được runtime").strip().splitlines()[-1][:200]
        if r.returncode != 0:
            errors.append(fail)
            return "partial"
        for _ in range(45):   # simctl xóa bất đồng bộ: chờ tới khi runtime biến mất khỏi danh sách
            listing = _simctl_json("runtime", "list")
            if isinstance(listing, dict) and all(x.get("identifier") != it.ref for x in listing.values()):
                return "ok"
            time.sleep(2)
        errors.append(fail)
        return "partial"

    def _delete(self, ids: list[str]):
        before = disk_info()["free"]
        results = []
        targets = [self.items[i] for i in ids if i in self.items]  # chỉ nhận ID từ lần quét
        chosen = {t.id for t in targets}
        targets = [t for t in targets if t.within not in chosen]  # xóa cả mục cha thì khỏi xóa riêng mục con
        for n, it in enumerate(targets, 1):
            self._set_progress(f"Đang xóa {n}/{len(targets)}: {it.label}")
            errors: list[str] = []
            if it.mode == "runtime":
                reason = None
                status = self._delete_runtime(it, errors)
            elif (reason := self._path_ok(it)):
                status = "skipped"
                errors = [reason]
            else:
                if it.mode == "contents":
                    for e in _listdir(it.path):
                        self._rm(e.path, errors)
                    gone = not _listdir(it.path)
                else:
                    self._rm(it.path, errors)
                    gone = not os.path.lexists(it.path)
                status = "ok" if gone and not errors else "partial"
            n_err = len(errors)
            msgs = [e for e in errors if e]
            results.append({"id": it.id, "path": it.path, "label": it.label, "size": it.size,
                            "status": status, "errors": msgs, "errorCount": n_err})
            self._audit(it, status, n_err)
            with self.lock:
                if status == "ok":
                    self.items.pop(it.id, None)
                    if it.mode == "tree":  # mục con nằm trong thư mục vừa xóa cũng biến mất
                        for k in [k for k, v in self.items.items() if v.within == it.id]:
                            self.items.pop(k)
                elif status == "partial" and it.mode != "runtime":
                    it.size = measure(it.path) if os.path.lexists(it.path) else 0
                    if it.size < MIN_SIZE:
                        self.items.pop(it.id, None)
        after = disk_info()["free"]
        self.last_delete = {"results": results, "freed": max(0, after - before), "at": time.time()}
        self._set_progress("Đã xóa xong")

    def _audit(self, it: Item, status: str, n_err: int):
        if not self.log_path:
            return
        try:
            os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as f:
                ts = time.strftime("%Y-%m-%d %H:%M:%S")
                f.write(f"{ts}\t{status}\t{it.size}\terrors={n_err}\t{it.path}\n")
        except OSError:
            pass

    def snapshot(self) -> dict:
        with self.lock:
            items = [asdict(i) for i in self.items.values()]
        return {"state": self.state, "progress": self.progress, "items": items,
                "scannedAt": self.scanned_at, "lastDelete": self.last_delete,
                "disk": disk_info(), "home": HOME}


def _fmt(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}"
        n /= 1024
    return ""


if __name__ == "__main__":  # chạy thử dạng dòng lệnh: chỉ quét và in, không xóa gì
    c = Cleaner()
    c._scan()
    items = sorted(c.items.values(), key=lambda i: -i.size)
    cats: dict[str, int] = {}
    for i in items:
        cats[i.category] = cats.get(i.category, 0) + i.size
    for k, v in sorted(cats.items(), key=lambda kv: -kv[1]):
        print(f"{_fmt(v):>10}  {k}")
    print("-" * 60)
    for i in items[:40]:
        print(f"{_fmt(i.size):>10}  [{i.level:7}] {i.path.replace(HOME, '~')}")
    print(f"TỔNG: {_fmt(sum(i.size for i in items))} / {len(items)} mục; "
          f"an toàn: {_fmt(sum(i.size for i in items if i.level == SAFE))}")
