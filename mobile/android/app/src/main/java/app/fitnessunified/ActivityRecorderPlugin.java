package app.fitnessunified;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.location.LocationManager;
import android.os.Build;
import androidx.core.content.ContextCompat;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

/**
 * Recording a cardio activity: a foreground service keeps the GPS fixes coming while the screen is
 * off, and the page drains them at its own pace. Endurain's phone app does this natively; in the
 * merged app the same job is done here, because a WebView alone stops receiving positions as soon
 * as Android freezes it.
 *
 * The points never leave the device on their own: the page turns them into a GPX track and uploads
 * it, which is what Endurain's import endpoint expects.
 *
 * Usage from JS:
 *   const R = registerPlugin('ActivityRecorder')
 *   await R.requestPermission()
 *   await R.start({ type: 'run', countdown: { seconds: 10, cueTemplate: '{seconds}',
 *                                              startCue: 'Go', voice: true, languageTag: 'en-GB' },
 *                   autoPause: { enabled: true, delaySeconds: 5 },
 *                   announcements: { languageTag: 'en-GB', intervalUnit: 'distance',
 *                                    distanceIntervalMeters: 1000, ... } })
 *   await R.setAnnouncements({ ... })        // change the spoken updates mid-recording
 *   await R.previewAnnouncement({ ... })     // the sentence a real announcement would say
 *                                           // or 'ride', 'walk', 'hike', anything Endurain names
 *   await R.setAutoPause({ enabled: false }) // change it mid-recording, or turn it off while it
 *                                            // holds the recording paused, which resumes it
 *   const { points } = await R.takePoints() // drain; the track stays complete in the service
 *   await R.pause(); await R.resume()
 *   const summary = await R.stop()          // { points, distanceM, durationMs, pausedMs }
 */
@CapacitorPlugin(
        name = "ActivityRecorder",
        permissions = {
                @Permission(
                        alias = "location",
                        strings = { Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION }),
                // The step counter needs this on Android 10 and later. The recording works without
                // it; it simply has no step count.
                @Permission(alias = "steps", strings = { Manifest.permission.ACTIVITY_RECOGNITION })
        })
public class ActivityRecorderPlugin extends Plugin {

    @PluginMethod
    public void check(PluginCall call) {
        JSObject out = RecordingService.snapshot(getContext());
        out.put("permission", permissionState().toString());
        call.resolve(out);
    }

    @PluginMethod
    public void requestPermission(PluginCall call) {
        if (permissionState() == PermissionState.GRANTED) {
            call.resolve();
            return;
        }
        requestPermissionForAlias("location", call, "locationResult");
    }

    @PermissionCallback
    private void locationResult(PluginCall call) {
        if (permissionState() == PermissionState.GRANTED) call.resolve();
        else call.reject("Location permission is needed to record a track", "permission");
    }

    /** Asks for the activity-recognition permission the step counter needs on Android 10 and later. */
    @PluginMethod
    public void requestStepPermission(PluginCall call) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q
                || ContextCompat.checkSelfPermission(getContext(), Manifest.permission.ACTIVITY_RECOGNITION)
                == PackageManager.PERMISSION_GRANTED) {
            call.resolve(RecordingService.snapshot(getContext()));
            return;
        }
        requestPermissionForAlias("steps", call, "stepResult");
    }

    @PermissionCallback
    private void stepResult(PluginCall call) {
        // Denied is not a failure: the recording still works, it just has no step count.
        call.resolve(RecordingService.snapshot(getContext()));
    }

    @PluginMethod
    public void start(PluginCall call) {
        if (permissionState() != PermissionState.GRANTED) {
            call.reject("Location permission is needed to record a track", "permission");
            return;
        }
        String type = call.getString("type", "run");
        Intent intent = new Intent(getContext(), RecordingService.class);
        intent.setAction(RecordingService.ACTION_START);
        intent.putExtra(RecordingService.EXTRA_TYPE, type);
        putAutoPause(intent, call.getObject("autoPause"));
        putAnnouncements(intent, call.getObject("announcements"));
        putCountdown(intent, call.getObject("countdown"));
        ContextCompat.startForegroundService(getContext(), intent);
        call.resolve(RecordingService.snapshot(getContext()));
    }

    @PluginMethod
    public void pause(PluginCall call) {
        send(RecordingService.ACTION_PAUSE);
        call.resolve(RecordingService.snapshot(getContext()));
    }

    @PluginMethod
    public void resume(PluginCall call) {
        send(RecordingService.ACTION_RESUME);
        call.resolve(RecordingService.snapshot(getContext()));
    }

    @PluginMethod
    public void stop(PluginCall call) {
        send(RecordingService.ACTION_STOP);
        call.resolve(RecordingService.snapshot(getContext()));
    }

    /** Everything recorded since the last drain, oldest first. */
    @PluginMethod
    public void takePoints(PluginCall call) {
        JSObject out = new JSObject();
        out.put("points", RecordingService.drain());
        call.resolve(out);
    }

    /** What the service thinks the track is, without draining it. */
    @PluginMethod
    public void state(PluginCall call) {
        call.resolve(RecordingService.snapshot(getContext()));
    }

    /**
     * Turns auto-pause on or off for the recording in progress, and sets how long the phone has to
     * be still before it pauses itself. Turning it off while it is holding the recording paused
     * resumes the recording, which is what the user is asking for when they touch that switch.
     */
    @PluginMethod
    public void setAutoPause(PluginCall call) {
        Intent intent = new Intent(getContext(), RecordingService.class);
        intent.setAction(RecordingService.ACTION_SET_AUTO_PAUSE);
        putAutoPause(intent, call);
        getContext().startService(intent);
        call.resolve(RecordingService.snapshot(getContext()));
    }

    /**
     * Reads { enabled, delaySeconds } from either a nested object or the call's own fields, so the
     * page can pass autoPause: { ... } to start() and the same shape to setAutoPause().
     */
    /**
     * Replaces the spoken announcements for the recording in progress. Passing an object without a
     * languageTag turns them off, which is how the page says "no announcements".
     */
    @PluginMethod
    public void setAnnouncements(PluginCall call) {
        Intent intent = new Intent(getContext(), RecordingService.class);
        intent.setAction(RecordingService.ACTION_SET_ANNOUNCEMENTS);
        JSObject config = call.getObject("announcements");
        if (config == null) config = call.getObject("config", new JSObject());
        if (config != null) intent.putExtra(RecordingService.EXTRA_ANNOUNCEMENTS_JSON, config.toString());
        getContext().startService(intent);
        call.resolve(RecordingService.snapshot(getContext()));
    }

    /**
     * The sentence the settings screen plays as a sample. It uses the same builder a real
     * announcement does, so the preview states what the run will state.
     */
    @PluginMethod
    public void previewAnnouncement(PluginCall call) {
        JSObject config = call.getObject("announcements");
        if (config == null) config = call.getObject("config");
        try {
            AnnouncementState state = AnnouncementState.fromJson(
                    config == null ? null : new org.json.JSONObject(config.toString()));
            if (state == null) {
                call.reject("A languageTag is needed to build the preview", "config");
                return;
            }
            JSObject out = new JSObject();
            out.put("text", AnnouncementSpeech.buildPreview(state));
            call.resolve(out);
        } catch (Exception e) {
            call.reject("Could not build the preview: " + e.getMessage(), "config");
        }
    }

    /**
     * Reads { seconds, cueTemplate, startCue, voice, languageTag } for the start countdown. Seconds
     * of 0, or no object at all, means the recording starts at the tap.
     */
    private void putCountdown(Intent intent, JSObject config) {
        if (config == null) return;
        Integer seconds = optInt(config, "seconds");
        if (seconds == null) return;
        intent.putExtra(RecordingService.EXTRA_COUNTDOWN_SECONDS, seconds.intValue());
        if (config.has("cueTemplate")) {
            intent.putExtra(RecordingService.EXTRA_COUNTDOWN_CUE, config.optString("cueTemplate", ""));
        }
        if (config.has("startCue")) {
            intent.putExtra(RecordingService.EXTRA_COUNTDOWN_START_CUE, config.optString("startCue", ""));
        }
        if (config.has("voice")) {
            intent.putExtra(RecordingService.EXTRA_COUNTDOWN_VOICE, config.optBoolean("voice", true));
        }
        if (config.has("languageTag")) {
            intent.putExtra(RecordingService.EXTRA_COUNTDOWN_LANGUAGE, config.optString("languageTag", ""));
        }
    }

    private void putAnnouncements(Intent intent, JSObject config) {
        if (config == null) return;
        intent.putExtra(RecordingService.EXTRA_ANNOUNCEMENTS_JSON, config.toString());
    }

    private void putAutoPause(Intent intent, JSObject config) {
        if (config == null) return;
        if (config.has("enabled")) intent.putExtra(RecordingService.EXTRA_AUTO_PAUSE, config.optBoolean("enabled", false));
        Integer delay = optInt(config, "delaySeconds");
        if (delay != null) intent.putExtra(RecordingService.EXTRA_AUTO_PAUSE_DELAY, delay.intValue());
    }

    /** A whole number from a JS object, or null when it is absent or not a number. */
    private static Integer optInt(JSObject object, String key) {
        Object value = object.opt(key);
        if (value instanceof Number) return Integer.valueOf(((Number) value).intValue());
        if (value instanceof String) {
            try { return Integer.valueOf(Integer.parseInt(((String) value).trim())); } catch (NumberFormatException ignored) { }
        }
        return null;
    }

    private void putAutoPause(Intent intent, PluginCall call) {
        JSObject nested = call.getObject("autoPause");
        if (nested != null) {
            putAutoPause(intent, nested);
            return;
        }
        JSObject flat = new JSObject();
        Boolean enabled = call.getBoolean("enabled");
        if (enabled != null) flat.put("enabled", enabled.booleanValue());
        Integer delay = call.getInt("delaySeconds");
        if (delay != null) flat.put("delaySeconds", delay.intValue());
        putAutoPause(intent, flat);
    }

    private void send(String action) {
        Intent intent = new Intent(getContext(), RecordingService.class);
        intent.setAction(action);
        getContext().startService(intent);
    }

    private PermissionState permissionState() {
        if (ContextCompat.checkSelfPermission(getContext(), Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED) return PermissionState.GRANTED;
        return PermissionState.PROMPT;
    }

    /** Whether this phone has a GPS at all, for the screen that offers recording. */
    @PluginMethod
    public void available(PluginCall call) {
        LocationManager lm = (LocationManager) getContext().getSystemService(Context.LOCATION_SERVICE);
        JSObject out = new JSObject();
        out.put("gps", lm != null && lm.getAllProviders().contains(LocationManager.GPS_PROVIDER));
        out.put("backgroundLocation", Build.VERSION.SDK_INT >= 29);
        call.resolve(out);
    }
}
