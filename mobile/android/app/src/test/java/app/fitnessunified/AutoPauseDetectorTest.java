package app.fitnessunified;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * The shared auto-pause vectors, transcribed from
 * {@code test/fixtures/movement_auto_pause_vectors.json} in endurain-project/endurain-flutter
 * v0.13.0 (commit f229835). That file drives Endurain's Dart, Kotlin and Swift detectors so the three
 * cannot drift; this test holds our port to the same cases, so our fourth implementation cannot
 * drift either.
 *
 * Where a step in the vectors omits a field, the file's own defaults apply: latitude 38.7, longitude
 * -9.1, no reported speed, 5 m accuracy. Times are seconds from the reset anchor at t = 0.
 */
public class AutoPauseDetectorTest {

    private static final double LAT = 38.7;
    private static final double LON = -9.1;
    private static final Double DEFAULT_ACCURACY = 5.0;

    /** A step from the vector file: mode, time, optional speed, optional latitude, optional accuracy. */
    private static final class Step {
        final boolean pausedMode;
        final long t;
        final Double speed;
        final Double lat;
        final Double accuracy;
        final AutoPauseDetector.Transition expect;

        Step(boolean pausedMode, long t, Double speed, Double lat, Double accuracy,
             AutoPauseDetector.Transition expect) {
            this.pausedMode = pausedMode;
            this.t = t;
            this.speed = speed;
            this.lat = lat;
            this.accuracy = accuracy;
            this.expect = expect;
        }
    }

    private static Step active(long t, Double speed, AutoPauseDetector.Transition expect) {
        return new Step(false, t, speed, null, DEFAULT_ACCURACY, expect);
    }

    private static Step activeAt(long t, double lat, AutoPauseDetector.Transition expect) {
        return new Step(false, t, null, lat, DEFAULT_ACCURACY, expect);
    }

    private static Step activeCoarse(long t, double speed, AutoPauseDetector.Transition expect) {
        return new Step(false, t, speed, null, 500.0, expect);
    }

    private static Step paused(long t, double speed, AutoPauseDetector.Transition expect) {
        return new Step(true, t, speed, null, DEFAULT_ACCURACY, expect);
    }

    private static Step pausedCoarse(long t, double speed, AutoPauseDetector.Transition expect) {
        return new Step(true, t, speed, null, 500.0, expect);
    }

    private static void run(boolean enabled, long pauseDelaySeconds, Step... steps) {
        AutoPauseDetector detector = new AutoPauseDetector(enabled, pauseDelaySeconds * 1000L);
        detector.reset(0L);
        for (Step step : steps) {
            AutoPauseDetector.Sample sample = new AutoPauseDetector.Sample(
                    step.t * 1000L,
                    step.lat == null ? LAT : step.lat,
                    LON,
                    step.speed,
                    step.accuracy);
            AutoPauseDetector.Transition got = step.pausedMode
                    ? detector.onAutoPausedPoint(sample)
                    : detector.onActivePoint(sample);
            assertEquals("at t=" + step.t + "s in " + (step.pausedMode ? "paused" : "active") + " mode",
                    step.expect, got);
        }
    }

    @Test
    public void disabledConfigNeverAutoPauses() {
        run(false, 5,
                active(1, 0.0, AutoPauseDetector.Transition.NONE),
                active(10, 0.0, AutoPauseDetector.Transition.NONE),
                active(60, 0.0, AutoPauseDetector.Transition.NONE));
    }

    @Test
    public void autoPausesOnceStillnessReachesTheDelay() {
        run(true, 5,
                active(1, 0.0, AutoPauseDetector.Transition.NONE),
                active(4, 0.0, AutoPauseDetector.Transition.NONE),
                active(5, 0.0, AutoPauseDetector.Transition.AUTO_PAUSE));
    }

    @Test
    public void reportedSpeedAboveTheThresholdResetsTheStillnessTimer() {
        run(true, 5,
                active(3, 0.0, AutoPauseDetector.Transition.NONE),
                active(4, 2.0, AutoPauseDetector.Transition.NONE),
                active(8, 0.0, AutoPauseDetector.Transition.NONE),
                active(9, 0.0, AutoPauseDetector.Transition.AUTO_PAUSE));
    }

    @Test
    public void unreliableAccuracyIsNeverCountedAsMovement() {
        run(true, 5,
                activeCoarse(1, 10.0, AutoPauseDetector.Transition.NONE),
                active(5, 0.0, AutoPauseDetector.Transition.AUTO_PAUSE));
    }

    @Test
    public void displacementDerivedSpeedIsUsedWhenReportedSpeedIsAbsent() {
        run(true, 5,
                activeAt(0, 38.7, AutoPauseDetector.Transition.NONE),
                activeAt(1, 38.7009, AutoPauseDetector.Transition.NONE),
                activeAt(2, 38.7009, AutoPauseDetector.Transition.NONE),
                activeAt(6, 38.7009, AutoPauseDetector.Transition.AUTO_PAUSE));
    }

    @Test
    public void speedlessJitterWithinTheAccuracyRadiusIsNotMovement() {
        run(true, 5,
                activeAt(0, 38.7, AutoPauseDetector.Transition.NONE),
                activeAt(1, 38.70003, AutoPauseDetector.Transition.NONE),
                activeAt(2, 38.7, AutoPauseDetector.Transition.NONE),
                activeAt(5, 38.70003, AutoPauseDetector.Transition.AUTO_PAUSE));
    }

    @Test
    public void autoResumesOnlyAfterEnoughConsecutiveMovingSamples() {
        run(true, 5,
                paused(1, 2.0, AutoPauseDetector.Transition.NONE),
                paused(2, 2.0, AutoPauseDetector.Transition.NONE),
                paused(3, 2.0, AutoPauseDetector.Transition.AUTO_RESUME));
    }

    @Test
    public void aSingleStillSampleResetsTheConsecutiveMovingCounter() {
        run(true, 5,
                paused(1, 2.0, AutoPauseDetector.Transition.NONE),
                paused(2, 2.0, AutoPauseDetector.Transition.NONE),
                paused(3, 0.0, AutoPauseDetector.Transition.NONE),
                paused(4, 2.0, AutoPauseDetector.Transition.NONE),
                paused(5, 2.0, AutoPauseDetector.Transition.NONE),
                paused(6, 2.0, AutoPauseDetector.Transition.AUTO_RESUME));
    }

    @Test
    public void unreliableSamplesNeverCountTowardAutoResume() {
        run(true, 5,
                pausedCoarse(1, 5.0, AutoPauseDetector.Transition.NONE),
                pausedCoarse(2, 5.0, AutoPauseDetector.Transition.NONE),
                pausedCoarse(3, 5.0, AutoPauseDetector.Transition.NONE),
                pausedCoarse(4, 5.0, AutoPauseDetector.Transition.NONE));
    }

    /** The pause is back-dated to when movement stopped, so the delay is not recorded as time. */
    @Test
    public void pauseIsBackDatedToTheLastMovement() {
        AutoPauseDetector detector = new AutoPauseDetector(true, 5000L);
        detector.reset(0L);
        assertEquals(AutoPauseDetector.Transition.NONE,
                detector.onActivePoint(new AutoPauseDetector.Sample(2000L, LAT, LON, 2.0, 5.0)));
        assertEquals(Long.valueOf(2000L), detector.getLastMovementAtMillis());
        assertEquals(AutoPauseDetector.Transition.AUTO_PAUSE,
                detector.onActivePoint(new AutoPauseDetector.Sample(7000L, LAT, LON, 0.0, 5.0)));
        assertEquals(Long.valueOf(2000L), detector.getLastMovementAtMillis());
    }

    /** Nothing is remembered before the first sample, and a reset clears the stillness anchor. */
    @Test
    public void resetClearsTheAnchor() {
        AutoPauseDetector detector = new AutoPauseDetector(true, 5000L);
        assertNull(detector.getLastMovementAtMillis());
        detector.reset(1000L);
        assertEquals(Long.valueOf(1000L), detector.getLastMovementAtMillis());
        detector.reset(null);
        assertNull(detector.getLastMovementAtMillis());
    }

    /** Sanity check on the distance used by the displacement branch: one degree of latitude is ~111 km. */
    @Test
    public void haversineMatchesAKnownDistance() {
        double metres = AutoPauseDetector.haversineMeters(38.7, -9.1, 38.7009, -9.1);
        assertTrue("expected about 100 m, got " + metres, metres > 95 && metres < 105);
    }
}
