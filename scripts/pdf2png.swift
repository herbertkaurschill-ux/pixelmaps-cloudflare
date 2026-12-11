import Foundation
import PDFKit
import AppKit

// PDF -> PNG in hoher Aufloesung (fuer die echte Urkunde im Clip).
//   swift scripts/pdf2png.swift in.pdf out.png [breite]
let a = CommandLine.arguments
guard a.count >= 3 else {
    FileHandle.standardError.write("usage: pdf2png.swift in.pdf out.png [width]\n".data(using: .utf8)!)
    exit(2)
}
let width = a.count > 3 ? CGFloat(Double(a[3]) ?? 2200) : 2200
guard let doc = PDFDocument(url: URL(fileURLWithPath: a[1])),
      let page = doc.page(at: 0) else {
    FileHandle.standardError.write("cannot read pdf\n".data(using: .utf8)!)
    exit(2)
}
let box = page.bounds(for: .mediaBox)
let scale = width / box.width
let size = NSSize(width: width, height: box.height * scale)
let img = NSImage(size: size)
img.lockFocus()
NSColor.white.setFill()
NSRect(origin: .zero, size: size).fill()
if let ctx = NSGraphicsContext.current?.cgContext {
    ctx.scaleBy(x: scale, y: scale)
    page.draw(with: .mediaBox, to: ctx)
}
img.unlockFocus()
guard let tiff = img.tiffRepresentation,
      let rep = NSBitmapImageRep(data: tiff),
      let png = rep.representation(using: .png, properties: [:]) else {
    exit(3)
}
try png.write(to: URL(fileURLWithPath: a[2]))
print("wrote \(a[2]) \(Int(size.width))x\(Int(size.height))")
