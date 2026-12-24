package com.ricochet.app;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/** Shows the hosted Ricochet page, so screen changes arrive without reinstalling. */
public class MainActivity extends Activity {
    static final String SITE = "https://cryptopump1988.github.io/ricochet/";
    static final String LOCAL = "file:///android_asset/index.html";
    private WebView web;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        web.setBackgroundColor(0xFF181A20);
        web.setOverScrollMode(WebView.OVER_SCROLL_NEVER);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setTextZoom(100);
        web.addJavascriptInterface(new Bridge(), "RicochetApp");
        web.setWebViewClient(new WebViewClient() {
            // Android 7+ method; the build library is Android 6, so no @Override here
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                String u = r.getUrl().toString();
                if (u.startsWith(SITE) || u.startsWith("file:///android_asset/")) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl())); } catch (Exception ignored) { }
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) fallback(v, r);
            }

            @Override
            public void onReceivedHttpError(WebView v, WebResourceRequest r, android.webkit.WebResourceResponse e) {
                if (r.isForMainFrame()) fallback(v, r);
            }
        });
        setContentView(web);
        web.loadUrl(SITE + hash(getIntent()));
        Alerts.channel(this);
        Alerts.schedule(this);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != 0)
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1);
        Alerts.checkAsync(this, null);
    }

    /** If the hosted page can't open, use the copy inside the app. */
    private void fallback(WebView v, WebResourceRequest r) {
        if (!r.getUrl().toString().startsWith(SITE)) return;
        String f = r.getUrl().getEncodedFragment();
        v.loadUrl(LOCAL + (f == null ? "" : "#" + f));
    }

    private static String hash(Intent i) {
        String id = i == null ? null : i.getStringExtra("setup");
        return id == null ? "" : "#s=" + Uri.encode(id);
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        String h = hash(i);
        if (h.isEmpty()) return;
        web.evaluateJavascript("location.hash=''; loadSetups().then(function(){location.hash='" + h.substring(1) + "'})", null);
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("(function(){var s=document.getElementById('sh'),c=document.getElementById('ch');"
                + "if(s&&!s.hidden){s.hidden=true;return 1}if(c&&!c.hidden){document.getElementById('back').click();return 1}return 0})()", new android.webkit.ValueCallback<String>() {
            @Override public void onReceiveValue(String v) { if (!"1".equals(v)) moveTaskToBack(true); }
        });
    }

    @Override
    protected void onPause() { super.onPause(); web.onPause(); }

    @Override
    protected void onResume() { super.onResume(); web.onResume(); }

    private class Bridge {
        @JavascriptInterface
        public String prefs() {
            SharedPreferences p = Alerts.prefs(MainActivity.this);
            StringBuilder sb = new StringBuilder("{");
            for (String k : Alerts.KEYS) sb.append(sb.length() > 1 ? "," : "").append('"').append(k).append("\":").append(p.getBoolean(k, true));
            return sb.append("}").toString();
        }

        @JavascriptInterface
        public void setPref(String k, boolean v) {
            for (String x : Alerts.KEYS) if (x.equals(k)) Alerts.prefs(MainActivity.this).edit().putBoolean(k, v).apply();
        }

        @JavascriptInterface
        public void test() { Alerts.test(MainActivity.this); }

        @JavascriptInterface
        public void battery() {
            try {
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
            } catch (Exception ignored) { }
        }
    }
}
