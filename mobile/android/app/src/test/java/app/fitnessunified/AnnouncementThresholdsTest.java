package app.fitnessunified;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import org.junit.Test;

/**
 * The shared announcement-threshold vectors, transcribed from
 * {@code test/fixtures/announcement_threshold_vectors.json} in endurain-project/endurain-flutter
 * v0.13.0 (commit f229835). That file drives Endurain's Kotlin and Swift tests; this holds our port to
 * the same cases. Fractions are compared with a small tolerance, as that file specifies.
 */
public class AnnouncementThresholdsTest {

    private static final double TOLERANCE = 1e-9;

    private static void expect(AnnouncementThresholds.Crossing crossing, int index, double value, double fraction) {
        assertEquals("thresholdIndex", index, crossing.thresholdIndex);
        assertEquals("thresholdValue", value, crossing.thresholdValue, TOLERANCE);
        assertEquals("interpolationFraction", fraction, crossing.interpolationFraction, TOLERANCE);
    }

    @Test
    public void crossesTheFirstThresholdMidSample() {
        expect(AnnouncementThresholds.latestCrossing(1000, 900, 1100, 0), 1, 1000, 0.5);
    }

    @Test
    public void noThresholdReached() {
        assertNull(AnnouncementThresholds.latestCrossing(1000, 100, 900, 0));
    }

    @Test
    public void thresholdAlreadyAnnounced() {
        assertNull(AnnouncementThresholds.latestCrossing(1000, 1100, 1900, 1));
    }

    @Test
    public void landingExactlyOnAThreshold() {
        expect(AnnouncementThresholds.latestCrossing(1000, 900, 1000, 0), 1, 1000, 1.0);
    }

    @Test
    public void startingExactlyOnAThresholdStillAnnouncesItOnceReached() {
        expect(AnnouncementThresholds.latestCrossing(1000, 1000, 1100, 0), 1, 1000, 0.0);
    }

    @Test
    public void gapSkippingSeveralThresholdsReturnsOnlyTheLatest() {
        expect(AnnouncementThresholds.latestCrossing(1000, 900, 3200, 0), 3, 3000, 0.9130434782608695);
    }

    @Test
    public void gapSkippingThresholdsAfterSomeWereAnnounced() {
        expect(AnnouncementThresholds.latestCrossing(1000, 1500, 4500, 1), 4, 4000, 0.8333333333333334);
    }

    @Test
    public void valueDidNotMove() {
        assertNull(AnnouncementThresholds.latestCrossing(1000, 500, 500, 0));
    }

    @Test
    public void valueMovedBackwards() {
        assertNull(AnnouncementThresholds.latestCrossing(1000, 1500, 1400, 0));
    }

    @Test
    public void zeroIntervalIsRejected() {
        assertNull(AnnouncementThresholds.latestCrossing(0, 0, 100, 0));
    }

    @Test
    public void negativeIntervalIsRejected() {
        assertNull(AnnouncementThresholds.latestCrossing(-1000, 0, 5000, 0));
    }

    @Test
    public void negativeLastAnnouncedIndexStartsAtTheFirstThreshold() {
        expect(AnnouncementThresholds.latestCrossing(1000, 900, 1100, -5), 1, 1000, 0.5);
    }

    @Test
    public void timeBasedIntervalOfFiveMinutes() {
        expect(AnnouncementThresholds.latestCrossing(300, 290, 310, 0), 1, 300, 0.5);
    }

    @Test
    public void timeBasedSecondMilestone() {
        expect(AnnouncementThresholds.latestCrossing(300, 590, 610, 1), 2, 600, 0.5);
    }

    @Test
    public void mileIntervalFractionalThreshold() {
        expect(AnnouncementThresholds.latestCrossing(1609.344, 1600, 1700, 0), 1, 1609.344, 0.09344000000000051);
    }

    @Test
    public void announcedIndexAheadOfTheValue() {
        assertNull(AnnouncementThresholds.latestCrossing(1000, 1500, 2500, 5));
    }

    @Test
    public void tinySpanInterpolationIsClampedToOne() {
        expect(AnnouncementThresholds.latestCrossing(1000, 999.9999, 1000.0001, 0), 1, 1000, 0.5);
    }

    @Test
    public void firstSampleFromZeroCrossingTheFirstThresholdInOneJump() {
        expect(AnnouncementThresholds.latestCrossing(1000, 0, 1000, 0), 1, 1000, 1.0);
    }
}
