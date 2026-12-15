package app.fitnessunified;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/** The countdown's rules: the range, the rounding that keeps 1 visible to the end, and the cues. */
public class StartCountdownTest {

    @Test
    public void zeroAndBelowMeanNoCountdown() {
        assertEquals(0, StartCountdown.clampSeconds(0));
        assertEquals(0, StartCountdown.clampSeconds(-5));
    }

    @Test
    public void lengthsAreClampedToWhatAPersonMeans() {
        assertEquals(3, StartCountdown.clampSeconds(1));
        assertEquals(3, StartCountdown.clampSeconds(2));
        assertEquals(10, StartCountdown.clampSeconds(10));
        assertEquals(60, StartCountdown.clampSeconds(61));
        assertEquals(60, StartCountdown.clampSeconds(600));
    }

    @Test
    public void secondsShownAreRoundedUp() {
        long now = 1_000_000L;
        assertEquals(10, StartCountdown.remainingSeconds(now + 10_000L, now));
        assertEquals(10, StartCountdown.remainingSeconds(now + 9_001L, now));
        assertEquals(9, StartCountdown.remainingSeconds(now + 9_000L, now));
        // One stays on screen until the very end.
        assertEquals(1, StartCountdown.remainingSeconds(now + 1L, now));
        assertEquals(0, StartCountdown.remainingSeconds(now, now));
        assertEquals(0, StartCountdown.remainingSeconds(now - 5_000L, now));
    }

    @Test
    public void onlyTheLastThreeSecondsAreCuedAndOnlyOnce() {
        assertFalse(StartCountdown.shouldCue(10, -1));
        assertFalse(StartCountdown.shouldCue(4, 5));
        assertTrue(StartCountdown.shouldCue(3, 4));
        assertTrue(StartCountdown.shouldCue(2, 3));
        assertTrue(StartCountdown.shouldCue(1, 2));
        assertFalse("the same second is never spoken twice", StartCountdown.shouldCue(3, 3));
        assertFalse("zero is the start cue, not a count", StartCountdown.shouldCue(0, 1));
    }

    @Test
    public void cueTextComesFromThePage() {
        assertEquals("3", StartCountdown.cue("", 3));
        assertEquals("3", StartCountdown.cue(null, 3));
        assertEquals("3 seconds", StartCountdown.cue("{seconds} seconds", 3));
        assertEquals("Noch 2", StartCountdown.cue("Noch {seconds}", 2));
    }
}
