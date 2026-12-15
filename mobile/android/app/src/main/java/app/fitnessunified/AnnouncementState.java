package app.fitnessunified;

import org.json.JSONObject;

/**
 * What the page told the recorder about spoken announcements, plus the durable counters that stop a
 * threshold being spoken twice.
 *
 * The configuration half is a port of Endurain's {@code AnnouncementStateData} (endurain-flutter
 * v0.13.0, commit f229835, AGPL-3.0); the design is theirs. The page resolves every localized string
 * once and leaves sentinels in it, so a recording keeps announcing while the app is in the background
 * or the WebView is frozen, and the native side never reaches back for a translation.
 *
 * Unlike theirs, this is a plain mutable object: it lives behind the recording service's lock, and one
 * recording owns it, so copying it on every fix would only make the code longer.
 */
final class AnnouncementState {

    static final String UNIT_DISTANCE = "distance";
    static final String UNIT_TIME = "time";
    static final String METRIC_PACE = "pace";
    static final String METRIC_SPEED = "speed";

    // Configuration, set once at the start and replaceable mid-recording.
    boolean enabled;
    boolean duckOtherAudio = true;
    String intervalUnit = UNIT_DISTANCE;
    double distanceIntervalMeters = 1000;
    int timeIntervalSeconds = 300;
    boolean useImperialUnits;
    String metric = METRIC_PACE;
    String languageTag = "";
    String distanceUnitTemplate = "";
    String metricUnitTemplate = "";
    String metricLabel = "";
    String messageTemplate = "";
    String autoPausedMessage = "";
    String autoResumedMessage = "";
    String noPaceMessage = "";

    // Progress, owned by the scheduler.
    double cumulativeDistanceMeters = 0.0;
    int lastAnnouncedDistanceIndex = 0;
    int lastAnnouncedTimeIndex = 0;
    Double lastLatitude = null;
    Double lastLongitude = null;
    int lastElapsedSeconds = 0;
    double lastAnnouncementDistanceMeters = 0.0;
    int lastAnnouncementElapsedSeconds = 0;

    boolean isTimeBased() {
        return UNIT_TIME.equals(intervalUnit);
    }

    /** The spoken line when the recorder pauses or resumes itself, or null when there is none. */
    String transitionMessage(boolean autoPaused) {
        String text = autoPaused ? autoPausedMessage : autoResumedMessage;
        return (text == null || text.trim().isEmpty()) ? null : text;
    }

    /**
     * Reads the configuration the page passes to {@code start} or {@code setAnnouncements}. Returns
     * null when it carries no language tag, which is how the page says announcements are off.
     */
    static AnnouncementState fromJson(JSONObject json) {
        if (json == null) return null;
        String languageTag = json.optString("languageTag", "").trim();
        if (languageTag.isEmpty()) return null;
        AnnouncementState s = new AnnouncementState();
        s.enabled = json.optBoolean("enabled", false);
        s.duckOtherAudio = json.optBoolean("duckOtherAudio", true);
        String unit = json.optString("intervalUnit", UNIT_DISTANCE);
        s.intervalUnit = UNIT_TIME.equals(unit) ? UNIT_TIME : UNIT_DISTANCE;
        double distance = json.optDouble("distanceIntervalMeters", 1000);
        s.distanceIntervalMeters = clamp(distance, 100, 50000);
        int time = json.optInt("timeIntervalSeconds", 300);
        s.timeIntervalSeconds = (int) clamp(time, 60, 3600);
        s.useImperialUnits = json.optBoolean("useImperialUnits", false);
        s.metric = METRIC_SPEED.equals(json.optString("metric", METRIC_PACE)) ? METRIC_SPEED : METRIC_PACE;
        s.languageTag = languageTag;
        s.distanceUnitTemplate = json.optString("distanceUnitTemplate", "");
        s.metricUnitTemplate = json.optString("metricUnitTemplate", "");
        s.metricLabel = json.optString("metricLabel", "");
        s.messageTemplate = json.optString("messageTemplate", "");
        s.autoPausedMessage = json.optString("autoPausedMessage", "");
        s.autoResumedMessage = json.optString("autoResumedMessage", "");
        s.noPaceMessage = json.optString("noPaceMessage", "");
        return s;
    }

    private static double clamp(double value, double min, double max) {
        if (Double.isNaN(value)) return min;
        return Math.min(max, Math.max(min, value));
    }
}
