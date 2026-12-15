package app.fitnessunified;

/**
 * The live value of one sensor stream, and the derivation of cycling cadence from crank counters.
 *
 * Ported from Endurain's phone app ({@code FreshReading} and {@code CrankCadenceCalculator},
 * endurain-flutter v0.13.0, commit f229835, AGPL-3.0). Two behaviours matter and both are theirs:
 *
 * - A reading goes stale. A sensor that stops notifying without disconnecting (out of range, strap
 *   taken off, a stuck stream) would otherwise stamp its last value onto every point of the ride.
 * - Cadence comes from differences. The crank counter only advances when the crank turns, so a rider
 *   who stops pedalling keeps sending notifications with an unchanged event time. After
 *   {@link CrankCadence#STOPPED_AFTER_MILLIS} of that, every notification reports 0 rpm instead of
 *   repeating the last pedalling cadence.
 */
final class SensorReadings {

    /** How long a reading stays current. */
    static final long MAX_AGE_MILLIS = 5000L;

    private SensorReadings() { }

    /** One sensor's latest value, which reads as null once it is older than the max age. */
    static final class Fresh {
        private final long maxAgeMillis;
        private int value;
        private long atMillis;
        private boolean has = false;

        Fresh() {
            this(MAX_AGE_MILLIS);
        }

        Fresh(long maxAgeMillis) {
            this.maxAgeMillis = maxAgeMillis;
        }

        /** The value, or null when nothing arrived recently. */
        synchronized Integer value(long nowMillis) {
            if (!has) return null;
            return nowMillis - atMillis <= maxAgeMillis ? Integer.valueOf(value) : null;
        }

        synchronized void update(int newValue, long nowMillis) {
            value = newValue;
            atMillis = nowMillis;
            has = true;
        }

        synchronized void clear() {
            has = false;
        }
    }

    /**
     * Cycling cadence in RPM from consecutive CSC crank measurements.
     *
     * The crank event time counts 1/1024 s, so a whole revolution per second is 1024 ticks: the
     * cadence is {@code revolutions * 60 * 1024 / ticks}. Counters are 16-bit and wrap, so the
     * differences are taken modulo 65536.
     */
    static final class CrankCadence {
        /** How long an unchanging crank counter means the rider stopped pedalling. */
        static final long STOPPED_AFTER_MILLIS = 2500L;

        private Integer previousRevolutions = null;
        private Integer previousEventTime = null;
        private Long lastAdvanceAtMillis = null;
        private final long stoppedAfterMillis;

        CrankCadence() {
            this(STOPPED_AFTER_MILLIS);
        }

        CrankCadence(long stoppedAfterMillis) {
            this.stoppedAfterMillis = stoppedAfterMillis;
        }

        /**
         * Feeds one measurement. Returns the new cadence, or null when there is nothing new to report
         * (the first sample, or a repeated event time that does not yet mean the crank stopped).
         */
        Integer onMeasurement(int revolutions, int eventTime, long nowMillis) {
            Integer lastRevolutions = previousRevolutions;
            Integer lastEventTime = previousEventTime;
            previousRevolutions = revolutions;
            previousEventTime = eventTime;
            if (lastRevolutions == null || lastEventTime == null) {
                lastAdvanceAtMillis = nowMillis;
                return null;
            }
            int deltaRevolutions = (revolutions - lastRevolutions) & 0xFFFF;
            int deltaTime = (eventTime - lastEventTime) & 0xFFFF;
            if (deltaTime == 0) {
                long since = lastAdvanceAtMillis == null ? nowMillis : lastAdvanceAtMillis;
                return nowMillis - since >= stoppedAfterMillis ? Integer.valueOf(0) : null;
            }
            lastAdvanceAtMillis = nowMillis;
            return Integer.valueOf((deltaRevolutions * 60 * 1024) / deltaTime);
        }

        void reset() {
            previousRevolutions = null;
            previousEventTime = null;
            lastAdvanceAtMillis = null;
        }
    }
}
