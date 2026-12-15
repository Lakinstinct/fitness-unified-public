package app.fitnessunified;

/**
 * Decides when a recording should pause itself because the phone stopped moving, and when it should
 * start again once it moves.
 *
 * This is a port of Endurain's phone app, {@code MovementAutoPauseDetector} in
 * {@code android/app/src/main/kotlin/com/endurain/endurain/activity/} at endurain-flutter v0.13.0
 * (commit f229835, AGPL-3.0). The algorithm is deliberately identical, including the thresholds and
 * the order in which a sample is judged and remembered, so the shared vector file
 * {@code test/fixtures/movement_auto_pause_vectors.json} in that repository still describes what
 * this class does. The port keeps no Android types, so it runs as a plain JVM unit test.
 *
 * How it decides: a sample counts as movement if the fix reports its own speed above the threshold,
 * or, when no speed is reported, if the displacement since the last reliable fix exceeds the two
 * fixes' combined uncertainty and is fast enough. A fix with poor accuracy is never movement, and is
 * never remembered, so a run of coarse fixes cannot mask a genuine stop or fake a start.
 */
public final class AutoPauseDetector {

    /** Speed at or above which a sample counts as moving (about 2.2 km/h). */
    public static final double MOVING_SPEED_THRESHOLD_METERS_PER_SECOND = 0.6;

    /** Horizontal accuracy worse than this is never counted as movement. */
    public static final double MAX_ACCURACY_METERS = 30.0;

    /** Consecutive moving samples needed to start again after an automatic pause. */
    public static final int CONSECUTIVE_MOVING_SAMPLES_TO_RESUME = 3;

    /** How long a recording has to be still before it pauses itself. */
    public static final long DEFAULT_PAUSE_DELAY_MILLIS = 5000L;

    /** What feeding a sample did. */
    public enum Transition {
        /** No boundary crossed. */
        NONE,
        /** Stillness has lasted the delay: the caller should pause. */
        AUTO_PAUSE,
        /** Enough movement while paused: the caller should resume and start a new track segment. */
        AUTO_RESUME
    }

    /** One location sample, free of Android types so the detector stays testable. */
    public static final class Sample {
        public final long timestampMillis;
        public final double latitude;
        public final double longitude;
        /** The fix's own reported speed, or null when it had none. */
        public final Double speedMetersPerSecond;
        /** The fix's horizontal accuracy in metres, or null when it did not say. */
        public final Double horizontalAccuracyMeters;

        public Sample(long timestampMillis, double latitude, double longitude,
                      Double speedMetersPerSecond, Double horizontalAccuracyMeters) {
            this.timestampMillis = timestampMillis;
            this.latitude = latitude;
            this.longitude = longitude;
            this.speedMetersPerSecond = speedMetersPerSecond;
            this.horizontalAccuracyMeters = horizontalAccuracyMeters;
        }
    }

    private final boolean enabled;
    private final long pauseDelayMillis;
    private Sample lastReliableSample = null;
    private Long lastMovementAtMillis = null;
    private int consecutiveMovingSamples = 0;

    public AutoPauseDetector(boolean enabled, long pauseDelayMillis) {
        this.enabled = enabled;
        this.pauseDelayMillis = pauseDelayMillis > 0 ? pauseDelayMillis : DEFAULT_PAUSE_DELAY_MILLIS;
    }

    public boolean isEnabled() {
        return enabled;
    }

    /**
     * When movement was last seen, or when the stillness timer was anchored. The caller uses it to
     * back-date an automatic pause so the delay itself is not counted as recorded time.
     */
    public Long getLastMovementAtMillis() {
        return lastMovementAtMillis;
    }

    /** Forgets all history. Call on start, and on any switch between manual and automatic states. */
    public void reset(Long movementAtMillis) {
        lastReliableSample = null;
        lastMovementAtMillis = movementAtMillis;
        consecutiveMovingSamples = 0;
    }

    /** Feeds a sample while the recording is collecting. */
    public Transition onActivePoint(Sample sample) {
        if (!enabled) return Transition.NONE;
        boolean moving = isReliableMovement(sample);
        rememberIfReliable(sample);
        if (moving) {
            lastMovementAtMillis = sample.timestampMillis;
            return Transition.NONE;
        }
        if (lastMovementAtMillis == null) {
            lastMovementAtMillis = sample.timestampMillis;
        }
        long stillForMillis = sample.timestampMillis - lastMovementAtMillis;
        return stillForMillis >= pauseDelayMillis ? Transition.AUTO_PAUSE : Transition.NONE;
    }

    /**
     * Feeds a sample while the recording is paused by this detector. Positions keep arriving so
     * movement can be seen without the user touching the phone.
     */
    public Transition onAutoPausedPoint(Sample sample) {
        boolean moving = isReliableMovement(sample);
        rememberIfReliable(sample);
        consecutiveMovingSamples = moving ? consecutiveMovingSamples + 1 : 0;
        if (consecutiveMovingSamples >= CONSECUTIVE_MOVING_SAMPLES_TO_RESUME) {
            consecutiveMovingSamples = 0;
            lastMovementAtMillis = sample.timestampMillis;
            return Transition.AUTO_RESUME;
        }
        return Transition.NONE;
    }

    private void rememberIfReliable(Sample sample) {
        if (hasReliableAccuracy(sample)) lastReliableSample = sample;
    }

    private static boolean hasReliableAccuracy(Sample sample) {
        Double accuracy = sample.horizontalAccuracyMeters;
        if (accuracy == null) return true;
        return accuracy <= MAX_ACCURACY_METERS;
    }

    private boolean isReliableMovement(Sample sample) {
        if (!hasReliableAccuracy(sample)) return false;
        Double reportedSpeed = sample.speedMetersPerSecond;
        if (reportedSpeed != null) {
            return reportedSpeed >= MOVING_SPEED_THRESHOLD_METERS_PER_SECOND;
        }
        Sample previous = lastReliableSample;
        if (previous == null) return false;
        double seconds = (sample.timestampMillis - previous.timestampMillis) / 1000.0;
        if (seconds <= 0) return false;
        double meters = haversineMeters(previous.latitude, previous.longitude,
                sample.latitude, sample.longitude);
        // Movement inside the combined uncertainty radius is jitter, not movement.
        double uncertainty = (previous.horizontalAccuracyMeters == null ? 0.0 : previous.horizontalAccuracyMeters)
                + (sample.horizontalAccuracyMeters == null ? 0.0 : sample.horizontalAccuracyMeters);
        if (meters <= uncertainty) return false;
        return (meters / seconds) >= MOVING_SPEED_THRESHOLD_METERS_PER_SECOND;
    }

    /** Great-circle distance in metres, the same formula Endurain's {@code GeoDistance} uses. */
    static double haversineMeters(double lat1, double lon1, double lat2, double lon2) {
        final double earthRadiusMeters = 6371000.0;
        double dLat = Math.toRadians(lat2 - lat1);
        double dLon = Math.toRadians(lon2 - lon1);
        double a = Math.sin(dLat / 2) * Math.sin(dLat / 2)
                + Math.cos(Math.toRadians(lat1)) * Math.cos(Math.toRadians(lat2))
                * Math.sin(dLon / 2) * Math.sin(dLon / 2);
        return earthRadiusMeters * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    }
}
