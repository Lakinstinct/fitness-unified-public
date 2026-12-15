package app.fitnessunified;

/**
 * The start countdown's rules, kept out of the service so they can be tested without Android.
 *
 * The behaviour is Endurain's: the countdown is off at 0 and otherwise 3 to 60 seconds, the seconds
 * shown are the time left rounded up so 1 stays visible until the very end and 0 only once it has
 * passed, and each of the last three seconds is spoken. Their phone app drives the visible countdown
 * from the UI, but the timer itself has to live here: Android freezes the WebView within seconds of
 * the app going to the background, which would stall a countdown driven by the page.
 */
final class StartCountdown {

    /** Shortest countdown a person means when they ask for one. */
    static final int MIN_SECONDS = 3;
    /** Longest countdown Endurain offers, and plenty for a start line. */
    static final int MAX_SECONDS = 60;
    /** How many of the final seconds are spoken. */
    static final int CUE_SECONDS = 3;

    private StartCountdown() { }

    /** 0 means no countdown; anything else is clamped to the range a person meant. */
    static int clampSeconds(int seconds) {
        if (seconds <= 0) return 0;
        return Math.max(MIN_SECONDS, Math.min(MAX_SECONDS, seconds));
    }

    /** Whole seconds left, rounded up: 1 until the end, 0 once the countdown has passed. */
    static int remainingSeconds(long endsAtMillis, long nowMillis) {
        long left = endsAtMillis - nowMillis;
        if (left <= 0) return 0;
        return (int) Math.ceil(left / 1000.0);
    }

    /** Whether this remaining second should be spoken. */
    static boolean shouldCue(int remaining, int lastCueSpoken) {
        return remaining > 0 && remaining <= CUE_SECONDS && remaining != lastCueSpoken;
    }

    /** The spoken line for a remaining second: the page's template with {seconds}, or the number. */
    static String cue(String template, int remaining) {
        if (template == null || template.trim().isEmpty()) return String.valueOf(remaining);
        return template.replace("{seconds}", String.valueOf(remaining));
    }
}
