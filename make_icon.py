#!/usr/bin/env python3
"""Vẽ lại icon của app và xuất AppIcon.icns (cần Pillow + iconutil của macOS).

Chỉ cần chạy khi muốn đổi icon: python3 make_icon.py
AppIcon.icns đã tạo sẵn nằm cạnh file này; build_app.sh chỉ việc chép vào app.
"""
import math
import os
import shutil
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
S = 2048            # vẽ ở 2x rồi thu nhỏ để mượt cạnh
K = S / 1024        # mọi toạ độ bên dưới tính theo khung 1024


def px(*v):
    return [x * K for x in v]


def draw_icon() -> Image.Image:
    # nền: hình vuông bo góc kiểu macOS, gradient xanh dương -> xanh ngọc
    top, bottom = (59, 130, 246), (13, 148, 136)
    grad = Image.new("RGB", (1, S))
    for y in range(S):
        t = y / (S - 1)
        grad.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    grad = grad.resize((S, S))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(px(100, 100, 924, 924), radius=185 * K, fill=255)
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(grad, (0, 0), mask)

    # vòng tròn dung lượng: phần trắng = đã dùng, phần vàng = có thể thu hồi
    cx, cy, r_out, r_in = 512, 530, 262, 150
    box = px(cx - r_out, cy - r_out, cx + r_out, cy + r_out)
    ring = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(ring)
    d.ellipse(box, fill=(255, 255, 255, 255))
    d.pieslice(box, start=-90, end=20, fill=(251, 191, 36, 255))
    # khe hở mảnh ở hai đầu cung vàng cho dễ đọc khi icon nhỏ
    for ang in (-90, 20):
        a = math.radians(ang)
        d.line(px(cx, cy, cx + (r_out + 4) * math.cos(a), cy + (r_out + 4) * math.sin(a)),
               fill=(0, 0, 0, 0), width=round(14 * K))
    hole = Image.new("L", (S, S), 255)
    ImageDraw.Draw(hole).ellipse(px(cx - r_in, cy - r_in, cx + r_in, cy + r_in), fill=0)
    ring.putalpha(ImageChops.multiply(ring.getchannel("A"), hole))
    icon.alpha_composite(ring)

    # ngôi sao lấp lánh: "đã dọn sạch"
    def sparkle(x, y, r):
        pts = []
        for i in range(8):
            rad = r if i % 2 == 0 else r * 0.26
            a = math.pi / 4 * i - math.pi / 2
            pts.append(((x + rad * math.cos(a)) * K, (y + rad * math.sin(a)) * K))
        ImageDraw.Draw(icon).polygon(pts, fill=(255, 255, 255, 255))

    sparkle(770, 262, 88)
    sparkle(858, 372, 38)
    return icon.resize((1024, 1024), Image.LANCZOS)


def main():
    icon = draw_icon()
    with tempfile.TemporaryDirectory() as tmp:
        iconset = os.path.join(tmp, "AppIcon.iconset")
        os.makedirs(iconset)
        for size in (16, 32, 128, 256, 512):
            icon.resize((size, size), Image.LANCZOS).save(os.path.join(iconset, f"icon_{size}x{size}.png"))
            icon.resize((size * 2, size * 2), Image.LANCZOS).save(os.path.join(iconset, f"icon_{size}x{size}@2x.png"))
        out = os.path.join(tmp, "AppIcon.icns")
        subprocess.run(["/usr/bin/iconutil", "-c", "icns", iconset, "-o", out], check=True)
        shutil.copyfile(out, os.path.join(HERE, "AppIcon.icns"))
    preview = os.environ.get("ICON_PREVIEW")
    if preview:
        icon.save(preview)
    print("Đã tạo", os.path.join(HERE, "AppIcon.icns"))


if __name__ == "__main__":
    main()
