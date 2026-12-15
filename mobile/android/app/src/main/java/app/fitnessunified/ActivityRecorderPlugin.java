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
 *   await R.start({ type: 'run' })          // or 'ride', 'walk', 'hike', anything Endurain names
 *   const { points } = await R.takePoints() // drain; the track stays complete in the service
 *   await R.pause(); await R.resume()
 *   const summary = await R.stop()          // { points, distanceM, durationMs, pausedMs }
 */
@CapacitorPlugin(
        name = "ActivityRecorder",
        permissions = {
                @Permission(
                        alias = "location",
                        strings = { Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION })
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
