package com.ricochet.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class Tick extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent i) {
        Alerts.schedule(c);
        final PendingResult r = goAsync();
        Alerts.checkAsync(c, new Runnable() { @Override public void run() { r.finish(); } });
    }
}
