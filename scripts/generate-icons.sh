#!/bin/bash
# Generate macOS app icons for ClipMind
# This script requires ImageMagick to be installed:
#   brew install imagemagick
#
# Usage:
#   1. Create a 1024x1024 PNG source image named "icon-source.png"
#   2. Run: ./scripts/generate-icons.sh

set -e

SOURCE="icon-source.png"
OUTPUT_DIR="src-tauri/icons"

if [ ! -f "$SOURCE" ]; then
    echo "Error: Source image '$SOURCE' not found."
    echo "Please create a 1024x1024 PNG image named 'icon-source.png' in the project root."
    exit 1
fi

# Check for ImageMagick
if ! command -v convert &> /dev/null; then
    echo "ImageMagick not found. Installing via Homebrew..."
    brew install imagemagick
fi

echo "Generating icons..."

# Generate PNG sizes for macOS
convert "$SOURCE" -resize 16x16 "$OUTPUT_DIR/16x16.png"
convert "$SOURCE" -resize 32x32 "$OUTPUT_DIR/32x32.png"
convert "$SOURCE" -resize 64x64 "$OUTPUT_DIR/64x64.png"
convert "$SOURCE" -resize 128x128 "$OUTPUT_DIR/128x128.png"
convert "$SOURCE" -resize 256x256 "$OUTPUT_DIR/256x256.png"
convert "$SOURCE" -resize 512x512 "$OUTPUT_DIR/512x512.png"
convert "$SOURCE" -resize 1024x1024 "$OUTPUT_DIR/1024x1024.png"

# Generate @2x versions
convert "$SOURCE" -resize 64x64 "$OUTPUT_DIR/16x16@2x.png"
convert "$SOURCE" -resize 128x128 "$OUTPUT_DIR/32x32@2x.png"
convert "$SOURCE" -resize 256x256 "$OUTPUT_DIR/64x64@2x.png"
convert "$SOURCE" -resize 512x512 "$OUTPUT_DIR/128x128@2x.png"
convert "$SOURCE" -resize 1024x1024 "$OUTPUT_DIR/256x256@2x.png"
convert "$SOURCE" -resize 2048x2048 "$OUTPUT_DIR/512x512@2x.png"

# Generate ICNS for macOS (requires icns utils)
if command -v iconutil &> /dev/null; then
    mkdir -p "$OUTPUT_DIR/clipmind.iconset"
    cp "$OUTPUT_DIR/16x16@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_16x16@2x.png"
    cp "$OUTPUT_DIR/32x32@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_16x16@2x 1.png"
    cp "$OUTPUT_DIR/32x32@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_32x32@2x.png"
    cp "$OUTPUT_DIR/64x64@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_32x32@2x 1.png"
    cp "$OUTPUT_DIR/128x128@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_128x128@2x.png"
    cp "$OUTPUT_DIR/256x256@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_128x128@2x 1.png"
    cp "$OUTPUT_DIR/256x256@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_256x256@2x.png"
    cp "$OUTPUT_DIR/512x512@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_256x256@2x 1.png"
    cp "$OUTPUT_DIR/512x512@2x.png" "$OUTPUT_DIR/clipmind.iconset/icon_512x512@2x.png"
    cp "$OUTPUT_DIR/1024x1024.png" "$OUTPUT_DIR/clipmind.iconset/icon_512x512@2x 1.png"

    iconutil -c icns "$OUTPUT_DIR/clipmind.iconset" -o "$OUTPUT_DIR/icon.icns"
    rm -rf "$OUTPUT_DIR/clipmind.iconset"
    echo "Generated icon.icns"
fi

# Generate ICO for Windows (if sips available, fallback to PNG)
if command -v sips &> /dev/null; then
    # Create ICO from PNG sequence
    sips -s format ico "$OUTPUT_DIR/256x256.png" --out "$OUTPUT_DIR/icon.ico" 2>/dev/null || true
fi

echo "Icon generation complete!"
echo "Generated files in $OUTPUT_DIR:"
ls -la "$OUTPUT_DIR"
