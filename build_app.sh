#!/bin/bash
# Đóng gói Disk Cleaner thành ứng dụng macOS: ~/Applications/Disk Cleaner.app
# Chạy lại script này mỗi khi sửa mã nguồn. Dùng: ./build_app.sh [thư-mục-đích]
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="${1:-$HOME/Applications}"
APP="$DEST/Disk Cleaner.app"
PY="$(command -v python3 || echo /usr/bin/python3)"

mkdir -p "$DEST"
[ -d "$APP" ] && rm -r "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/static"
cp "$SRC/server.py" "$SRC/scanner.py" "$SRC/i18n.py" "$APP/Contents/Resources/"
cp "$SRC/AppIcon.icns" "$APP/Contents/Resources/"
cp "$SRC/static/index.html" "$SRC/static/app.js" "$SRC/static/style.css" "$APP/Contents/Resources/static/"

cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Disk Cleaner</string>
  <key>CFBundleDisplayName</key><string>Disk Cleaner</string>
  <key>CFBundleIdentifier</key><string>local.diskcleaner</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>DiskCleaner</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
EOF

cat > "$APP/Contents/MacOS/DiskCleaner" <<EOF
#!/bin/bash
# Nếu đang chạy sẵn thì chỉ mở lại tab; nếu chưa thì khởi động server (server tự mở trình duyệt).
RES="\$(cd "\$(dirname "\$0")/../Resources" && pwd)"
PAGE="\$HOME/Library/Application Support/DiskCleaner/open.html"
if [ -f "\$PAGE" ] && /usr/bin/curl -s -o /dev/null --max-time 2 "http://127.0.0.1:8765/"; then
  exec /usr/bin/open "\$PAGE"
fi
for PY in "$PY" /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  [ -x "\$PY" ] && break
done
export PYTHONDONTWRITEBYTECODE=1
exec "\$PY" "\$RES/server.py"
EOF
chmod +x "$APP/Contents/MacOS/DiskCleaner"
touch "$APP"   # để Finder nạp lại icon

echo "Đã tạo: $APP"
echo "Mở bằng Spotlight (gõ: Disk Cleaner), Launchpad, hoặc: open \"$APP\""
