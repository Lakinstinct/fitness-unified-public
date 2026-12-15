package app.fitnessunified;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/** Counting steps from a counter that has been running since the phone booted. */
public class StepCounterTest {

    @Test
    public void theFirstReadingIsOnlyABaseline() {
        StepCounter counter = new StepCounter();
        assertFalse(counter.hasBaseline());
        assertEquals(0, counter.feed(123_456));
        assertTrue(counter.hasBaseline());
        assertEquals("every step since boot must not be credited to the recording", 0, counter.steps());
    }

    @Test
    public void stepsAreCountedFromTheBaseline() {
        StepCounter counter = new StepCounter();
        counter.feed(1000);
        assertEquals(50, counter.feed(1050));
        assertEquals(120, counter.feed(1120));
    }

    @Test
    public void aRebootMidRecordingDoesNotSubtractSteps() {
        StepCounter counter = new StepCounter();
        counter.feed(9000);
        assertEquals(100, counter.feed(9100));
        // The phone reboots: the counter restarts near zero.
        assertEquals("a reboot keeps what was counted and starts a new baseline", 100, counter.feed(40));
        assertEquals(160, counter.feed(100));
    }

    @Test
    public void repeatedReadingsAddNothing() {
        StepCounter counter = new StepCounter();
        counter.feed(500);
        counter.feed(600);
        assertEquals(100, counter.feed(600));
        assertEquals(100, counter.feed(600));
    }

    @Test
    public void nonsenseIsIgnored() {
        StepCounter counter = new StepCounter();
        counter.feed(500);
        counter.feed(560);
        assertEquals(60, counter.feed(-1));
    }

    @Test
    public void resetStartsOver() {
        StepCounter counter = new StepCounter();
        counter.feed(100);
        counter.feed(200);
        counter.reset();
        assertEquals(0, counter.steps());
        assertEquals(0, counter.feed(900));
        assertEquals(10, counter.feed(910));
    }
}
