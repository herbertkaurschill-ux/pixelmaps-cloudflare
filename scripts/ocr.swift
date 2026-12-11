import Foundation
import AppKit
import Vision

// OCR-Helfer (Apple Vision, offline): prueft, ob Texte im gerenderten Clip
// tatsaechlich sichtbar sind, und gibt Position/Groesse mit aus.
//   swift scripts/ocr.swift bild.png [sprache,...]
let args = CommandLine.arguments
guard args.count > 1 else {
    FileHandle.standardError.write("usage: ocr.swift <image> [langs]\n".data(using: .utf8)!)
    exit(2)
}
let path = args[1]
let langs = args.count > 2
    ? args[2].split(separator: ",").map(String.init)
    : ["de-DE", "en-US", "tr-TR", "ru-RU", "zh-Hans", "hi-IN",
       "es-ES", "it-IT", "fr-FR", "nl-NL", "pl-PL", "pt-PT"]

guard let img = NSImage(contentsOfFile: path),
      let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    FileHandle.standardError.write("cannot read image\n".data(using: .utf8)!)
    exit(2)
}
let W = cg.width, H = cg.height
let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.usesLanguageCorrection = false
req.recognitionLanguages = langs
req.minimumTextHeight = 0.006
let handler = VNImageRequestHandler(cgImage: cg, options: [:])
do { try handler.perform([req]) } catch {
    FileHandle.standardError.write("vision failed: \(error)\n".data(using: .utf8)!)
    exit(3)
}
for obs in (req.results ?? []).sorted(by: { a, b in
    a.boundingBox.maxY > b.boundingBox.maxY
}) {
    guard let top = obs.topCandidates(1).first else { continue }
    let bb = obs.boundingBox
    let x = Int(bb.minX * CGFloat(W))
    let y = Int((1 - bb.maxY) * CGFloat(H))
    let w = Int(bb.width * CGFloat(W))
    let h = Int(bb.height * CGFloat(H))
    print(String(format: "y=%4d x=%4d w=%4d h=%3d  %@", y, x, w, h, top.string))
}
