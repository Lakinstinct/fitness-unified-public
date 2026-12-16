package app.fitnessunified;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.location.Location;
import android.location.LocationListener;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.location.LocationManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import androidx.core.app.NotificationCompat;
import androidx.core.content.ContextCompat;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import java.io.File;
import java.io.FileWriter;
import java.util.ArrayDeque;
import java.util.List;
import java.util.Locale;
import org.json.JSONObject;

/**
 * Keeps the GPS track of a cardio recording while the app is in the background, and holds it until
 * the page drains it. The phone is the recorder; nothing here talks to a server.
 *
 * Android freezes a WebView as soon as the screen goes off, so positions taken by the page would
 * stop exactly when a run starts. This service is the fix, the same shape openGym's rest timer
 * uses: a foreground service with a notification, an explicit type, and no Google Play Services
 * dependency, so it works on a phone without them.
 */
public class RecordingService extends Service implements LocationListener {

    static final String ACTION_START = "app.fitnessunified.recorder.START";
    static final String ACTION_PAUSE = "app.fitnessunified.recorder.PAUSE";
    static final String ACTION_RESUME = "app.fitnessunified.recorder.RESUME";
    static final String ACTION_STOP = "app.fitnessunified.recorder.STOP";
    static final String ACTION_SET_AUTO_PAUSE = "app.fitnessunified.recorder.SET_AUTO_PAUSE";
    static final String EXTRA_TYPE = "type";
    static final String EXTRA_AUTO_PAUSE = "autoPause";
    static final String EXTRA_AUTO_PAUSE_DELAY = "autoPauseDelaySeconds";
    static final String ACTION_SET_ANNOUNCEMENTS = "app.fitnessunified.recorder.SET_ANNOUNCEMENTS";
    static final String EXTRA_ANNOUNCEMENTS_JSON = "announcementsJson";
    static final String EXTRA_COUNTDOWN_SECONDS = "countdownSeconds";
    static final String EXTRA_COUNTDOWN_CUE = "countdownCue";
    static final String EXTRA_COUNTDOWN_START_CUE = "countdownStartCue";
    static final String EXTRA_COUNTDOWN_VOICE = "countdownVoice";
    static final String EXTRA_COUNTDOWN_LANGUAGE = "countdownLanguage";

    private static final String CHANNEL = "recording";
    private static final int NOTIFICATION_ID = 4711;
    // A fix this poor is not worth the metres it adds to the distance.
    private static final float MAX_ACCURACY_M = 50f;
    // The shortest movement counted as distance, so a stationary phone does not creep.
    private static final float MIN_STEP_M = 1.5f;

    // One recording at a time, and the page reads it from another thread: everything below is
    // guarded by LOCK.
    private static final Object LOCK = new Object();
    private static final ArrayDeque<JSObject> pending = new ArrayDeque<>();
    private static int pointCount = 0;
    private static double distanceM = 0;
    private static long startedAt = 0;
    private static long pausedAt = 0;
    private static long pausedTotalMs = 0;
    private static boolean recording = false;
    private static boolean paused = false;
    // True when the pause above was the detector's doing rather than the user's, so the page can
    // say "Auto-paused" and the detector, not the user, is the one that starts the recording again.
    private static boolean autoPaused = false;
    private static boolean autoPauseEnabled = false;
    private static long autoPauseDelayMs = AutoPauseDetector.DEFAULT_PAUSE_DELAY_MILLIS;
    private static AutoPauseDetector detector = null;
    // Spoken progress announcements. The page supplies every localized string; see AnnouncementState.
    private static AnnouncementState announcements = null;
    // Set when the track restarts, so the next fix seeds a new segment instead of adding the jump.
    private static boolean newSegment = false;
    // The start countdown. The service runs throughout it so a frozen WebView cannot stall it, and
    // every fix during it is dropped: the recording has not begun.
    private static boolean warmingUp = false;
    private static long warmUpEndsAt = 0;
    private static int countdownSeconds = 0;
    private static int lastCueSpoken = -1;
    private static String countdownCue = "";
    private static String countdownStartCue = "";
    private static boolean countdownVoice = true;
    private static String countdownLanguage = "";
    private static Handler ticker = null;
    private final Runnable tickTask = new Runnable() {
        @Override public void run() {
            tick();
        }
    };
    private static String type = "run";
    private static Location last = null;
    // The last reading from a paired strap, carried on the points taken after it.
    private static volatile int currentBpm = 0;
    // The ride's sensors, carried on the points taken after each reading.
    private static volatile int currentWatts = 0;
    private static volatile int currentRpm = 0;
    // The barometer, when the phone has one: altitude changes are far better than GPS altitude for
    // elevation gain, and the climb and descent are accumulated with a noise gate.
    private static final Barometer.Gain elevation = new Barometer.Gain(Barometer.DEFAULT_GATE_METERS);
    private static SensorManager sensors = null;
    private static Sensor pressure = null;
    private static SensorEventListener pressureListener = null;
    private static volatile double baroAltitude = Double.NaN;
    private static volatile double baroPressure = Double.NaN;
    private static long stepTotal = 0;
    private static double gainM = 0;
    private static double lossM = 0;
    // Steps during the recording, from the phone's step counter. Needs the activity-recognition
    // permission on Android 10 and later; without it the recording simply has no step count.
    private static final StepCounter steps = new StepCounter();
    private static Sensor stepSensor = null;
    private static SensorEventListener stepListener = null;
    private static File spool = null;

    @Override
    public void onCreate() {
        super.onCreate();
        spool = new File(getFilesDir(), "recording-points.jsonl");
        sensors = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        pressure = sensors == null ? null : sensors.getDefaultSensor(Sensor.TYPE_PRESSURE);
        stepSensor = sensors == null ? null : sensors.getDefaultSensor(Sensor.TYPE_STEP_COUNTER);
        stepListener = new SensorEventListener() {
            @Override public void onSensorChanged(SensorEvent event) {
                if (event.values == null || event.values.length == 0) return;
                long counted = steps.feed((long) event.values[0]);
                synchronized (LOCK) { stepTotal = counted; }
            }
            @Override public void onAccuracyChanged(Sensor sensor, int accuracy) { }
        };
        pressureListener = new SensorEventListener() {
            @Override public void onSensorChanged(SensorEvent event) {
                if (event.values == null || event.values.length == 0) return;
                double hPa = event.values[0];
                double altitude = Barometer.altitudeMeters(hPa);
                if (Double.isNaN(altitude)) return;
                baroPressure = hPa;
                baroAltitude = altitude;
                synchronized (LOCK) {
                    elevation.feed(altitude);
                    gainM = elevation.gainMeters();
                    lossM = elevation.lossMeters();
                }
            }
            @Override public void onAccuracyChanged(Sensor sensor, int accuracy) { }
        };
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? null : intent.getAction();
        if (ACTION_START.equals(action)) {
            synchronized (LOCK) {
                if (recording) return START_NOT_STICKY;
                type = intent.getStringExtra(EXTRA_TYPE) == null ? "run" : intent.getStringExtra(EXTRA_TYPE);
                autoPauseEnabled = intent.getBooleanExtra(EXTRA_AUTO_PAUSE, autoPauseEnabled);
                autoPauseDelayMs = delayFrom(intent, autoPauseDelayMs);
                pending.clear();
                pointCount = 0;
                distanceM = 0;
                pausedTotalMs = 0;
                paused = false;
                autoPaused = false;
                last = null;
                startedAt = System.currentTimeMillis();
                detector = new AutoPauseDetector(autoPauseEnabled, autoPauseDelayMs);
                detector.reset(startedAt);
                announcements = parseAnnouncements(intent.getStringExtra(EXTRA_ANNOUNCEMENTS_JSON));
                newSegment = true;
                recording = true;
                countdownSeconds = clampCountdown(intent.getIntExtra(EXTRA_COUNTDOWN_SECONDS, 0));
                countdownCue = intent.getStringExtra(EXTRA_COUNTDOWN_CUE) == null
                        ? "" : intent.getStringExtra(EXTRA_COUNTDOWN_CUE);
                countdownStartCue = intent.getStringExtra(EXTRA_COUNTDOWN_START_CUE) == null
                        ? "" : intent.getStringExtra(EXTRA_COUNTDOWN_START_CUE);
                countdownVoice = intent.getBooleanExtra(EXTRA_COUNTDOWN_VOICE, true);
                countdownLanguage = intent.getStringExtra(EXTRA_COUNTDOWN_LANGUAGE) == null
                        ? "" : intent.getStringExtra(EXTRA_COUNTDOWN_LANGUAGE);
                lastCueSpoken = -1;
                warmingUp = countdownSeconds > 0;
                if (warmingUp) {
                    // The recording clock has not started yet: it starts when the countdown ends.
                    startedAt = 0;
                    warmUpEndsAt = System.currentTimeMillis() + countdownSeconds * 1000L;
                    detector.reset(System.currentTimeMillis());
                } else {
                    warmUpEndsAt = 0;
                }
                try { new FileWriter(spool, false).close(); } catch (Exception ignored) { }
            }
            startInForeground();
            listen();
            listenToBarometer();
            listenToSteps();
            startTicker();
            return START_NOT_STICKY;
        }
        if (ACTION_PAUSE.equals(action)) {
            synchronized (LOCK) {
                if (recording && !paused) {
                    paused = true;
                    autoPaused = false;
                    warmingUp = false;
                    pausedAt = System.currentTimeMillis();
                    last = null;
                    if (detector != null) detector.reset(null);
                }
            }
            notifyState();
            return START_NOT_STICKY;
        }
        if (ACTION_RESUME.equals(action)) {
            synchronized (LOCK) {
                if (recording && paused) {
                    paused = false;
                    autoPaused = false;
                    if (pausedAt > 0) pausedTotalMs += System.currentTimeMillis() - pausedAt;
                    pausedAt = 0;
                    last = null;
                    if (detector != null) detector.reset(System.currentTimeMillis());
                }
            }
            notifyState();
            return START_NOT_STICKY;
        }
        if (ACTION_SET_AUTO_PAUSE.equals(action)) {
            synchronized (LOCK) {
                autoPauseEnabled = intent.getBooleanExtra(EXTRA_AUTO_PAUSE, autoPauseEnabled);
                autoPauseDelayMs = delayFrom(intent, autoPauseDelayMs);
                if (detector == null || detector.isEnabled() != autoPauseEnabled) {
                    detector = new AutoPauseDetector(autoPauseEnabled, autoPauseDelayMs);
                    detector.reset(paused ? null : System.currentTimeMillis());
                }
                // Turning auto-pause off while it is holding the recording paused gives it back.
                if (!autoPauseEnabled && paused && autoPaused) {
                    paused = false;
                    autoPaused = false;
                    if (pausedAt > 0) pausedTotalMs += System.currentTimeMillis() - pausedAt;
                    pausedAt = 0;
                    last = null;
                }
            }
            notifyState();
            return START_NOT_STICKY;
        }
        if (ACTION_SET_ANNOUNCEMENTS.equals(action)) {
            synchronized (LOCK) {
                announcements = parseAnnouncements(intent.getStringExtra(EXTRA_ANNOUNCEMENTS_JSON));
            }
            return START_NOT_STICKY;
        }
        if (ACTION_STOP.equals(action)) {
            stopListening();
            synchronized (LOCK) {
                if (recording && paused && pausedAt > 0) pausedTotalMs += System.currentTimeMillis() - pausedAt;
                paused = false;
                autoPaused = false;
                warmingUp = false;
                countdownSeconds = 0;
                recording = false;
                pausedAt = 0;
                last = null;
                detector = null;
                announcements = null;
                newSegment = false;
                elevation.reset();
                steps.reset();
                stepTotal = 0;
                gainM = 0;
                lossM = 0;
                baroAltitude = Double.NaN;
                baroPressure = Double.NaN;
            }
            stopTicker();
            stopBarometer();
            stopSteps();
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) stopForeground(STOP_FOREGROUND_REMOVE);
            else stopForeground(true);
            stopSelf();
            return START_NOT_STICKY;
        }
        return START_NOT_STICKY;
    }

    private void startInForeground() {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, getString(R.string.recording_channel_name),
                    NotificationManager.IMPORTANCE_LOW);
            ch.setDescription(getString(R.string.recording_channel_desc));
            nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(this, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(this, 0, open,
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.M ? PendingIntent.FLAG_IMMUTABLE : 0);
        Notification n = new NotificationCompat.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_dumbbell)
                .setContentTitle(getString(R.string.recording_notification_title))
                .setContentText(getString(R.string.recording_notification_text))
                .setOngoing(true)
                .setContentIntent(pi)
                .setOnlyAlertOnce(true)
                .build();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIFICATION_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
        } else {
            startForeground(NOTIFICATION_ID, n);
        }
    }

    private void notifyState() {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        boolean p;
        boolean auto;
        synchronized (LOCK) { p = paused; auto = autoPaused; }
        boolean warming;
        synchronized (LOCK) { warming = warmingUp; }
        int title = warming ? R.string.recording_notification_counting_down
                : (!p ? R.string.recording_notification_title
                : (auto ? R.string.recording_notification_auto_paused : R.string.recording_notification_paused));
        NotificationCompat.Builder b = new NotificationCompat.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat_dumbbell)
                .setContentTitle(getString(title))
                .setContentText(getString(R.string.recording_notification_text))
                .setOngoing(true)
                .setOnlyAlertOnce(true);
        nm.notify(NOTIFICATION_ID, b.build());
    }

    private void listen() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION)
                != PackageManager.PERMISSION_GRANTED) return;
        LocationManager lm = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
        if (lm == null) return;
        try {
            lm.requestLocationUpdates(LocationManager.GPS_PROVIDER, 1000L, 0f, this);
            // Network fixes fill the gaps indoors and at the start of a run, at lower accuracy.
            lm.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 5000L, 0f, this);
        } catch (Exception ignored) {
            // No provider: the recording still runs, with no points, and the page sees that.
        }
    }

    /** Starts the pressure sensor, when the phone has one. No permission is needed for it. */
    private void listenToBarometer() {
        if (sensors == null || pressure == null || pressureListener == null) return;
        try {
            sensors.registerListener(pressureListener, pressure, SensorManager.SENSOR_DELAY_NORMAL);
        } catch (Exception ignored) { }
    }

    /** Starts the step counter when the phone has one and the permission is granted. */
    private void listenToSteps() {
        if (sensors == null || stepSensor == null || stepListener == null) return;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q
                && ContextCompat.checkSelfPermission(this, Manifest.permission.ACTIVITY_RECOGNITION)
                != PackageManager.PERMISSION_GRANTED) {
            return;
        }
        try {
            sensors.registerListener(stepListener, stepSensor, SensorManager.SENSOR_DELAY_NORMAL);
        } catch (Exception ignored) { }
    }

    private void stopSteps() {
        if (sensors == null || stepListener == null) return;
        try {
            sensors.unregisterListener(stepListener);
        } catch (Exception ignored) { }
    }

    private void stopBarometer() {
        if (sensors == null || pressureListener == null) return;
        try {
            sensors.unregisterListener(pressureListener);
        } catch (Exception ignored) { }
    }

    private void stopListening() {
        LocationManager lm = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
        if (lm == null) return;
        try { lm.removeUpdates(this); } catch (Exception ignored) { }
    }

    @Override
    public void onLocationChanged(Location location) {
        if (location == null) return;
        boolean notify = false;
        synchronized (LOCK) {
            if (!recording) return;
            // During the start countdown the GPS runs so the first fix is a good one, but every fix
            // is dropped: the recording has not begun, and nothing is stored.
            if (warmingUp) return;
            // The detector judges every fix, coarse ones included: it has its own accuracy limit,
            // and a run of coarse fixes must not be able to fake a stop or a start.
            if (detector != null && autoPauseEnabled) {
                AutoPauseDetector.Sample sample = new AutoPauseDetector.Sample(
                        location.getTime(),
                        location.getLatitude(),
                        location.getLongitude(),
                        location.hasSpeed() ? Double.valueOf(location.getSpeed()) : null,
                        location.hasAccuracy() ? Double.valueOf(location.getAccuracy()) : null);
                AutoPauseDetector.Transition transition = paused
                        ? (autoPaused ? detector.onAutoPausedPoint(sample) : AutoPauseDetector.Transition.NONE)
                        : detector.onActivePoint(sample);
                if (transition == AutoPauseDetector.Transition.AUTO_PAUSE) {
                    paused = true;
                    autoPaused = true;
                    // Back-dated to when movement stopped, so the stillness delay is not counted as
                    // recorded time. Endurain's recorder does the same.
                    Long stoppedAt = detector.getLastMovementAtMillis();
                    long now = System.currentTimeMillis();
                    pausedAt = stoppedAt == null ? now : Math.min(stoppedAt, now);
                    last = null;
                    notify = true;
                    speakTransition(true);
                } else if (transition == AutoPauseDetector.Transition.AUTO_RESUME) {
                    paused = false;
                    autoPaused = false;
                    long now = System.currentTimeMillis();
                    if (pausedAt > 0) pausedTotalMs += now - pausedAt;
                    pausedAt = 0;
                    // A new track segment: the fix that resumes the recording is kept, without a
                    // jump in distance.
                    last = null;
                    newSegment = true;
                    notify = true;
                    speakTransition(false);
                }
            }
            boolean recordPoint = !paused
                    && !(location.hasAccuracy() && location.getAccuracy() > MAX_ACCURACY_M);
            if (recordPoint) {
                JSObject p = new JSObject();
                p.put("t", location.getTime());
                p.put("lat", location.getLatitude());
                p.put("lon", location.getLongitude());
                if (location.hasAltitude()) p.put("alt", location.getAltitude());
                if (location.hasSpeed()) p.put("speed", location.getSpeed());
                if (location.hasAccuracy()) p.put("acc", location.getAccuracy());
                if (currentBpm > 0) p.put("hr", currentBpm);
                if (currentWatts > 0) p.put("power", currentWatts);
                if (currentRpm > 0) p.put("cadence", currentRpm);
                if (stepTotal > 0) p.put("steps", stepTotal);
                if (!Double.isNaN(baroAltitude)) {
                    p.put("baroAlt", Math.round(baroAltitude * 10d) / 10d);
                    p.put("pressure", Math.round(baroPressure * 10d) / 10d);
                }
                p.put("provider", location.getProvider());
                if (last != null) {
                    float d = last.distanceTo(location);
                    if (d >= MIN_STEP_M) distanceM += d;
                }
                last = location;
                pointCount++;
                pending.add(p);
                appendSpool(p);
                speak(AnnouncementScheduler.onFix(announcements, location.getLatitude(),
                        location.getLongitude(), (int) elapsedSecondsLocked(), newSegment));
                newSegment = false;
            }
        }
        if (notify) notifyState();
    }

    /** Called by the heart-rate plugin for every measurement it receives. */
    static void noteHeartRate(int bpm) {
        currentBpm = bpm;
    }

    /** Called by the sensor plugin for every power reading; 0 when the sensor goes away. */
    static void notePower(int watts) {
        currentWatts = watts;
    }

    /** Called by the sensor plugin for every cadence reading; 0 when the sensor goes away. */
    static void noteCadence(int rpm) {
        currentRpm = rpm;
    }

    /** A copy of every point on disk, so a killed process does not lose the run. */
    private void appendSpool(JSObject p) {
        if (spool == null) return;
        try (FileWriter w = new FileWriter(spool, true)) {
            w.write(p.toString());
            w.write('\n');
        } catch (Exception ignored) { }
    }

    @Override public void onProviderEnabled(String provider) { }
    @Override public void onProviderDisabled(String provider) { }
    @Override public void onStatusChanged(String provider, int status, Bundle extras) { }

    @Override
    public IBinder onBind(Intent intent) { return null; }

    /** Recording time in whole seconds, with paused stretches excluded. Caller holds LOCK. */
    private long elapsedSecondsLocked() {
        long now = System.currentTimeMillis();
        if (startedAt == 0) return 0;
        long pausedSoFar = pausedTotalMs + (paused && pausedAt > 0 ? now - pausedAt : 0);
        return Math.max(0, (now - startedAt - pausedSoFar) / 1000L);
    }

    /** Reads the announcement configuration the page sent, or null when there is none. */
    private static AnnouncementState parseAnnouncements(String json) {
        if (json == null || json.isEmpty()) return null;
        try {
            return AnnouncementState.fromJson(new JSONObject(json));
        } catch (Exception e) {
            return null;
        }
    }

    /** Speaks the pause or resume line, if the page supplied one. Caller holds LOCK. */
    private void speakTransition(boolean autoPaused) {
        AnnouncementState state = announcements;
        if (state == null || !state.enabled) return;
        String text = state.transitionMessage(autoPaused);
        if (text != null) speakOne(state, text);
    }

    /** Speaks a list of lines the scheduler produced. Caller holds LOCK. */
    private void speak(List<String> lines) {
        if (lines == null || lines.isEmpty()) return;
        AnnouncementState state = announcements;
        if (state == null) return;
        for (String line : lines) speakOne(state, line);
    }

    private void speakOne(AnnouncementState state, String text) {
        if (text == null || text.trim().isEmpty()) return;
        try {
            // openGym's own voice path: it queues lines rather than interrupting, and ducks other
            // audio while it speaks, which is what a runner with music wants.
            SpeechCue.speak(this, text, state.languageTag, 1.0f, 1.0f, null, false);
        } catch (Exception ignored) {
            // No speech engine on the phone: the recording carries on without announcements.
        }
    }

    private void startTicker() {
        if (ticker == null) ticker = new Handler(Looper.getMainLooper());
        ticker.removeCallbacks(tickTask);
        ticker.postDelayed(tickTask, 1000L);
    }

    private void stopTicker() {
        if (ticker != null) ticker.removeCallbacks(tickTask);
    }

    /** Once a second: runs the start countdown, or lets a time-based schedule announce. */
    private void tick() {
        boolean notify = false;
        synchronized (LOCK) {
            if (recording && warmingUp) {
                notify = tickCountdownLocked();
            } else if (recording && !paused && announcements != null && announcements.enabled) {
                speak(AnnouncementScheduler.onElapsedTime(announcements, (int) elapsedSecondsLocked()));
            }
        }
        if (notify) notifyState();
        if (ticker != null && recordingNow()) ticker.postDelayed(tickTask, 1000L);
    }

    /**
     * One second of the start countdown. The seconds shown are the time left rounded up, so 1 stays
     * until the very end, and each of the last three seconds is spoken. Returns true when the state
     * changed and the notification should be refreshed.
     */
    private boolean tickCountdownLocked() {
        long now = System.currentTimeMillis();
        int remaining = StartCountdown.remainingSeconds(warmUpEndsAt, now);
        if (remaining > 0) {
            if (countdownVoice && StartCountdown.shouldCue(remaining, lastCueSpoken)) {
                lastCueSpoken = remaining;
                speakText(StartCountdown.cue(countdownCue, remaining), countdownLanguage);
            }
            return false;
        }
        // The countdown is over and the recording begins here, inside this service, so it starts with
        // a location fix already in hand and without a background start Android might refuse.
        warmingUp = false;
        startedAt = now;
        newSegment = true;
        if (detector != null) detector.reset(now);
        if (countdownVoice && !countdownStartCue.trim().isEmpty()) {
            speakText(countdownStartCue, countdownLanguage);
        }
        return true;
    }

    /** Speaks one line in the given language, through openGym's own voice path. */
    private void speakText(String text, String languageTag) {
        if (text == null || text.trim().isEmpty()) return;
        try {
            SpeechCue.speak(this, text, languageTag, 1.0f, 1.0f, null, false);
        } catch (Exception ignored) { }
    }

    /** 0 means no countdown; anything else is the length a person meant. */
    private static int clampCountdown(int seconds) {
        return StartCountdown.clampSeconds(seconds);
    }

    private static boolean recordingNow() {
        synchronized (LOCK) { return recording; }
    }

    /** The auto-pause delay from an intent, in milliseconds, clamped to something a person meant. */
    private static long delayFrom(Intent intent, long fallback) {
        int seconds = intent.getIntExtra(EXTRA_AUTO_PAUSE_DELAY, -1);
        if (seconds < 0) return fallback;
        long ms = seconds * 1000L;
        return Math.max(1000L, Math.min(600_000L, ms));
    }

    /** What the recording is, for the page and for the notification. */
    static JSObject snapshot(Context ctx) {
        JSObject out = new JSObject();
        synchronized (LOCK) {
            long now = System.currentTimeMillis();
            long elapsed = startedAt == 0 ? 0 : now - startedAt - pausedTotalMs - (paused && pausedAt > 0 ? now - pausedAt : 0);
            out.put("recording", recording);
            out.put("paused", paused);
            // Which pause this is: "auto" when the detector paused it, "user" when the page did.
            out.put("pausedBy", paused ? (autoPaused ? "auto" : "user") : null);
            out.put("autoPauseEnabled", autoPauseEnabled);
            out.put("autoPauseDelaySeconds", autoPauseDelayMs / 1000L);
            LocationManager lm = ctx == null ? null
                    : (LocationManager) ctx.getSystemService(Context.LOCATION_SERVICE);
            boolean locationEnabled = false;
            boolean gpsEnabled = false;
            boolean networkEnabled = false;
            if (lm != null) {
                try {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                        locationEnabled = lm.isLocationEnabled();
                    } else {
                        locationEnabled = lm.isProviderEnabled(LocationManager.GPS_PROVIDER)
                                || lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER);
                    }
                    gpsEnabled = lm.isProviderEnabled(LocationManager.GPS_PROVIDER);
                    networkEnabled = lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER);
                } catch (Exception ignored) { }
            }
            out.put("locationEnabled", locationEnabled);
            out.put("gpsEnabled", gpsEnabled);
            out.put("networkEnabled", networkEnabled);
            out.put("stepSensor", stepSensor != null);
            out.put("steps", stepTotal);
            out.put("barometer", pressure != null);
            out.put("elevationGainM", Math.round(gainM * 10d) / 10d);
            out.put("elevationLossM", Math.round(lossM * 10d) / 10d);
            out.put("baroAltitudeM", Double.isNaN(baroAltitude) ? null
                    : Math.round(baroAltitude * 10d) / 10d);
            out.put("watts", currentWatts);
            out.put("rpm", currentRpm);
            out.put("warmingUp", warmingUp);
            out.put("countdownSeconds", countdownSeconds);
            out.put("countdownRemainingSeconds", warmingUp
                    ? StartCountdown.remainingSeconds(warmUpEndsAt, now) : 0);
            out.put("announcementsEnabled", announcements != null && announcements.enabled);
            out.put("announcementsIntervalUnit", announcements == null ? null : announcements.intervalUnit);
            out.put("announcementsInterval", announcements == null ? null
                    : (announcements.isTimeBased() ? announcements.timeIntervalSeconds
                            : announcements.distanceIntervalMeters));
            out.put("announcementsMetric", announcements == null ? null : announcements.metric);
            out.put("type", type);
            out.put("points", pointCount);
            out.put("distanceM", Math.round(distanceM * 10d) / 10d);
            out.put("durationMs", Math.max(0, elapsed));
            out.put("startedAt", startedAt);
            out.put("pending", pending.size());
            // Where the points are on disk. If the process is killed mid-recording, the page can
            // read this file and rebuild the track instead of losing the run.
            out.put("spoolFile", spool == null ? null : spool.getAbsolutePath());
        }
        return out;
    }

    /** Hands over the points not yet drained, oldest first, and forgets them. */
    static JSArray drain() {
        JSArray out = new JSArray();
        synchronized (LOCK) {
            while (!pending.isEmpty()) out.put(pending.poll());
        }
        return out;
    }

    static String describe(double metres) {
        return metres >= 1000 ? String.format(Locale.US, "%.2f km", metres / 1000d)
                : String.format(Locale.US, "%d m", Math.round(metres));
    }
}
