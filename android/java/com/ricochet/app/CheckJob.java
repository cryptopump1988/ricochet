package com.ricochet.app;

import android.app.job.JobParameters;
import android.app.job.JobService;

public class CheckJob extends JobService {
    @Override
    public boolean onStartJob(final JobParameters p) {
        Alerts.schedule(this);
        Alerts.checkAsync(this, new Runnable() { @Override public void run() { jobFinished(p, false); } });
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters p) { return true; }
}
