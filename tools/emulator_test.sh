#!/bin/bash
# Installs the APK on an emulator, opens it, sends a test alert, taps it and saves screenshots.
mkdir -p out; P=com.ricochet.app
shot(){ adb exec-out screencap -p > out/$1.png; }
adb install docs/Ricochet.apk | tee out/log.txt
adb shell pm grant $P android.permission.POST_NOTIFICATIONS
adb logcat -c
adb shell am start -W -n $P/.MainActivity >> out/log.txt; sleep 25; shot 1-home
SIZE=$(adb shell wm size | grep -oE '[0-9]+x[0-9]+' | tail -1); W=${SIZE%x*}; H=${SIZE#*x}
tap(){ adb shell input tap $((W*$1/100)) $((H*$2/100)); }
tap 25 11; sleep 4; shot 2-15min; tap 90 94; sleep 3; shot 3-alerts
find_tap(){ for i in 1 2 3; do adb shell uiautomator dump /sdcard/u.xml >/dev/null; adb pull -q /sdcard/u.xml out/u.xml; b=$(grep -oE "text=\"$1\"[^>]*bounds=\"\[[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+\]" out/u.xml | grep -oE '[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+' | head -1 | tr -c '0-9\n' ' '); set -- "$1" $b; [ -n "$5" ] && { adb shell input tap $((($2+$4)/2)) $((($3+$5)/2)); return; }; sleep 2; done; echo "not found: $1" >> out/log.txt; }
find_tap "Test 15 min"; sleep 7; find_tap "Test 1 hour"; sleep 7
adb shell dumpsys notification --noredact | grep -E "NotificationChannel\{.*tf(15|60)" | sort -u | head > out/channels.txt
adb shell cmd statusbar expand-notifications; sleep 3; shot 4-notification
adb shell dumpsys notification --noredact | grep -A25 "pkg=$P" | head -60 > out/notif.txt
adb shell uiautomator dump /sdcard/u.xml >/dev/null; adb pull -q /sdcard/u.xml out/shade.xml
n=$(grep -oE 'text="1[^"]*USDT (bounced|is touching)[^"]*"[^>]*bounds="\[[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+\]"' out/shade.xml | grep -oE '[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+' | head -1 | tr -c '0-9\n' ' ')
set -- $n; [ -n "$4" ] && adb shell input tap $((($1+$3)/2)) $((($2+$4)/2)); sleep 12; shot 5-tapped
adb shell input keyevent BACK; sleep 2; shot 6-back
adb shell dumpsys alarm | grep -A4 $P | head -20 > out/alarm.txt
adb logcat -d | grep -E "AndroidRuntime|FATAL|chromium.*CONSOLE" > out/crash.txt || true
