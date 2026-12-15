package app.fitnessunified;

import android.Manifest;
import android.annotation.SuppressLint;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanResult;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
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
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

/**
 * A Bluetooth heart-rate strap: the chest belts and armbands that speak the standard Heart Rate
 * service. Endurain's phone app reads them during a recording; this is the same job for the merged
 * app, kept to the standard profile so it needs no vendor SDK and no Play services.
 *
 * Usage from JS:
 *   const HR = registerPlugin('HeartRateSensor')
 *   await HR.requestPermission()
 *   const { devices } = await HR.scan({ timeoutMs: 8000 })
 *   await HR.connect({ id: devices[0].id })
 *   HR.addListener('heartRate', ({ bpm }) => ...)
 *   await HR.disconnect()
 *
 * The reading also goes into the recording's points, so a track carries its heart rate without the
 * page having to join two streams.
 *
 * The same plugin carries a ride's power meter and cadence sensor, because they share the scan, the
 * permission and the connection handling, and Endurain's app keeps all three in one place too. The
 * decoding is in {@link BleParsers} and {@link SensorReadings}, ported from that app with its own
 * vectors.
 *
 *   const { devices } = await HR.scanSensors({ kind: 'power' })   // or 'cadence'
 *   await HR.connectSensor({ id: devices[0].id, kind: 'power' })
 *   await HR.sensorStatus()  // { power: { connected, name, watts }, cadence: { connected, name, rpm } }
 */
@CapacitorPlugin(
        name = "HeartRateSensor",
        permissions = {
                @Permission(alias = "bluetooth", strings = { Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT }),
                // Below Android 12 a Bluetooth scan is gated on location instead, which the
                // recorder asks for anyway; the alias keeps the two cases honest.
                @Permission(alias = "location", strings = { Manifest.permission.ACCESS_FINE_LOCATION })
        })
public class HeartRateSensorPlugin extends Plugin {

    private static final UUID HR_SERVICE = UUID.fromString("0000180d-0000-1000-8000-00805f9b34fb");
    private static final UUID HR_MEASUREMENT = UUID.fromString("00002a37-0000-1000-8000-00805f9b34fb");
    private static final UUID CLIENT_CONFIG = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    // A ride's sensors: Cycling Power, and Cycling Speed and Cadence with Running Speed and Cadence
    // as the fallback profile for a foot pod.
    private static final UUID POWER_SERVICE = UUID.fromString("00001818-0000-1000-8000-00805f9b34fb");
    private static final UUID POWER_MEASUREMENT = UUID.fromString("00002a63-0000-1000-8000-00805f9b34fb");
    private static final UUID CSC_SERVICE = UUID.fromString("00001816-0000-1000-8000-00805f9b34fb");
    private static final UUID CSC_MEASUREMENT = UUID.fromString("00002a5b-0000-1000-8000-00805f9b34fb");
    private static final UUID RSC_SERVICE = UUID.fromString("00001814-0000-1000-8000-00805f9b34fb");
    private static final UUID RSC_MEASUREMENT = UUID.fromString("00002a53-0000-1000-8000-00805f9b34fb");

    private final Map<String, BluetoothDevice> found = new LinkedHashMap<>();
    private BluetoothLeScanner scanner;
    private ScanCallback scanCallback;
    private BluetoothGatt gatt;
    private String deviceName = null;
    private int bpm = 0;

    // Power and cadence, one connection each, with the readings going into the recording.
    private BluetoothGatt powerGatt;
    private BluetoothGatt cadenceGatt;
    private String powerName = null;
    private String cadenceName = null;
    private final SensorReadings.Fresh powerReading = new SensorReadings.Fresh();
    private final SensorReadings.Fresh cadenceReading = new SensorReadings.Fresh();
    private final SensorReadings.CrankCadence crankCadence = new SensorReadings.CrankCadence();

    @PluginMethod
    public void available(PluginCall call) {
        BluetoothManager bm = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = bm == null ? null : bm.getAdapter();
        JSObject out = new JSObject();
        out.put("ble", adapter != null);
        out.put("enabled", adapter != null && adapter.isEnabled());
        out.put("permission", permissionState().toString());
        out.put("connected", gatt != null);
        call.resolve(out);
    }

    @PluginMethod
    public void requestPermission(PluginCall call) {
        if (permissionState() == PermissionState.GRANTED) {
            call.resolve();
            return;
        }
        requestPermissionForAlias(aliasForPermission(), call, "bluetoothResult");
    }

    private String aliasForPermission() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.S ? "location" : "bluetooth";
    }

    @PermissionCallback
    private void bluetoothResult(PluginCall call) {
        if (permissionState() == PermissionState.GRANTED) call.resolve();
        else call.reject("Bluetooth permission is needed to read a heart-rate strap", "permission");
    }

    /** Scans for straps for a few seconds and answers what it heard. */
    @SuppressLint("MissingPermission")
    @PluginMethod
    public void scan(PluginCall call) {
        if (permissionState() != PermissionState.GRANTED) {
            call.reject("Bluetooth permission is needed to read a heart-rate strap", "permission");
            return;
        }
        BluetoothManager bm = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = bm == null ? null : bm.getAdapter();
        if (adapter == null || !adapter.isEnabled()) {
            call.reject("Bluetooth is off", "unavailable");
            return;
        }
        scanner = adapter.getBluetoothLeScanner();
        if (scanner == null) {
            call.reject("This phone cannot scan for Bluetooth LE devices", "unavailable");
            return;
        }
        found.clear();
        long timeout = call.getInt("timeoutMs", 8000);
        scanCallback = new ScanCallback() {
            @Override
            public void onScanResult(int type, ScanResult result) {
                BluetoothDevice d = result.getDevice();
                if (d == null || d.getAddress() == null) return;
                // Only what advertises the heart-rate service, so the list is straps and not
                // every headphone in the room. A strap that hides its services still shows once
                // connected; this keeps the first screen honest.
                boolean advertises = result.getScanRecord() != null
                        && result.getScanRecord().getServiceUuids() != null
                        && result.getScanRecord().getServiceUuids().contains(new android.os.ParcelUuid(HR_SERVICE));
                if (!advertises) return;
                found.put(d.getAddress(), d);
            }
        };
        scanner.startScan(scanCallback);
        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            stopScan();
            JSArray devices = new JSArray();
            for (Map.Entry<String, BluetoothDevice> e : found.entrySet()) {
                JSObject o = new JSObject();
                o.put("id", e.getKey());
                o.put("name", e.getValue().getName());
                devices.put(o);
            }
            JSObject out = new JSObject();
            out.put("devices", devices);
            call.resolve(out);
        }, timeout);
    }

    @SuppressLint("MissingPermission")
    private void stopScan() {
        try {
            if (scanner != null && scanCallback != null) scanner.stopScan(scanCallback);
        } catch (Exception ignored) { }
        scanner = null;
        scanCallback = null;
    }

    @SuppressLint("MissingPermission")
    @PluginMethod
    public void connect(PluginCall call) {
        String id = call.getString("id");
        if (id == null) {
            call.reject("id is needed");
            return;
        }
        if (permissionState() != PermissionState.GRANTED) {
            call.reject("Bluetooth permission is needed to read a heart-rate strap", "permission");
            return;
        }
        BluetoothManager bm = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = bm == null ? null : bm.getAdapter();
        if (adapter == null) {
            call.reject("This phone has no Bluetooth", "unavailable");
            return;
        }
        BluetoothDevice device;
        try {
            device = adapter.getRemoteDevice(id);
        } catch (Exception e) {
            call.reject("That device address is not valid");
            return;
        }
        disconnectGatt();
        deviceName = device.getName();
        gatt = device.connectGatt(getContext(), false, callback);
        JSObject out = new JSObject();
        out.put("id", id);
        out.put("name", deviceName);
        out.put("connected", gatt != null);
        call.resolve(out);
    }

    /** Scans for the sensors a ride can use: a power meter, or a cadence sensor of either profile. */
    @SuppressLint("MissingPermission")
    @PluginMethod
    public void scanSensors(PluginCall call) {
        if (permissionState() != PermissionState.GRANTED) {
            call.reject("Bluetooth permission is needed to read a sensor", "permission");
            return;
        }
        final String kind = "cadence".equals(call.getString("kind")) ? "cadence" : "power";
        BluetoothManager bm = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = bm == null ? null : bm.getAdapter();
        if (adapter == null || !adapter.isEnabled()) {
            call.reject("Bluetooth is off", "unavailable");
            return;
        }
        scanner = adapter.getBluetoothLeScanner();
        if (scanner == null) {
            call.reject("This phone cannot scan for Bluetooth LE devices", "unavailable");
            return;
        }
        found.clear();
        long timeout = call.getInt("timeoutMs", 8000);
        scanCallback = new ScanCallback() {
            @Override
            public void onScanResult(int type, ScanResult result) {
                BluetoothDevice d = result.getDevice();
                if (d == null || d.getAddress() == null || result.getScanRecord() == null) return;
                java.util.List<android.os.ParcelUuid> uuids = result.getScanRecord().getServiceUuids();
                if (uuids == null) return;
                boolean advertises = "cadence".equals(kind)
                        ? uuids.contains(new android.os.ParcelUuid(CSC_SERVICE))
                                || uuids.contains(new android.os.ParcelUuid(RSC_SERVICE))
                        : uuids.contains(new android.os.ParcelUuid(POWER_SERVICE));
                if (!advertises) return;
                found.put(d.getAddress(), d);
            }
        };
        scanner.startScan(scanCallback);
        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            stopScan();
            JSArray devices = new JSArray();
            for (Map.Entry<String, BluetoothDevice> e : found.entrySet()) {
                JSObject o = new JSObject();
                o.put("id", e.getKey());
                o.put("name", e.getValue().getName());
                devices.put(o);
            }
            JSObject out = new JSObject();
            out.put("kind", kind);
            out.put("devices", devices);
            call.resolve(out);
        }, timeout);
    }

    /** Connects a power meter or cadence sensor and starts listening to its measurements. */
    @SuppressLint("MissingPermission")
    @PluginMethod
    public void connectSensor(PluginCall call) {
        String id = call.getString("id");
        final String kind = "cadence".equals(call.getString("kind")) ? "cadence" : "power";
        if (id == null) {
            call.reject("id is needed");
            return;
        }
        if (permissionState() != PermissionState.GRANTED) {
            call.reject("Bluetooth permission is needed to read a sensor", "permission");
            return;
        }
        BluetoothManager bm = (BluetoothManager) getContext().getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter adapter = bm == null ? null : bm.getAdapter();
        if (adapter == null) {
            call.reject("This phone has no Bluetooth", "unavailable");
            return;
        }
        BluetoothDevice device;
        try {
            device = adapter.getRemoteDevice(id);
        } catch (Exception e) {
            call.reject("That device address is not valid");
            return;
        }
        BluetoothGattCallback cb = new SensorCallback(kind);
        if ("cadence".equals(kind)) {
            disconnectSensorGatt(cadenceGatt);
            cadenceName = device.getName();
            cadenceGatt = device.connectGatt(getContext(), false, cb);
        } else {
            disconnectSensorGatt(powerGatt);
            powerName = device.getName();
            powerGatt = device.connectGatt(getContext(), false, cb);
        }
        JSObject out = new JSObject();
        out.put("kind", kind);
        out.put("id", id);
        out.put("name", device.getName());
        call.resolve(out);
    }

    @PluginMethod
    public void sensorStatus(PluginCall call) {
        JSObject power = new JSObject();
        power.put("connected", powerGatt != null);
        power.put("name", powerName);
        power.put("watts", powerReading.value(System.currentTimeMillis()));
        JSObject cadence = new JSObject();
        cadence.put("connected", cadenceGatt != null);
        cadence.put("name", cadenceName);
        cadence.put("rpm", cadenceReading.value(System.currentTimeMillis()));
        JSObject out = new JSObject();
        out.put("power", power);
        out.put("cadence", cadence);
        call.resolve(out);
    }

    @PluginMethod
    public void disconnectSensor(PluginCall call) {
        String kind = call.getString("kind");
        if (kind == null || "power".equals(kind)) {
            disconnectSensorGatt(powerGatt);
            powerGatt = null;
            powerName = null;
            powerReading.clear();
            RecordingService.notePower(0);
        }
        if (kind == null || "cadence".equals(kind)) {
            disconnectSensorGatt(cadenceGatt);
            cadenceGatt = null;
            cadenceName = null;
            cadenceReading.clear();
            crankCadence.reset();
            RecordingService.noteCadence(0);
        }
        call.resolve();
    }

    @SuppressLint("MissingPermission")
    private void disconnectSensorGatt(BluetoothGatt g) {
        try {
            if (g != null) { g.disconnect(); g.close(); }
        } catch (Exception ignored) { }
    }

    /** The GATT callback for one ride sensor, which knows which stream it belongs to. */
    private final class SensorCallback extends BluetoothGattCallback {
        private final String kind;

        SensorCallback(String kind) {
            this.kind = kind;
        }

        @SuppressLint("MissingPermission")
        @Override
        public void onConnectionStateChange(BluetoothGatt g, int status, int newState) {
            if (newState == android.bluetooth.BluetoothProfile.STATE_CONNECTED) {
                g.discoverServices();
            } else {
                if ("cadence".equals(kind)) {
                    cadenceReading.clear();
                    crankCadence.reset();
                } else {
                    powerReading.clear();
                }
                JSObject out = new JSObject();
                out.put("kind", kind);
                out.put("reason", status);
                emit("sensorDisconnected", out);
            }
        }

        @SuppressLint("MissingPermission")
        @Override
        public void onServicesDiscovered(BluetoothGatt g, int status) {
            BluetoothGattCharacteristic ch = "cadence".equals(kind)
                    ? pickCharacteristic(g, CSC_SERVICE, CSC_MEASUREMENT, RSC_SERVICE, RSC_MEASUREMENT)
                    : pickCharacteristic(g, POWER_SERVICE, POWER_MEASUREMENT, null, null);
            if (ch == null) {
                JSObject out = new JSObject();
                out.put("kind", kind);
                out.put("reason", "no measurement characteristic");
                emit("sensorDisconnected", out);
                return;
            }
            g.setCharacteristicNotification(ch, true);
            BluetoothGattDescriptor d = ch.getDescriptor(CLIENT_CONFIG);
            if (d != null) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    g.writeDescriptor(d, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
                } else {
                    d.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
                    g.writeDescriptor(d);
                }
            }
            JSObject out = new JSObject();
            out.put("kind", kind);
            out.put("connected", true);
            out.put("name", "cadence".equals(kind) ? cadenceName : powerName);
            emit("sensorConnected", out);
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic ch) {
            applySensorValue(ch.getUuid(), ch.getValue());
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic ch, byte[] value) {
            applySensorValue(ch.getUuid(), value);
        }
    }

    private static BluetoothGattCharacteristic pickCharacteristic(BluetoothGatt g, UUID service, UUID characteristic,
                                                                  UUID altService, UUID altCharacteristic) {
        BluetoothGattService s = g.getService(service);
        BluetoothGattCharacteristic ch = s == null ? null : s.getCharacteristic(characteristic);
        if (ch != null || altService == null) return ch;
        BluetoothGattService alt = g.getService(altService);
        return alt == null ? null : alt.getCharacteristic(altCharacteristic);
    }

    /** Decodes one measurement and hands it to the recording, which stamps it onto the next points. */
    private void applySensorValue(UUID characteristic, byte[] value) {
        long now = System.currentTimeMillis();
        if (POWER_MEASUREMENT.equals(characteristic)) {
            Integer watts = BleParsers.parsePowerWatts(value);
            if (watts == null) return;
            powerReading.update(watts, now);
            RecordingService.notePower(watts);
            JSObject out = new JSObject();
            out.put("watts", watts);
            out.put("t", now);
            emit("power", out);
        } else if (CSC_MEASUREMENT.equals(characteristic)) {
            int[] crank = BleParsers.parseCscCrank(value);
            if (crank == null) return;
            Integer rpm = crankCadence.onMeasurement(crank[0], crank[1], now);
            if (rpm == null) return;
            cadenceReading.update(rpm, now);
            RecordingService.noteCadence(rpm);
            JSObject out = new JSObject();
            out.put("rpm", rpm);
            out.put("t", now);
            emit("cadence", out);
        } else if (RSC_MEASUREMENT.equals(characteristic)) {
            Integer spm = BleParsers.parseRscCadenceSpm(value);
            if (spm == null) return;
            cadenceReading.update(spm, now);
            RecordingService.noteCadence(spm);
            JSObject out = new JSObject();
            out.put("rpm", spm);
            out.put("t", now);
            emit("cadence", out);
        }
    }

    @PluginMethod
    public void status(PluginCall call) {
        JSObject out = new JSObject();
        out.put("connected", gatt != null);
        out.put("name", deviceName);
        out.put("bpm", bpm);
        call.resolve(out);
    }

    @PluginMethod
    public void disconnect(PluginCall call) {
        disconnectGatt();
        bpm = 0;
        deviceName = null;
        call.resolve();
    }

    @SuppressLint("MissingPermission")
    private void disconnectGatt() {
        try {
            if (gatt != null) { gatt.disconnect(); gatt.close(); }
        } catch (Exception ignored) { }
        gatt = null;
    }

    private final BluetoothGattCallback callback = new BluetoothGattCallback() {
        @SuppressLint("MissingPermission")
        @Override
        public void onConnectionStateChange(BluetoothGatt g, int status, int newState) {
            if (newState == android.bluetooth.BluetoothProfile.STATE_CONNECTED) {
                g.discoverServices();
            } else {
                JSObject out = new JSObject();
                out.put("reason", status);
                emit("disconnected", out);
            }
        }

        @SuppressLint("MissingPermission")
        @Override
        public void onServicesDiscovered(BluetoothGatt g, int status) {
            BluetoothGattService service = g.getService(HR_SERVICE);
            if (service == null) {
                emit("disconnected", new JSObject().put("reason", "no heart-rate service"));
                return;
            }
            BluetoothGattCharacteristic ch = service.getCharacteristic(HR_MEASUREMENT);
            if (ch == null) return;
            g.setCharacteristicNotification(ch, true);
            BluetoothGattDescriptor d = ch.getDescriptor(CLIENT_CONFIG);
            if (d != null) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    g.writeDescriptor(d, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
                } else {
                    d.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
                    g.writeDescriptor(d);
                }
            }
            JSObject out = new JSObject();
            out.put("connected", true);
            out.put("name", deviceName);
            emit("connected", out);
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic ch) {
            readBpm(ch);
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic ch, byte[] value) {
            applyBpm(value);
        }
    };

    @SuppressWarnings("deprecation")
    private void readBpm(BluetoothGattCharacteristic ch) {
        applyBpm(ch.getValue());
    }

    /** The Heart Rate Measurement characteristic: flags byte, then the rate as uint8 or uint16. */
    private void emit(final String event, final JSObject payload) {
        new Handler(Looper.getMainLooper()).post(() -> notifyListeners(event, payload));
    }

    private void applyBpm(byte[] value) {
        if (value == null || value.length < 2) return;
        int flags = value[0] & 0xff;
        int rate = (flags & 0x01) != 0
                ? ((value[1] & 0xff) | ((value.length > 2 ? value[2] & 0xff : 0) << 8))
                : (value[1] & 0xff);
        if (rate <= 0 || rate > 250) return;
        bpm = rate;
        RecordingService.noteHeartRate(rate);
        JSObject out = new JSObject();
        out.put("bpm", rate);
        out.put("t", System.currentTimeMillis());
        emit("heartRate", out);
    }

    private PermissionState permissionState() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
            // Below Android 12 the Bluetooth permissions are install-time; a scan also needs
            // location, which the recorder already asks for.
            return ContextCompat.checkSelfPermission(getContext(), Manifest.permission.ACCESS_FINE_LOCATION)
                    == PackageManager.PERMISSION_GRANTED ? PermissionState.GRANTED : PermissionState.PROMPT;
        }
        boolean scan = ContextCompat.checkSelfPermission(getContext(), Manifest.permission.BLUETOOTH_SCAN)
                == PackageManager.PERMISSION_GRANTED;
        boolean connect = ContextCompat.checkSelfPermission(getContext(), Manifest.permission.BLUETOOTH_CONNECT)
                == PackageManager.PERMISSION_GRANTED;
        return scan && connect ? PermissionState.GRANTED : PermissionState.PROMPT;
    }
}
