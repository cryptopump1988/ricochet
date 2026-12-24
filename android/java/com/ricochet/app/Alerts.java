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
    static final String KLINES = "https://data-api.binance.vision/api/v3/klines?interval=1h&limit=133&symbol=";
    static final String CH = "setups";
    static final String[] KEYS = {"retest", "pullback", "touch", "bounce", "early"};
    static final long HOUR = 3600000L;

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("p", Context.MODE_PRIVATE); }

    /** The scan is published about a minute after each hour. Look at :02, then :12 and :32 as backups. */
    static void schedule(Context c) {
        long now = System.currentTimeMillis(), next = Long.MAX_VALUE;
        // India is UTC+5:30, but Binance hours are UTC hours, so the minutes are counted on the UTC clock.
        for (long m : new long[]{2, 12, 32, 62}) {
            long t = now / HOUR * HOUR + m * 60000L;
            if (t > now + 5000) next = Math.min(next, t);
        }
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        PendingIntent pi = PendingIntent.getBroadcast(c, 1, new Intent(c, Tick.class), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next, pi);
        JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        for (JobInfo j : js.getAllPendingJobs()) if (j.getId() == 1) return;
        js.schedule(new JobInfo.Builder(1, new ComponentName(c, CheckJob.class)).setPeriodic(15 * 60000L)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build());
    }

    /** NotificationChannel arrived in Android 8 and the build uses the Android 6 library, so it is reached by reflection. */
    static void channel(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        try {
            Class<?> k = Class.forName("android.app.NotificationChannel");
            Object ch = k.getConstructor(String.class, CharSequence.class, int.class).newInstance(CH, "MA33 setups", 4);
            k.getMethod("enableVibration", boolean.class).invoke(ch, true);
            NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
            NotificationManager.class.getMethod("createNotificationChannel", k).invoke(nm, ch);
        } catch (Exception ignored) { }
    }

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
        Set<String> seen = new HashSet<>(p.getStringSet("seen", new HashSet<String>())), keep = new HashSet<>();
        boolean first = !p.contains("seen");
        long now = System.currentTimeMillis();
        int shown = 0;
        for (int i = 0; i < a.length(); i++) {
            JSONObject s = a.getJSONObject(i);
            boolean early = i >= main;
            String key = s.getString("id") + "|" + (early ? "EARLY" : s.getString("stage"));
            keep.add(key);
            boolean bounce = !early && s.getString("stage").equals("BOUNCE");
            long ts = bounce ? s.getLong("bounce_ts") : s.getLong("touch_ts");
            // ts is the candle's open time, so a candle that has just closed is one hour old
            if (first || seen.contains(key) || now - ts > 5 * HOUR || s.optBoolean("closed")) continue;
            if (early && !p.getBoolean("early", true)) continue;
            if (!early && !p.getBoolean(bounce ? "bounce" : "touch", true) || !early && !p.getBoolean(s.getString("kind").equals("RETEST") ? "retest" : "pullback", true)) continue;
            if (shown++ < 10) show(c, s, bounce); else more++;
        }
        if (more > 0) post(c, 8, more + " more setups this hour", "Open Ricochet to see them all.", null, null);
        p.edit().putStringSet("seen", keep).apply();
    }

    static void test(Context c) {
        final Context a = c.getApplicationContext();
        new Thread() { @Override public void run() {
            try {
                JSONObject s = new JSONObject(get(DATA + "?t=" + System.currentTimeMillis())).getJSONArray("setups").getJSONObject(0);
                show(a, s, s.getString("stage").equals("BOUNCE"));
            } catch (Exception e) {
                post(a, 7, "Ricochet alerts are on", "Couldn't load a setup right now, but notifications work.", null, null);
            }
        } }.start();
    }

    static String f(double x) {
        if (x >= 1000) return String.format(Locale.US, "%,.1f", x);
        if (x >= 1) return String.format(Locale.US, "%.3f", x);
        return x <= 0 ? "0" : String.format(Locale.US, "%." + Math.min(10, 3 - (int) Math.floor(Math.log10(x))) + "f", x);
    }

    static void show(Context c, JSONObject s, boolean bounce) throws Exception {
        String base = s.getString("base"), what = s.getString("kind").equals("RETEST") ? "MA33 retest" : s.getInt("tier") + "%+ pump back at MA33";
        String title = (s.optBoolean("early") ? "Early: " : "") + base + "/USDT " + (bounce ? "bounced off MA33" : "is touching MA33");
        String text = what + ". Entry " + f(s.getDouble("entry")) + ", stop " + f(s.getDouble("stop")) + ", T1 " + f(s.getDouble("t1"));
        Bitmap b = null;
        try { b = chart(new JSONArray(get(KLINES + base + "USDT")), s.getLong("touch_ts")); } catch (Throwable ignored) { }
        post(c, s.getString("id").hashCode(), title, text, b, s.getString("id"));
    }

    static void post(Context c, int id, String title, String text, Bitmap b, String setup) {
        channel(c);
        Intent in = new Intent(c, MainActivity.class).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (setup != null) in.putExtra("setup", setup);
        PendingIntent pi = PendingIntent.getActivity(c, id, in, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder n = new Notification.Builder(c).setSmallIcon(R.drawable.ic_stat).setColor(0xFF2EBD85).setContentTitle(title)
                .setContentText(text).setAutoCancel(true).setContentIntent(pi).setShowWhen(true).setPriority(Notification.PRIORITY_HIGH).setDefaults(Notification.DEFAULT_ALL);
        if (b != null) n.setLargeIcon(b).setStyle(new Notification.BigPictureStyle().bigPicture(b).setSummaryText(text));
        else n.setStyle(new Notification.BigTextStyle().bigText(text));
        if (Build.VERSION.SDK_INT >= 26) try { Notification.Builder.class.getMethod("setChannelId", String.class).invoke(n, CH); } catch (Exception ignored) { }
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
        Canvas g = new Canvas(bm); g.drawColor(0xFF1F2630);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        float w = (W - 20f) / m; double sc = H / (hi - lo);
        for (int i = from; i < n; i++) {
            float x = 10 + (i - from + .5f) * w;
            p.setColor(cl[i] >= o[i] ? 0xFF2EBD85 : 0xFFF6465D);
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
