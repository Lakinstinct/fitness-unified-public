package app.fitnessunified;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

/** The sentence: sentinel substitution, the clock format, and the decimal separator per locale. */
public class AnnouncementSpeechTest {

    private static AnnouncementState state() {
        AnnouncementState s = new AnnouncementState();
        s.enabled = true;
        s.languageTag = "en-GB";
        s.metric = AnnouncementState.METRIC_PACE;
        s.distanceUnitTemplate = "{value} km";
        s.metricUnitTemplate = "{value} min/km";
        s.metricLabel = "Pace";
        s.messageTemplate = "{distance} in {duration}, lap {lapMetric}, overall {overallMetric}";
        return s;
    }

    @Test
    public void substitutesEveryFragment() {
        AnnouncementState s = state();
        String spoken = AnnouncementSpeech.build(s, 1000, 300);
        assertEquals("1.0 km in 5:00, lap Pace 5:00 min/km, overall Pace 5:00 min/km", spoken);
    }

    @Test
    public void lapUsesTheDistanceSinceTheLastAnnouncement() {
        AnnouncementState s = state();
        s.lastAnnouncementDistanceMeters = 0;
        s.lastAnnouncementElapsedSeconds = 0;
        String first = AnnouncementSpeech.build(s, 1000, 300);
        s.lastAnnouncementDistanceMeters = 1000;
        s.lastAnnouncementElapsedSeconds = 300;
        String second = AnnouncementSpeech.build(s, 2000, 660);
        assertEquals("1.0 km in 5:00, lap Pace 5:00 min/km, overall Pace 5:00 min/km", first);
        assertEquals("2.0 km in 11:00, lap Pace 6:00 min/km, overall Pace 5:30 min/km", second);
    }

    @Test
    public void speedInsteadOfPace() {
        AnnouncementState s = state();
        s.metric = AnnouncementState.METRIC_SPEED;
        s.metricUnitTemplate = "{value} km/h";
        s.metricLabel = "Speed";
        String spoken = AnnouncementSpeech.build(s, 5000, 600);
        assertEquals("5.0 km in 10:00, lap Speed 30.0 km/h, overall Speed 30.0 km/h", spoken);
    }

    @Test
    public void slowerThanWalkingSaysNoPace() {
        AnnouncementState s = state();
        s.noPaceMessage = "no pace";
        String spoken = AnnouncementSpeech.build(s, 10, 300);
        assertEquals("0.0 km in 5:00, lap no pace, overall no pace", spoken);
    }

    @Test
    public void imperialUnits() {
        AnnouncementState s = state();
        s.useImperialUnits = true;
        s.distanceUnitTemplate = "{value} mi";
        s.metricUnitTemplate = "{value} min/mi";
        String spoken = AnnouncementSpeech.build(s, 1609.344, 600);
        assertEquals("1.0 mi in 10:00, lap Pace 10:00 min/mi, overall Pace 10:00 min/mi", spoken);
    }

    @Test
    public void germanSpeaksAComma() {
        AnnouncementState s = state();
        s.languageTag = "de-DE";
        s.distanceUnitTemplate = "{value} km";
        String spoken = AnnouncementSpeech.build(s, 1500, 480);
        assertEquals("1,5 km in 8:00, lap Pace 5:20 min/km, overall Pace 5:20 min/km", spoken);
    }

    @Test
    public void clockFormatRollsIntoHours() {
        assertEquals("0:59", AnnouncementSpeech.formatClock(59));
        assertEquals("9:59", AnnouncementSpeech.formatClock(599));
        assertEquals("1:00:00", AnnouncementSpeech.formatClock(3600));
        assertEquals("2:03:04", AnnouncementSpeech.formatClock(7384));
        assertEquals("0:00", AnnouncementSpeech.formatClock(-5));
    }

    @Test
    public void previewStatesTheConfiguredInterval() {
        AnnouncementState s = state();
        s.intervalUnit = AnnouncementState.UNIT_DISTANCE;
        s.distanceIntervalMeters = 1000;
        assertEquals("1.0 km in 5:33, lap Pace 5:33 min/km, overall Pace 5:33 min/km",
                AnnouncementSpeech.buildPreview(s));
        s.intervalUnit = AnnouncementState.UNIT_TIME;
        s.timeIntervalSeconds = 300;
        assertEquals("0.9 km in 5:00, lap Pace 5:33 min/km, overall Pace 5:33 min/km",
                AnnouncementSpeech.buildPreview(s));
    }
}
