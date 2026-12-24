#!/bin/bash
# Builds docs/Ricochet.apk. Needs: aapt, javac, dalvik-exchange, zipalign, apksigner, android-23 platform jar.
# KEYSTORE must stay the same between versions so updates install over the old app. It is never committed.
set -e
cd "$(dirname "$0")/.."
AJ=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}; B=$(mktemp -d); mkdir -p $B/gen $B/cls $B/assets
cp -r docs/index.html docs/app.js docs/rules.js docs/backtest.json docs/icon.png docs/lib $B/assets/
aapt package -f -m -J $B/gen -M android/AndroidManifest.xml -S android/res -A $B/assets -I $AJ -F $B/a.apk
javac -nowarn -source 8 -target 8 -bootclasspath $AJ -d $B/cls $(find $B/gen android/java -name '*.java')
dalvik-exchange --dex --min-sdk-version=24 --output=$B/classes.dex $B/cls
(cd $B && aapt add a.apk classes.dex >/dev/null)
zipalign -f -p 4 $B/a.apk $B/b.apk
apksigner sign --ks "$KEYSTORE" --ks-pass env:KEYPASS --min-sdk-version 24 --out docs/Ricochet.apk $B/b.apk
apksigner verify --min-sdk-version 24 docs/Ricochet.apk && ls -la docs/Ricochet.apk
