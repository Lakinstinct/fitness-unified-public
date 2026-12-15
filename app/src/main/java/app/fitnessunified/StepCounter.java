package app.fitnessunified;

/**
 * Steps taken during one recording, from the phone's step counter.
 *
 * The step counter is cumulative since the phone booted, so a recording counts the difference from
 * where it started. The approach is FitoTrack's (its {@code StepTrackingService} does the same thing
 * in a foreground service); ours needs no service of its own because the recorder already runs as one.
 *
 * Two cases the arithmetic has to survive, both real:
 *
 * - The counter resets to zero when the phone reboots, so a value below the last one is a new
 *   baseline, not minus ten thousand steps.
 * - The first reading only sets the baseline. Counting it as steps would credit the recording with
 *   every step since the phone was switched on.
 *
 * Why have this at all, when Health Connect also carries steps: a treadmill walk has no GPS to infer
 * movement from, and the share card shows steps. If Health Connect's numbers for the period turn out
 * good on his phone, this is the cheaper route that needs no health permission.
 */
final class StepCounter {

    private long baseline = -1;
    private long counted = 0;
    private long last = -1;

    /** Feeds one cumulative counter reading and returns the steps counted so far in this recording. */
    long feed(long counterValue) {
        if (counterValue < 0) return counted;
        if (baseline < 0) {
            // First reading of the recording: the baseline, not steps.
            baseline = counterValue;
            last = counterValue;
            return counted;
        }
        if (counterValue < last) {
            // The counter went backwards: the phone rebooted mid-recording. Start counting from here
            // and keep what was already counted.
            baseline = counterValue;
            last = counterValue;
            return counted;
        }
        long delta = counterValue - last;
        counted += delta;
        last = counterValue;
        return counted;
    }

    long steps() {
        return counted;
    }

    boolean hasBaseline() {
        return baseline >= 0;
    }

    void reset() {
        baseline = -1;
        counted = 0;
        last = -1;
    }
}
