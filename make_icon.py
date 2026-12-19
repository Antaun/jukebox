"""Draw Jukebox.icns in the design system's colors. Run again only to change the icon."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from AppKit import (NSBezierPath, NSBitmapImageRep, NSColor, NSFont, NSFontAttributeName,
                    NSForegroundColorAttributeName, NSGraphicsContext, NSString)


def color(rgb: int):
    return NSColor.colorWithSRGBRed_green_blue_alpha_(*((rgb >> s & 255) / 255 for s in (16, 8, 0)), 1)


def draw(size: int, path: Path) -> None:
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, size, size, 8, 4, True, False, "NSCalibratedRGBColorSpace", 0, 0)
    NSGraphicsContext.setCurrentContext_(NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    unit = size / 1024
    # Sharp boxes and a hard offset shadow, as in the design system.
    color(0xFF5A3C).set()
    NSBezierPath.fillRect_(((150 * unit, 90 * unit), (784 * unit, 784 * unit)))
    color(0x16140F).set()
    NSBezierPath.fillRect_(((90 * unit, 150 * unit), (784 * unit, 784 * unit)))
    font = NSFont.fontWithName_size_("Georgia-BoldItalic", 540 * unit)
    text = {NSFontAttributeName: font, NSForegroundColorAttributeName: color(0xF1EDE4)}
    letter = NSString.stringWithString_("J")
    width = letter.sizeWithAttributes_(text).width
    letter.drawAtPoint_withAttributes_((482 * unit - width / 2, 250 * unit), text)
    NSGraphicsContext.currentContext().flushGraphics()
    path.write_bytes(bytes(rep.representationUsingType_properties_(4, {})))  # 4 = PNG


with tempfile.TemporaryDirectory() as temp:
    icons = Path(temp) / "Jukebox.iconset"
    icons.mkdir()
    for points in (16, 32, 128, 256, 512):
        draw(points, icons / f"icon_{points}x{points}.png")
        draw(points * 2, icons / f"icon_{points}x{points}@2x.png")
    subprocess.run(["iconutil", "-c", "icns", icons, "-o", "Jukebox.icns"], check=True)
