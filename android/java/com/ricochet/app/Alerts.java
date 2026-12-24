package com.ricochet.app;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.media.AudioAttributes;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/** Reads the scanner's setups.json and shows a notification, with an MA8/MA33 chart, for each new spot setup. */
final class Alerts {
    static final String DATA = "https://raw.githubusercontent.com/cryptopump1988/ricochet/data/setups.json";
    static final String KLINES = "https://data-api.binance.vision/api/v3/klines?limit=133&interval=";
        static final String[] KEYS = {"t60", "b60", "early", "t15", "b15"};
    static final long HOUR = 3600000L;

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("p", Context.MODE_PRIVATE); }

    /** 15m bounce alerts start switched off, because there are many of them. */
    static boolean on(String key) { return !key.equals("b15"); }

    /** Scans are published about 30 seconds after each quarter hour. Look one minute after it, and again five minutes later. */
    static void schedule(Context c) {
        long now = System.currentTimeMillis(), q = 15 * 60000L, base = now / q * q, next = Long.MAX_VALUE;
        for (long t : new long[]{base + 60000L, base + 6 * 60000L, base + q + 60000L}) if (t > now + 5000) next = Math.min(next, t);
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        PendingIntent pi = PendingIntent.getBroadcast(c, 1, new Intent(c, Tick.class), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        try { am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next, pi); }
        catch (SecurityException e) { am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next, pi); }
        JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        for (JobInfo j : js.getAllPendingJobs()) if (j.getId() == 1) return;
        js.schedule(new JobInfo.Builder(1, new ComponentName(c, CheckJob.class)).setPeriodic(15 * 60000L)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build());
    }

    static String ch(int tf) { return tf == 15 ? "tf15" : "tf60"; }

    static android.net.Uri tone(Context c, int tf) {
        return android.net.Uri.parse("android.resource://" + c.getPackageName() + "/" + (tf == 15 ? R.raw.tone_15m : R.raw.tone_1h));
    }

    static final AudioAttributes AUDIO = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build();

    /**
     * One channel per timeframe, each with its own tone and vibration.
     * NotificationChannel arrived in Android 8 and the build uses the Android 6 library, so it is reached by reflection.
     */
    static void channel(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        try {
            Class<?> k = Class.forName("android.app.NotificationChannel");
            NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
            for (int tf : new int[]{15, 60}) {
                Object ch = k.getConstructor(String.class, CharSequence.class, int.class).newInstance(ch(tf), tf == 15 ? "15 min setups" : "1 hour setups", 4);
                k.getMethod("setSound", android.net.Uri.class, AudioAttributes.class).invoke(ch, tone(c, tf), AUDIO);
                k.getMethod("enableVibration", boolean.class).invoke(ch, true);
                k.getMethod("setVibrationPattern", long[].class).invoke(ch, (Object) vibration(tf));
                NotificationManager.class.getMethod("createNotificationChannel", k).invoke(nm, ch);
            }
            NotificationManager.class.getMethod("deleteNotificationChannel", String.class).invoke(nm, "setups");
        } catch (Exception ignored) { }
    }

    static long[] vibration(int tf) { return tf == 15 ? new long[]{0, 90, 70, 90} : new long[]{0, 400, 150, 400}; }

    static void checkAsync(Context c, final Runnable done) {
        final Context a = c.getApplicationContext();
        new Thread() { @Override public void run() {
            try { check(a); } catch (Throwable ignored) { }
            if (done != null) done.run();
        } }.start();
    }

    static synchronized void check(Context c) throws Exception {
        JSONObject d = new JSONObject(get(DATA + "?t=" + System.currentTimeMillis()));
        JSONArray a = d.getJSONArray("setups"), e = d.getJSONArray("early");
        int main = a.length(), more = 0;
        for (int i = 0; i < e.length(); i++) a.put(e.getJSONObject(i));
        SharedPreferences p = prefs(c);
        Set<String> seen = new HashSet<>(p.getStringSet("seen2", new HashSet<String>())), keep = new HashSet<>();
        boolean first = !p.contains("seen2");
        long now = System.currentTimeMillis();
        int shown = 0;
        for (int i = 0; i < a.length(); i++) {
            JSONObject s = a.getJSONObject(i);
            boolean early = i >= main;
            int tf = s.optInt("tf", 60);
            if (early && tf == 15) continue;
            String key = s.getString("id") + "|" + (early ? "EARLY" : s.getString("stage"));
            keep.add(key);
            boolean bounce = !early && s.getString("stage").equals("BOUNCE");
            // Touch and bounce can arrive together. With bounce alerts off, still report the touch.
            String touchKey = s.getString("id") + "|TOUCH";
            if (bounce) keep.add(touchKey);
            String pref = early ? "early" : (bounce ? "b" : "t") + tf;
            if (bounce && !p.getBoolean(pref, on(pref))) { bounce = false; key = touchKey; pref = "t" + tf; }
            long ts = bounce ? s.getLong("bounce_ts") : s.getLong("touch_ts");
            // ts is the candle's open time, so a candle that has just closed is one candle old
            if (first || seen.contains(key) || now - ts > (tf == 15 ? 75 * 60000L : 5 * HOUR) || s.optBoolean("closed")) continue;
            if (!p.getBoolean(pref, on(pref))) continue;
            if (shown++ < 10) show(c, s, bounce); else more++;
        }
        if (more > 0) post(c, 8, 60, more + " more setups", "Open Ricochet to see them all.", null, null);
        p.edit().putStringSet("seen2", keep).apply();
    }

    /** Shows the newest setup of one timeframe, with that timeframe's tone. */
    static void test(Context c, final int tf) {
        final Context a = c.getApplicationContext();
        new Thread() { @Override public void run() {
            try {
                JSONArray all = new JSONObject(get(DATA + "?t=" + System.currentTimeMillis())).getJSONArray("setups");
                for (int i = 0; i < all.length(); i++) {
                    JSONObject s = all.getJSONObject(i);
                    if (s.optInt("tf", 60) == tf) { show(a, s, s.getString("stage").equals("BOUNCE")); return; }
                }
            } catch (Exception ignored) { }
            post(a, 7, tf, (tf == 15 ? "15 min" : "1 hour") + " alerts are on", "This is the tone you'll hear.", null, null);
        } }.start();
    }

    static String f(double x) {
        if (x >= 1000) return String.format(Locale.US, "%,.1f", x);
        if (x >= 1) return String.format(Locale.US, "%.3f", x);
        return x <= 0 ? "0" : String.format(Locale.US, "%." + Math.min(10, 3 - (int) Math.floor(Math.log10(x))) + "f", x);
    }

    static void show(Context c, JSONObject s, boolean bounce) throws Exception {
        String base = s.getString("base"), what = s.getString("kind").equals("RETEST") ? "MA33 retest" : s.getInt("tier") + "%+ pump back at MA33";
        int tf = s.optInt("tf", 60);
        String title = (tf == 15 ? "15 min: " : "1 hour: ") + (s.optBoolean("early") ? "early, " : "") + base + "/USDT " + (bounce ? "bounced off MA33" : "is touching MA33");
        String text = what + ". Entry " + f(s.getDouble("entry")) + ", stop " + f(s.getDouble("stop")) + ", T1 " + f(s.getDouble("t1"));
        Bitmap b = null;
        try { b = chart(new JSONArray(get(KLINES + (tf == 15 ? "15m" : "1h") + "&symbol=" + base + "USDT")), s.getLong("touch_ts")); } catch (Throwable ignored) { }
        post(c, s.getString("id").hashCode(), tf, title, text, b, s.getString("id"));
    }

    static void post(Context c, int id, int tf, String title, String text, Bitmap b, String setup) {
        channel(c);
        Intent in = new Intent(c, MainActivity.class).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (setup != null) in.putExtra("setup", setup);
        PendingIntent pi = PendingIntent.getActivity(c, id, in, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder n = new Notification.Builder(c).setSmallIcon(R.drawable.ic_stat).setColor(0xFFF0B90B).setContentTitle(title)
                .setContentText(text).setAutoCancel(true).setContentIntent(pi).setShowWhen(true).setPriority(Notification.PRIORITY_HIGH)
                .setGroup("s" + id)   // its own group, so Android never folds alerts together and each tap opens its chart
                .setSound(tone(c, tf), AUDIO).setVibrate(vibration(tf));
        if (b != null) n.setLargeIcon(b).setStyle(new Notification.BigPictureStyle().bigPicture(b).setSummaryText(text));
        else n.setStyle(new Notification.BigTextStyle().bigText(text));
        if (Build.VERSION.SDK_INT >= 26) try { Notification.Builder.class.getMethod("setChannelId", String.class).invoke(n, ch(tf)); } catch (Exception ignored) { }
        ((NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE)).notify(id, n.build());
    }

    static Bitmap chart(JSONArray k, long touch) throws Exception {
        int n = k.length(), from = Math.max(33, n - 100), m = n - from, W = 1000, H = 500;
        double[] o = new double[n], h = new double[n], l = new double[n], cl = new double[n];
        for (int i = 0; i < n; i++) { JSONArray r = k.getJSONArray(i); o[i] = r.getDouble(1); h[i] = r.getDouble(2); l[i] = r.getDouble(3); cl[i] = r.getDouble(4); }
        double[] a = sma(cl, 8), b = sma(cl, 33);
        double lo = 1e18, hi = 0;
        for (int i = from; i < n; i++) { lo = Math.min(lo, Math.min(l[i], b[i])); hi = Math.max(hi, Math.max(h[i], b[i])); }
        double pad = (hi - lo) * .08 + 1e-12; lo -= pad; hi += pad;
        Bitmap bm = Bitmap.createBitmap(W, H, Bitmap.Config.ARGB_8888);
        Canvas g = new Canvas(bm); g.drawColor(0xFF000000);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        float w = (W - 20f) / m; double sc = H / (hi - lo);
        for (int i = from; i < n; i++) {
            float x = 10 + (i - from + .5f) * w;
            p.setColor(cl[i] >= o[i] ? 0xFF0ECB81 : 0xFFF6465D);
            g.drawRect(x - 1, (float) ((hi - h[i]) * sc), x + 1, (float) ((hi - l[i]) * sc) + 1, p);
            g.drawRect(x - w * .34f, (float) ((hi - Math.max(o[i], cl[i])) * sc), x + w * .34f, (float) ((hi - Math.min(o[i], cl[i])) * sc) + 2, p);
        }
        p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(4.5f); p.setStrokeJoin(Paint.Join.ROUND);
        for (int q = 0; q < 2; q++) {
            Path t = new Path(); double[] y = q == 0 ? a : b;
            for (int i = from; i < n; i++) { float x = 10 + (i - from + .5f) * w, v = (float) ((hi - y[i]) * sc); if (i == from) t.moveTo(x, v); else t.lineTo(x, v); }
            p.setColor(q == 0 ? 0xFFF0B90B : 0xFFE040AA); g.drawPath(t, p);
        }
        p.setColor(0xFF5AD8E6);
        for (int i = from; i < n; i++) if (k.getJSONArray(i).getLong(0) == touch) g.drawCircle(10 + (i - from + .5f) * w, (float) ((hi - l[i]) * sc), 18, p);
        p.setStyle(Paint.Style.FILL); p.setTextSize(27);
        p.setColor(0xFFF0B90B); g.drawText("MA8 " + f(a[n - 1]), 18, 36, p);
        p.setColor(0xFFE040AA); g.drawText("MA33 " + f(b[n - 1]), 240, 36, p);
        return bm;
    }

    static double[] sma(double[] c, int n) {
        double[] r = new double[c.length]; double s = 0;
        for (int i = 0; i < c.length; i++) { s += c[i]; if (i >= n) s -= c[i - n]; r[i] = s / Math.min(n, i + 1); }
        return r;
    }

    static String get(String u) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(u).openConnection();
        h.setConnectTimeout(15000); h.setReadTimeout(20000); h.setUseCaches(false);
        BufferedReader r = new BufferedReader(new InputStreamReader(h.getInputStream(), "UTF-8"));
        StringBuilder sb = new StringBuilder(); String x;
        while ((x = r.readLine()) != null) sb.append(x);
        r.close();
        return sb.toString();
    }
}
