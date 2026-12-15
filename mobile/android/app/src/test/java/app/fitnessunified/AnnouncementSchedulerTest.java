package app.fitnessunified;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import java.util.List;
import org.junit.Test;

/**
 * The scheduler's order of operations, on the cases that would embarrass us on a run: the sentence at
 * the threshold instant, no repeat of a milestone, no distance across a segment break, and a
 * time-based schedule that keeps announcing while standing still.
 *
 * The templates below stand in for what the page sends; the shape is Endurain's (see
 * {@link AnnouncementSpeech}).
 */
public class AnnouncementSchedulerTest {

    private static AnnouncementState state(boolean timeBased) {
        AnnouncementState s = new AnnouncementState();
        s.enabled = true;
        s.languageTag = "en-GB";
        s.intervalUnit = timeBased ? AnnouncementState.UNIT_TIME : AnnouncementState.UNIT_DISTANCE;
        s.distanceIntervalMeters = 1000;
        s.timeIntervalSeconds = 300;
        s.metric = AnnouncementState.METRIC_PACE;
        s.distanceUnitTemplate = "{value} km";
        s.metricUnitTemplate = "{value} min/km";
        s.metricLabel = "Pace";
        s.messageTemplate = "{distance} in {duration}, lap {lapMetric}, overall {overallMetric}";
        s.noPaceMessage = "no pace";
        return s;
    }

    /**
     * A degree of latitude is 111.19 km on this sphere, so this is 1.011 km north: comfortably past
     * the 1 km threshold, and not far enough to reach the next one.
     */
    private static final double ONE_KM_NORTH = 0.0091;

    @Test
    public void firstFixOnlySeedsTheSegment() {
        AnnouncementState s = state(false);
        assertTrue(AnnouncementScheduler.onFix(s, 38.7, -9.1, 0, true).isEmpty());
        assertEquals(0.0, s.cumulativeDistanceMeters, 0.0001);
    }

    @Test
    public void aSegmentBreakAddsNoDistance() {
        AnnouncementState s = state(false);
        AnnouncementScheduler.onFix(s, 38.7, -9.1, 0, true);
        List<String> afterBreak = AnnouncementScheduler.onFix(s, 39.5, -9.1, 60, true);
        assertTrue("a break must not add the jump", afterBreak.isEmpty());
        assertEquals(0.0, s.cumulativeDistanceMeters, 0.0001);
    }

    @Test
    public void crossingOneKilometreAnnouncesOnceAtTheThreshold() {
        AnnouncementState s = state(false);
        AnnouncementScheduler.onFix(s, 38.7, -9.1, 0, true);
        List<String> first = AnnouncementScheduler.onFix(s, 38.7 + ONE_KM_NORTH, -9.1, 300, false);
        assertEquals(1, first.size());
        String spoken = first.get(0);
        assertTrue("speaks the threshold distance: " + spoken, spoken.startsWith("1.0 km in "));
        // The duration is interpolated to the instant the kilometre was crossed, not to this fix.
        assertTrue("speaks the duration at the threshold: " + spoken, spoken.startsWith("1.0 km in 4:5"));
        assertEquals(1, s.lastAnnouncedDistanceIndex);

        // The next fix is past the same threshold and short of the next: nothing more is said.
        assertTrue(AnnouncementScheduler.onFix(s, 38.7 + ONE_KM_NORTH + 0.001, -9.1, 310, false).isEmpty());
    }

    @Test
    public void aSkippedMilestoneAnnouncesOnlyTheLatest() {
        AnnouncementState s = state(false);
        AnnouncementScheduler.onFix(s, 38.7, -9.1, 0, true);
        List<String> spoken = AnnouncementScheduler.onFix(s, 38.7 + 3.2 * ONE_KM_NORTH, -9.1, 900, false);
        assertEquals(1, spoken.size());
        assertTrue("announces 3 km, not 1 and 2: " + spoken.get(0), spoken.get(0).startsWith("3.0 km in "));
        assertEquals(3, s.lastAnnouncedDistanceIndex);
    }

    @Test
    public void timeBasedScheduleAnnouncesWhileStandingStill() {
        AnnouncementState s = state(true);
        AnnouncementScheduler.onFix(s, 38.7, -9.1, 0, true);
        assertTrue(AnnouncementScheduler.onElapsedTime(s, 299).isEmpty());
        List<String> spoken = AnnouncementScheduler.onElapsedTime(s, 300);
        assertEquals(1, spoken.size());
        assertTrue("speaks the elapsed time: " + spoken.get(0), spoken.get(0).contains("5:00"));
        assertEquals(1, s.lastAnnouncedTimeIndex);
        // And never twice.
        assertTrue(AnnouncementScheduler.onElapsedTime(s, 300).isEmpty());
        assertTrue(AnnouncementScheduler.onElapsedTime(s, 340).isEmpty());
    }

    @Test
    public void aDistanceScheduleSaysNothingOnTheClock() {
        AnnouncementState s = state(false);
        AnnouncementScheduler.onFix(s, 38.7, -9.1, 0, true);
        assertTrue(AnnouncementScheduler.onElapsedTime(s, 3600).isEmpty());
    }

    @Test
    public void disabledStateSaysNothing() {
        AnnouncementState s = state(false);
        s.enabled = false;
        assertTrue(AnnouncementScheduler.onFix(s, 38.7, -9.1, 0, true).isEmpty());
        assertTrue(AnnouncementScheduler.onFix(s, 39.7, -9.1, 600, false).isEmpty());
        assertTrue(AnnouncementScheduler.onElapsedTime(s, 3600).isEmpty());
    }

    @Test
    public void pauseAndResumeLinesComeFromThePage() {
        AnnouncementState s = state(false);
        s.autoPausedMessage = "Paused";
        s.autoResumedMessage = "Resumed";
        assertEquals("Paused", s.transitionMessage(true));
        assertEquals("Resumed", s.transitionMessage(false));
        s.autoPausedMessage = "   ";
        assertEquals(null, s.transitionMessage(true));
    }
}
