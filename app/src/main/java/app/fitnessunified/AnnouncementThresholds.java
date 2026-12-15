package app.fitnessunified;

/**
 * Pure calculation of the latest announcement threshold a cumulative value crossed.
 *
 * Ported from Endurain's phone app ({@code AnnouncementThresholdCalculator}, endurain-flutter
 * v0.13.0, commit f229835, AGPL-3.0). Thresholds are multiples of the interval: 1x, 2x, 3x. A
 * threshold counts as crossed the first time the value reaches or passes it, and the caller keeps
 * {@link Crossing#thresholdIndex} as durable state so nothing is announced twice, even across a
 * process restart.
 *
 * {@link Crossing#interpolationFraction} says where between the previous and the new value the
 * threshold actually fell, so the caller can interpolate the other axis and report the values at the
 * threshold instant rather than at the next arbitrary fix. Without it, "every 1 km" announcements
 * would drift later and later on a slow GPS rate. When a gap skips several thresholds only the
 * latest is returned: the older milestones are stale and must not become a speech backlog.
 */
final class AnnouncementThresholds {

    static final class Crossing {
        final int thresholdIndex;
        final double thresholdValue;
        final double interpolationFraction;

        Crossing(int thresholdIndex, double thresholdValue, double interpolationFraction) {
            this.thresholdIndex = thresholdIndex;
            this.thresholdValue = thresholdValue;
            this.interpolationFraction = interpolationFraction;
        }
    }

    private AnnouncementThresholds() { }

    static Crossing latestCrossing(double intervalValue, double previousCumulative,
                                   double newCumulative, int lastAnnouncedIndex) {
        if (intervalValue <= 0.0 || Double.isNaN(intervalValue) || Double.isInfinite(intervalValue)) {
            return null;
        }
        if (newCumulative <= previousCumulative) return null;
        if (Double.isNaN(previousCumulative) || Double.isInfinite(previousCumulative)
                || Double.isNaN(newCumulative) || Double.isInfinite(newCumulative)) {
            return null;
        }
        int newIndex = (int) Math.floor(newCumulative / intervalValue);
        int startIndex = Math.max(lastAnnouncedIndex + 1, 1);
        if (newIndex < startIndex) return null;

        double span = newCumulative - previousCumulative;
        double thresholdValue = intervalValue * newIndex;
        double fraction = span > 0.0
                ? Math.min(1.0, Math.max(0.0, (thresholdValue - previousCumulative) / span))
                : 0.0;
        return new Crossing(newIndex, thresholdValue, fraction);
    }
}
