import AppKit
let html = try String(contentsOfFile: "Liquidify.html", encoding: .utf8)
let encoded = html.components(separatedBy: "svg+xml;base64,")[1].components(separatedBy: "\"")[0]
let logo = NSImage(data: Data(base64Encoded: encoded)!)!
for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let n = size*scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:n,pixelsHigh:n,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)
        let t = NSAffineTransform()
        t.scale(by: CGFloat(n)/1024)
        t.concat()
        let shape = NSBezierPath(roundedRect:NSRect(x:100,y:100,width:824,height:824),xRadius:185,yRadius:185)
        NSGradient(starting:NSColor(red:0.07,green:0.23,blue:0.44,alpha:1),ending:NSColor(red:0.02,green:0.07,blue:0.16,alpha:1))!.draw(in:shape,angle:-90)
        logo.draw(in:NSRect(x:272,y:212,width:480,height:600))
        NSGraphicsContext.current = nil
        let suffix = scale == 2 ? "@2x" : ""
        let name = "icon_\(size)x\(size)\(suffix).png"
        try bitmap.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:CommandLine.arguments[1]+"/"+name))
    }
}
func sizeBytes(_ n: Int) -> Data {
    var value = UInt32(n).bigEndian
    return withUnsafeBytes(of: &value) { Data($0) }
}
var payload = Data()
for (code, name) in [("icp4","16x16"),("icp5","32x32"),("ic11","16x16@2x"),("ic12","32x32@2x"),("ic07","128x128"),("ic13","128x128@2x"),("ic08","256x256"),("ic14","256x256@2x"),("ic09","512x512"),("ic10","512x512@2x")] {
    let png = try Data(contentsOf: URL(fileURLWithPath:CommandLine.arguments[1]+"/icon_"+name+".png"))
    payload += Data(code.utf8) + sizeBytes(png.count+8) + png
}
try (Data("icns".utf8) + sizeBytes(payload.count+8) + payload).write(to:URL(fileURLWithPath:CommandLine.arguments[2]))
