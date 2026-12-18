#!/bin/bash
set -euo pipefail
work=$(cd "$1" && pwd)
src=$work/whisper.cpp-1.9.4
libs=$work/build
if [[ ! -e "$src/CMakeLists.txt" ]]; then
  curl -fsSL https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.9.4 | tar -xz -C "$work"
fi
cmake -S "$src" -B "$libs" -DCMAKE_C_FLAGS="-ffile-prefix-map=$work=." -DCMAKE_CXX_FLAGS="-ffile-prefix-map=$work=." -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0 -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DGGML_METAL=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=OFF -DWHISPER_BUILD_SERVER=OFF
cmake --build "$libs" --target whisper -j 5
app="$work/Liquidify.app/Contents"
res="$app/Resources"
mkdir -p "$app/MacOS" "$res"
clang++ -O2 -std=c++17 -fobjc-arc -mmacosx-version-min=14.0 -I"$src/include" -I"$src/ggml/include" mac/main.mm "$libs/src/libwhisper.a" "$libs"/ggml/src/*.a "$libs"/ggml/src/ggml-blas/*.a -framework Cocoa -framework CFNetwork -framework Accelerate -o "$app/MacOS/Liquidify"
strip -x "$app/MacOS/Liquidify"
cat > "$app/Info.plist" <<'PLIST'
<plist version="1.0"><dict>
<key>CFBundleIconFile</key><string>Logo.icns</string>
<key>CFBundleIdentifier</key><string>com.tylergk34.liquidify</string>
<key>CFBundleName</key><string>Liquidify</string>
<key>CFBundleExecutable</key><string>Liquidify</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.1.0</string>
<key>CFBundleVersion</key><string>110</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
</dict></plist>
PLIST
mkdir -p "$work/Logo.iconset"
swift -module-cache-path "$work/swift-cache" mac/icon.swift "$work/Logo.iconset" "$res/Logo.icns"
cp Liquidify.html "$res/"
cp "$src/LICENSE" "$res/whisper.cpp-LICENSE"
cp mac/Whisper-LICENSE "$res/"
for model in ggml-base.en.bin ggml-small.en.bin; do
  cp -c "${LIQUIDIFY_MODEL_DIR:-$HOME/.liquidify/models}/$model" "$res/$model"
done
codesign --force --sign - "$work/Liquidify.app"
codesign --verify --strict "$work/Liquidify.app"
