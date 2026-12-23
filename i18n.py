"""Bản dịch tiếng Anh cho các chuỗi do server sinh ra.

Tiếng Việt là ngôn ngữ gốc trong scanner.py; module này dịch kết quả ngay trước khi trả về
cho giao diện khi người dùng chọn English. Chuỗi không có trong bảng được giữ nguyên.
"""
from __future__ import annotations

import re

LANGS = ("vi", "en")

EN = {
    # --- nhóm
    "Cache ứng dụng (~/Library/Caches)": "App caches (~/Library/Caches)",
    "Xcode & iOS Simulator": "Xcode & iOS Simulator",
    "Android & Gradle": "Android & Gradle",
    "Cache trình quản lý gói (npm, Maven, CocoaPods…)": "Package manager caches (npm, Maven, CocoaPods…)",
    "Cache của ứng dụng Electron/Chromium": "Electron/Chromium app caches",
    "Công cụ AI (Claude, Codex, Cursor, Gemini…)": "AI tools (Claude, Codex, Cursor, Gemini…)",
    "Log": "Logs",
    "Thùng rác": "Trash",
    "Dự án: node_modules": "Projects: node_modules",
    "Dự án: output build": "Projects: build output",
    "Dự án: Pods, venv, cache công cụ": "Projects: Pods, venv, tool caches",

    # --- nhãn
    "Thư mục build": "Build folder",
    "Thư mục dist": "dist folder",
    "Gradle cache của dự án": "Project Gradle cache",
    "Xcode DerivedData trong dự án": "Xcode DerivedData inside the project",
    "Claude desktop — máy ảo": "Claude desktop — virtual machine",
    "Claude desktop — bản Claude Code": "Claude desktop — bundled Claude Code",
    "Claude desktop — Claude Code cho máy ảo": "Claude desktop — Claude Code for the VM",
    "Claude Code — cache plugin": "Claude Code — plugin cache",
    "Claude Code — lịch sử tệp (rewind)": "Claude Code — file history (rewind)",
    "Codex — gói runtime": "Codex — runtime packages",
    "Codex — tệp tạm": "Codex — temporary files",
    "Gemini CLI — dữ liệu tạm theo dự án": "Gemini CLI — per-project temporary data",

    # --- cách tạo lại
    "Ứng dụng tự tạo lại khi chạy": "The app recreates it when it runs",
    "Ứng dụng ghi log mới": "The app writes new logs",
    "Công cụ tương ứng tạo lại": "The owning tool recreates it",
    "Xcode build lại dự án": "Xcode rebuilds the project",
    "Xcode build lại": "Xcode rebuilds it",
    "Xcode tạo lại": "Xcode recreates it",
    "Xcode tạo lại khi chạy test": "Xcode recreates it when tests run",
    "Xcode tạo lại khi mở Interface Builder": "Xcode recreates it when Interface Builder opens",
    "Xcode tạo lại khi mở SwiftUI Preview": "Xcode recreates it when a SwiftUI Preview opens",
    "Xcode tải lại khi cần": "Xcode downloads it again when needed",
    "Xcode tải lại khi cắm thiết bị": "Xcode downloads it again when the device is connected",
    "Phải Archive lại; dSYM của bản đã phát hành sẽ mất": "You must archive again; dSYMs of released builds are lost",
    "Simulator tạo lại": "Simulator recreates it",
    "Tạo lại simulator trong Xcode": "Recreate the simulator in Xcode",
    "Simulator tự tạo lại khi chạy": "The simulator recreates it when it runs",
    "Phiên tự tạo lại khi cần": "The session recreates it when needed",
    "Phiên đã im hơn 3 ngày; tiện ích từ chối xóa nếu có tệp vừa ghi trong 1 giờ qua":
        "Session idle for over 3 days; deletion is refused if a file was written in the last hour",
    "Phiên có thể còn đang dùng — hỏi phiên đó trước khi xóa; tiện ích từ chối xóa nếu có tệp vừa ghi trong 1 giờ qua":
        "The session may still be using it — ask that session first; deletion is refused if a file was written in the last hour",
    "phiên Claude đang ghi vào thư mục này": "a Claude session is writing to this folder",
    "Claude Code — thư mục tạm của phiên": "Claude Code — session scratch folder",
    "Tải lại trong Xcode › Settings › Components": "Download again in Xcode › Settings › Components",
    "Không simulator nào đã dùng runtime này; cần quyền quản trị thì xóa trong Xcode":
        "No simulator has used this runtime; if admin rights are needed, delete it in Xcode",
    "runtime đang được simulator dùng hoặc không còn tồn tại": "the runtime is used by a simulator or no longer exists",
    "simctl không xóa được runtime": "simctl could not delete the runtime",
    "Gradle tải/tạo lại ở lần build sau": "Gradle downloads/recreates it on the next build",
    "Gradle wrapper tải lại bản phân phối": "The Gradle wrapper downloads the distribution again",
    "Gradle tạo lại": "Gradle recreates it",
    "Gradle tạo lại khi build": "Gradle recreates it on build",
    "Gradle build lại": "Gradle rebuilds it",
    "Android SDK tạo lại": "The Android SDK recreates it",
    "Tạo lại emulator trong Device Manager": "Recreate the emulator in Device Manager",
    "Tải lại qua SDK Manager": "Download again with SDK Manager",
    "npm tải lại khi install": "npm downloads it again on install",
    "npx tải lại khi chạy": "npx downloads it again when run",
    "yarn tải lại": "yarn downloads it again",
    "pnpm tải lại": "pnpm downloads it again",
    "bun tải lại": "bun downloads it again",
    "cargo tải lại": "cargo downloads it again",
    "Maven tải lại khi build": "Maven downloads it again on build",
    "nvm tải lại khi cài Node": "nvm downloads it again when installing Node",
    "Build lại dự án": "Rebuild the project",
    "ng build tạo lại": "ng build recreates it",
    "parcel tạo lại": "parcel recreates it",
    "turbo tạo lại": "turbo recreates it",
    "Không khôi phục được sau khi dọn": "Cannot be recovered once emptied",
    "Không tạo lại được": "Cannot be recreated",
    "Claude tải lại máy ảo (hơn 10 GB) khi dùng lại Cowork/phiên cục bộ":
        "Claude downloads the VM again (over 10 GB) the next time Cowork or a local session is used",
    "Claude desktop tải lại bản Claude Code khi khởi động": "Claude desktop downloads Claude Code again on launch",
    "Claude desktop tải lại khi khởi động": "Claude desktop downloads it again on launch",
    "Claude Code tải lại plugin từ marketplace": "Claude Code downloads plugins again from the marketplace",
    "Claude Code tạo lại mỗi phiên": "Claude Code recreates it every session",
    "Claude Code tạo lại": "Claude Code recreates it",
    "Claude Code ghi log mới": "Claude Code writes new logs",
    "Codex tải lại": "Codex downloads it again",
    "Codex tạo lại": "Codex recreates it",
    "Codex tạo lại mỗi phiên": "Codex recreates it every session",
    "Codex tải lại khi khởi động/cập nhật": "Codex downloads it again on launch or update",
    "ollama pull lại model": "Pull the models again with ollama pull",
    "Tải lại model trong LM Studio": "Download the model again in LM Studio",

    # --- ghi chú
    "Nên thoát ứng dụng tương ứng trước khi xóa": "Quit the owning app before deleting",
    "Nên thoát ứng dụng trước khi xóa": "Quit the app before deleting",
    "Giữ lại archive của bản đang chạy trên Store nếu cần symbolicate crash":
        "Keep the archive of the build that is live on the Store if you need to symbolicate crashes",
    "Dữ liệu trong emulator sẽ mất": "Data inside the emulator is lost",
    "App và dữ liệu đã cài trong simulator sẽ mất": "Apps and data installed in the simulator are lost",
    "Giữ nguyên simulator, app và dữ liệu; chỉ xóa được khi simulator đang tắt":
        "Keeps the simulator, its apps and data; can only be cleared while the simulator is shut down",
    "Artifact từ Nexus nội bộ cần kết nối mạng nội bộ để tải lại":
        "Artifacts from a private Nexus need access to that network to download again",
    "Các gói 'dart pub global activate' phải cài lại": "Packages from 'dart pub global activate' must be reinstalled",
    "Tương đương Empty Trash": "Same as Empty Trash",
    "Cần requirements/lockfile để cài lại đúng phiên bản": "You need a requirements file or lockfile to reinstall the same versions",
    "Không thuộc repo git — hãy xem qua trước khi xóa": "Not inside a git repo — take a look before deleting",
    "Thoát Claude trước khi xóa": "Quit Claude before deleting",
    "Thoát Codex trước khi xóa": "Quit Codex before deleting",
    "Nên thoát Codex trước": "Quit Codex first",
    "Có thể phải cài/đồng bộ lại plugin": "Plugins may need to be reinstalled or synced again",
    "Mất khả năng hoàn tác tệp về các mốc của phiên cũ": "You lose the ability to rewind files to checkpoints of past sessions",
    "Chứa lịch sử chat và checkpoint của Gemini CLI cho dự án này":
        "Holds Gemini CLI chat history and checkpoints for this project",
    "Tải lại có thể rất lâu": "Downloading again can take a long time",

    # --- lý do từ chối xóa
    "nằm ngoài thư mục người dùng": "outside the home folder",
    "đường dẫn chứa symlink": "path goes through a symlink",
    "không còn tồn tại": "no longer exists",
    "simulator đang chạy": "the simulator is running",
    "thư mục hệ thống của người dùng": "a system folder of the user account",
    "thư mục cấp cao nhất của người dùng": "a top-level folder of the user account",

    # --- tiến trình (chuỗi cố định)
    "Đang liệt kê cache hệ thống và công cụ…": "Listing system and tool caches…",
    "Đã xóa xong": "Deletion finished",
}


def tr(text: str, lang: str) -> str:
    if lang != "en" or not text:
        return text
    return EN.get(text, text)


def tr_label(label: str, lang: str) -> str:
    """Nhãn có thể là 'Tiền tố: tên riêng' — chỉ dịch phần tiền tố."""
    if lang != "en" or not label:
        return label
    if label in EN:
        return EN[label]
    if label.startswith("Cache trong simulator: "):
        return "Cache inside simulator: " + label.split(": ", 1)[1]
    head, sep, tail = label.partition(": ")
    return EN[head] + sep + tail if sep and head in EN else label


_PROGRESS = [
    (re.compile(r"^Đang dò dự án… (\d+) thư mục, tìm thấy (\d+) mục$"),
     lambda m: f"Looking for projects… {m[1]} folders checked, {m[2]} items found"),
    (re.compile(r"^Đang đo dung lượng… (\d+)/(\d+)$"), lambda m: f"Measuring sizes… {m[1]}/{m[2]}"),
    (re.compile(r"^Hoàn tất: (\d+) mục ≥ 1 MB$"), lambda m: f"Done: {m[1]} items of 1 MB or more"),
    (re.compile(r"^Đang xóa (\d+)/(\d+): (.*)$", re.S),
     lambda m: f"Deleting {m[1]}/{m[2]}: {tr_label(m[3], 'en')}"),
    (re.compile(r"^Lỗi: (.*)$", re.S), lambda m: f"Error: {m[1]}"),
]


def tr_progress(text: str, lang: str) -> str:
    if lang != "en" or not text:
        return text
    if text in EN:
        return EN[text]
    for rx, fn in _PROGRESS:
        m = rx.match(text)
        if m:
            return fn(m)
    return text


def translate_snapshot(snap: dict, lang: str) -> dict:
    """Trả về bản sao đã dịch của kết quả Cleaner.snapshot(); không sửa dữ liệu gốc."""
    if lang != "en":
        return snap
    out = dict(snap)
    out["progress"] = tr_progress(snap.get("progress", ""), lang)
    out["items"] = [
        {**i, "category": tr(i["category"], lang), "label": tr_label(i["label"], lang),
         "regen": tr(i["regen"], lang), "note": tr(i["note"], lang)}
        for i in snap["items"]
    ]
    ld = snap.get("lastDelete")
    if ld:
        out["lastDelete"] = {**ld, "results": [
            {**r, "label": tr_label(r["label"], lang), "errors": [tr(e, lang) for e in r["errors"]]}
            for r in ld["results"]
        ]}
    return out
