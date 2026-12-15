package app.fitnessunified;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.text.DecimalFormatSymbols;
import java.util.Locale;

/**
 * The sentence spoken for one announcement, built from the page's own localized templates.
 *
 * Ported from Endurain's phone app ({@code AnnouncementSpeechBuilder}, endurain-flutter v0.13.0,
 * commit f229835, AGPL-3.0). The design is theirs and it is the right one for us: the page resolves
 * every localized string once, from its own translations, and leaves sentinels in place, so the
 * native side never has to know a language. Native only substitutes values.
 *
 *   distance unit template   "1.0 km"     with {value} where the number goes
 *   metric unit template     "5:30 min/km" with {value}
 *   message template         "{distance} in {duration}, {lapMetric} for the last lap,
 *                             {overallMetric} overall"
 *
 * Decimal numbers carry the announcement locale's separator, because a text-to-speech engine reading
 * German would take "1.5" as fifteen: the glyph is localized, the digits stay ASCII and no grouping
 * separator is ever inserted.
 */
final class AnnouncementSpeech {

    static final String PLACEHOLDER_VALUE = "{value}";
    static final String PLACEHOLDER_DISTANCE = "{distance}";
    static final String PLACEHOLDER_DURATION = "{duration}";
    static final String PLACEHOLDER_LAP_METRIC = "{lapMetric}";
    static final String PLACEHOLDER_OVERALL_METRIC = "{overallMetric}";

    private static final double METERS_PER_KILOMETER = 1000.0;
    private static final double METERS_PER_MILE = 1609.344;
    /** Roughly 10.8 km/h; only used to render the settings preview. */
    private static final double SAMPLE_SPEED_METERS_PER_SECOND = 3.0;
    /** Slowest speed with a spoken pace, 0.25 m/s: slower is standing still. */
    private static final double MIN_PACE_METERS_PER_SECOND = 0.25;

    private AnnouncementSpeech() { }

    /** The sentence for the instant a threshold was crossed, already interpolated to it. */
    static String build(AnnouncementState state, double distanceMeters, int elapsedSeconds) {
        double displayDistance = state.useImperialUnits
                ? distanceMeters / METERS_PER_MILE
                : distanceMeters / METERS_PER_KILOMETER;
        String distanceText = state.distanceUnitTemplate.replace(
                PLACEHOLDER_VALUE, formatDecimal(displayDistance, state.languageTag));
        String durationText = formatClock(elapsedSeconds);
        String lapMetricText = buildMetricText(state,
                Math.max(0.0, distanceMeters - state.lastAnnouncementDistanceMeters),
                Math.max(0, elapsedSeconds - state.lastAnnouncementElapsedSeconds));
        String overallMetricText = buildMetricText(state, distanceMeters, elapsedSeconds);

        return state.messageTemplate
                .replace(PLACEHOLDER_DISTANCE, distanceText)
                .replace(PLACEHOLDER_DURATION, durationText)
                .replace(PLACEHOLDER_LAP_METRIC, lapMetricText)
                .replace(PLACEHOLDER_OVERALL_METRIC, overallMetricText);
    }

    /** The sentence the settings screen previews: the user's own interval, at a sample pace. */
    static String buildPreview(AnnouncementState state) {
        double distanceMeters;
        int elapsedSeconds;
        if (state.isTimeBased()) {
            elapsedSeconds = state.timeIntervalSeconds;
            distanceMeters = SAMPLE_SPEED_METERS_PER_SECOND * elapsedSeconds;
        } else {
            distanceMeters = state.distanceIntervalMeters;
            elapsedSeconds = (int) Math.round(distanceMeters / SAMPLE_SPEED_METERS_PER_SECOND);
        }
        return build(state, distanceMeters, elapsedSeconds);
    }

    private static String buildMetricText(AnnouncementState state, double distanceMeters, int elapsedSeconds) {
        boolean isPace = !AnnouncementState.METRIC_SPEED.equals(state.metric);
        if (isPace && elapsedSeconds > 0
                && distanceMeters / elapsedSeconds < MIN_PACE_METERS_PER_SECOND) {
            return state.noPaceMessage.isEmpty() ? state.metricLabel : state.noPaceMessage;
        }
        String value = isPace
                ? formatPace(state, distanceMeters, elapsedSeconds)
                : formatSpeed(state, distanceMeters, elapsedSeconds);
        if (value == null) return state.metricLabel;
        String valueWithUnit = state.metricUnitTemplate.replace(PLACEHOLDER_VALUE, value);
        return (state.metricLabel + " " + valueWithUnit).trim();
    }

    private static String formatPace(AnnouncementState state, double distanceMeters, int elapsedSeconds) {
        if (distanceMeters <= 0.0) return null;
        double unitMeters = state.useImperialUnits ? METERS_PER_MILE : METERS_PER_KILOMETER;
        double secondsPerUnit = elapsedSeconds / (distanceMeters / unitMeters);
        if (Double.isNaN(secondsPerUnit) || Double.isInfinite(secondsPerUnit) || secondsPerUnit < 0) return null;
        return formatClock((int) Math.round(secondsPerUnit));
    }

    private static String formatSpeed(AnnouncementState state, double distanceMeters, int elapsedSeconds) {
        if (distanceMeters < 0.0 || elapsedSeconds <= 0) return null;
        double unitMeters = state.useImperialUnits ? METERS_PER_MILE : METERS_PER_KILOMETER;
        double unitsPerHour = distanceMeters / unitMeters * 3600.0 / elapsedSeconds;
        if (Double.isNaN(unitsPerHour) || Double.isInfinite(unitsPerHour) || unitsPerHour < 0.0) return null;
        return formatDecimal(unitsPerHour, state.languageTag);
    }

    /** One decimal place, with the locale's separator, rounded half to even as theirs does. */
    static String formatDecimal(double value, String languageTag) {
        Locale locale = (languageTag == null || languageTag.trim().isEmpty())
                ? Locale.US : Locale.forLanguageTag(languageTag);
        char separator = DecimalFormatSymbols.getInstance(locale).getDecimalSeparator();
        String plain = BigDecimal.valueOf(value).setScale(1, RoundingMode.HALF_EVEN).toPlainString();
        return plain.replace('.', separator);
    }

    /** {@code H:MM:SS} once an hour has passed, otherwise {@code M:SS}. */
    static String formatClock(int totalSeconds) {
        int safe = Math.max(0, totalSeconds);
        int hours = safe / 3600;
        int minutes = (safe % 3600) / 60;
        int seconds = safe % 60;
        return hours > 0
                ? String.format(Locale.US, "%d:%02d:%02d", hours, minutes, seconds)
                : String.format(Locale.US, "%d:%02d", minutes, seconds);
    }
}
