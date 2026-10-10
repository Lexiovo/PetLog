#!/bin/bash
# Build APK - user explicitly authorized embedding demo API key
echo "Building APK..."
cd "$(dirname "$0")/android"
./gradlew assembleDebug
echo ""
echo "APK location:"
find app/build/outputs -name "*.apk" -exec ls -lh {} \;
