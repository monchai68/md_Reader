// Draws the app icon and writes app.icns, app.ico and app.png next to this file.
// Run on a Mac after changing the design:  swift assets/make_icon.swift
import AppKit

let assets = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
let space = CGColorSpace(name: CGColorSpace.sRGB)!

func color(_ hex: Int, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(colorSpace: space, components: [
        CGFloat(hex >> 16 & 255) / 255, CGFloat(hex >> 8 & 255) / 255, CGFloat(hex & 255) / 255, alpha,
    ])!
}

func gradient(_ ctx: CGContext, _ path: CGPath, _ colors: [CGColor], from: CGPoint, to: CGPoint) {
    ctx.saveGState()
    ctx.addPath(path)
    ctx.clip()
    let g = CGGradient(colorsSpace: space, colors: colors as CFArray, locations: nil)!
    ctx.drawLinearGradient(g, start: from, end: to, options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
    ctx.restoreGState()
}

/// The "M↓" mark in a 100 x 60 box whose top-left corner is `origin`.
func mark(origin o: CGPoint, scale k: CGFloat) -> CGPath {
    let path = CGMutablePath()
    func polygon(_ points: [(CGFloat, CGFloat)]) {
        path.addLines(between: points.map { CGPoint(x: o.x + $0.0 * k, y: o.y + $0.1 * k) })
        path.closeSubpath()
    }
    polygon([(0, 60), (0, 0), (15, 0), (29, 20), (43, 0), (58, 0), (58, 60),
             (43, 60), (43, 24), (29, 43), (15, 24), (15, 60)])
    polygon([(77, 0), (91, 0), (91, 31), (102, 31), (84, 60), (66, 31), (77, 31)])
    return path
}

/// `margin` leaves the transparent border macOS icons have; Windows icons fill the square.
func draw(pixels: Int, margin: Bool) -> Data {
    let ctx = CGContext(data: nil, width: pixels, height: pixels, bitsPerComponent: 8, bytesPerRow: 0,
                        space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    // Design space: 1024 units, y pointing down, tile at 100...924.
    let unit = CGFloat(pixels) / 1024
    ctx.translateBy(x: 0, y: CGFloat(pixels))
    ctx.scaleBy(x: unit, y: -unit)
    if !margin {
        let zoom: CGFloat = 1024 / 824
        ctx.scaleBy(x: zoom, y: zoom)
        ctx.translateBy(x: -100, y: -100)
    }
    let tile = CGPath(roundedRect: CGRect(x: 100, y: 100, width: 824, height: 824),
                      cornerWidth: 186, cornerHeight: 186, transform: nil)
    // Shadow offsets are in device pixels with y pointing up.
    if margin {
        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -10 * unit), blur: 24 * unit, color: color(0x000000, 0.3))
        ctx.addPath(tile)
        ctx.setFillColor(color(0x4F5BD5))
        ctx.fillPath()
        ctx.restoreGState()
    }
    gradient(ctx, tile, [color(0x7C8CFF), color(0x5560E6), color(0x6A35C9)],
             from: CGPoint(x: 220, y: 100), to: CGPoint(x: 800, y: 924))

    if pixels <= 32 {  // a page would be mush at this size: only the mark
        ctx.addPath(mark(origin: CGPoint(x: 197, y: 327), scale: 6.2))
        ctx.setFillColor(color(0xFFFFFF))
        ctx.fillPath()
        return png(ctx)
    }

    // Page with a folded corner.
    let (left, top, right, bottom, r, fold): (CGFloat, CGFloat, CGFloat, CGFloat, CGFloat, CGFloat) =
        (272, 206, 752, 818, 44, 136)
    let page = CGMutablePath()
    page.move(to: CGPoint(x: left + r, y: top))
    page.addLine(to: CGPoint(x: right - fold, y: top))
    page.addLine(to: CGPoint(x: right, y: top + fold))
    page.addArc(tangent1End: CGPoint(x: right, y: bottom), tangent2End: CGPoint(x: left, y: bottom), radius: r)
    page.addArc(tangent1End: CGPoint(x: left, y: bottom), tangent2End: CGPoint(x: left, y: top), radius: r)
    page.addArc(tangent1End: CGPoint(x: left, y: top), tangent2End: CGPoint(x: right, y: top), radius: r)
    page.closeSubpath()
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -18 * unit), blur: 48 * unit, color: color(0x1B1464, 0.45))
    ctx.addPath(page)
    ctx.setFillColor(color(0xFFFFFF))
    ctx.fillPath()
    ctx.restoreGState()
    gradient(ctx, page, [color(0xFFFFFF), color(0xECEEFC)], from: CGPoint(x: 0, y: top), to: CGPoint(x: 0, y: bottom))

    let flap = CGMutablePath()
    flap.move(to: CGPoint(x: right - fold, y: top))
    flap.addArc(tangent1End: CGPoint(x: right - fold, y: top + fold), tangent2End: CGPoint(x: right, y: top + fold), radius: 34)
    flap.addLine(to: CGPoint(x: right, y: top + fold))
    flap.closeSubpath()
    gradient(ctx, flap, [color(0xAEB8FF), color(0xD9DEFF)],
             from: CGPoint(x: right - fold, y: top + fold), to: CGPoint(x: right - fold / 2, y: top + fold / 2))

    let logo = mark(origin: CGPoint(x: 340, y: 394), scale: 3.4)
    gradient(ctx, logo, [color(0x4F5BD5), color(0x6A35C9)], from: CGPoint(x: 340, y: 394), to: CGPoint(x: 684, y: 598))

    for (y, width) in [(666, 344), (724, 220)] as [(CGFloat, CGFloat)] {  // lines of text
        ctx.addPath(CGPath(roundedRect: CGRect(x: 340, y: y, width: width, height: 26),
                           cornerWidth: 13, cornerHeight: 13, transform: nil))
        ctx.setFillColor(color(0xC3C9F3))
        ctx.fillPath()
    }
    return png(ctx)
}

func png(_ ctx: CGContext) -> Data {
    NSBitmapImageRep(cgImage: ctx.makeImage()!).representation(using: .png, properties: [:])!
}

// app.icns
let iconset = FileManager.default.temporaryDirectory.appendingPathComponent("\(UUID().uuidString).iconset")
try FileManager.default.createDirectory(at: iconset, withIntermediateDirectories: true)
for size in [16, 32, 128, 256, 512] {
    try draw(pixels: size, margin: true).write(to: iconset.appendingPathComponent("icon_\(size)x\(size).png"))
    try draw(pixels: size * 2, margin: true).write(to: iconset.appendingPathComponent("icon_\(size)x\(size)@2x.png"))
}
let iconutil = Process()
iconutil.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
iconutil.arguments = ["-c", "icns", iconset.path, "-o", assets.appendingPathComponent("app.icns").path]
try iconutil.run()
iconutil.waitUntilExit()
try FileManager.default.removeItem(at: iconset)
guard iconutil.terminationStatus == 0 else { fatalError("iconutil failed") }

// app.ico: a directory of PNG images (supported since Windows Vista)
func little(_ value: Int, _ bytes: Int) -> Data { Data((0..<bytes).map { UInt8(value >> (8 * $0) & 255) }) }
let images = [16, 24, 32, 48, 64, 128, 256].map { ($0, draw(pixels: $0, margin: false)) }
var ico = little(0, 2) + little(1, 2) + little(images.count, 2)
var offset = 6 + 16 * images.count
for (size, data) in images {
    ico += little(size % 256, 1) + little(size % 256, 1) + little(0, 2) + little(1, 2) + little(32, 2)
    ico += little(data.count, 4) + little(offset, 4)
    offset += data.count
}
for (_, data) in images { ico += data }
try ico.write(to: assets.appendingPathComponent("app.ico"))

// app.png: window icon at run time, and the picture in README.md
try draw(pixels: 256, margin: true).write(to: assets.appendingPathComponent("app.png"))
