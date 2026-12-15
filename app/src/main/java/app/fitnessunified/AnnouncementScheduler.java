package app.fitnessunified;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Advances the announcement state on each fix and on each tick of elapsed time, and says what to
 * speak.
 *
 * Ported from Endurain's phone app ({@code AnnouncementScheduler}, endurain-flutter v0.13.0, commit
 * f229835, AGPL-3.0): the crossing maths is {@link AnnouncementThresholds}, the sentence is
 * {@link AnnouncementSpeech}, and this class is only the order of operations and the durable counters.
 *
 * Distance comes from accepted fixes. Elapsed time advances on its own while stationary, so a walk
 * that stops at a light still announces on time, and the caller passes recording time with pauses
 * already excluded.
 */
final class AnnouncementScheduler {

    private AnnouncementScheduler() { }

    /**
     * Feeds an accepted fix.
     *
     * @param isNewSegment true when this fix starts a new track segment, which happens at a
     *     pause/resume boundary or after a long gap. The position seed is reset without adding
     *     distance, so a break in the track can never be mistaken for metres covered.
     */
    static List<String> onFix(AnnouncementState state, double latitude, double longitude,
                              int elapsedSeconds, boolean isNewSegment) {
        if (!state.enabled) return Collections.emptyList();
        if (isNewSegment || state.lastLatitude == null || state.lastLongitude == null) {
            state.lastLatitude = latitude;
            state.lastLongitude = longitude;
            state.lastElapsedSeconds = elapsedSeconds;
            return Collections.emptyList();
        }

        double deltaMeters = GeoDistance.haversineMeters(
                state.lastLatitude, state.lastLongitude, latitude, longitude);
        double newCumulativeDistance = state.cumulativeDistanceMeters + deltaMeters;
        int previousElapsed = state.lastElapsedSeconds;
        int monotonicElapsed = Math.max(previousElapsed, elapsedSeconds);

        AnnouncementThresholds.Crossing crossing = state.isTimeBased()
                ? AnnouncementThresholds.latestCrossing(
                        state.timeIntervalSeconds, previousElapsed, monotonicElapsed,
                        state.lastAnnouncedTimeIndex)
                : AnnouncementThresholds.latestCrossing(
                        state.distanceIntervalMeters, state.cumulativeDistanceMeters,
                        newCumulativeDistance, state.lastAnnouncedDistanceIndex);

        state.cumulativeDistanceMeters = newCumulativeDistance;
        state.lastLatitude = latitude;
        state.lastLongitude = longitude;
        state.lastElapsedSeconds = monotonicElapsed;
        if (crossing == null) return Collections.emptyList();

        int elapsedSpan = monotonicElapsed - previousElapsed;
        double interpolatedDistance;
        int interpolatedElapsed;
        if (state.isTimeBased()) {
            interpolatedElapsed = (int) Math.round(crossing.thresholdValue);
            interpolatedDistance = newCumulativeDistance + crossing.interpolationFraction * deltaMeters;
            state.lastAnnouncedTimeIndex = crossing.thresholdIndex;
        } else {
            interpolatedDistance = crossing.thresholdValue;
            interpolatedElapsed = (int) Math.round(previousElapsed + crossing.interpolationFraction * elapsedSpan);
            state.lastAnnouncedDistanceIndex = crossing.thresholdIndex;
        }
        state.lastAnnouncementDistanceMeters = interpolatedDistance;
        state.lastAnnouncementElapsedSeconds = interpolatedElapsed;

        List<String> out = new ArrayList<>(1);
        out.add(AnnouncementSpeech.build(state, interpolatedDistance, interpolatedElapsed));
        return out;
    }

    /**
     * Advances a time-based schedule without a location fix, for a recording that is standing still
     * or has no GPS. Distance stays at the last value accumulated, so the overall pace it speaks is
     * the last known one rather than a guess.
     */
    static List<String> onElapsedTime(AnnouncementState state, int elapsedSeconds) {
        if (!state.enabled || !state.isTimeBased()) return Collections.emptyList();
        int monotonicElapsed = Math.max(state.lastElapsedSeconds, elapsedSeconds);
        // The durable index is authoritative: elapsed state may already have advanced past a
        // threshold that a resumed fix never announced.
        AnnouncementThresholds.Crossing crossing = AnnouncementThresholds.latestCrossing(
                state.timeIntervalSeconds, 0.0, monotonicElapsed, state.lastAnnouncedTimeIndex);
        state.lastElapsedSeconds = monotonicElapsed;
        if (crossing == null) return Collections.emptyList();

        int crossingElapsed = (int) Math.round(crossing.thresholdValue);
        state.lastAnnouncedTimeIndex = crossing.thresholdIndex;
        state.lastAnnouncementDistanceMeters = state.cumulativeDistanceMeters;
        state.lastAnnouncementElapsedSeconds = crossingElapsed;

        List<String> out = new ArrayList<>(1);
        out.add(AnnouncementSpeech.build(state, state.cumulativeDistanceMeters, crossingElapsed));
        return out;
    }
}
