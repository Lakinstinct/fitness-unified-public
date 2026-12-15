package app.fitnessunified;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

/**
 * The barometer's two halves: pressure to altitude, and the gate that stops a noisy sensor from
 * inventing a climb. There are no upstream vectors for this because neither upstream reads a pressure
 * sensor; the numbers here come from the standard atmosphere formula and from what a gate has to do.
 */
public class BarometerTest {

    @Test
    public void standardPressureIsSeaLevel() {
        assertEquals(0.0, Barometer.altitudeMeters(1013.25), 0.5);
    }

    @Test
    public void knownPressuresGiveKnownAltitudes() {
        // 1000 hPa is about 111 m, 900 hPa about 988 m, 800 hPa about 1949 m, by the same formula
        // every altimeter uses.
        assertEquals(111, Barometer.altitudeMeters(1000), 5);
        assertEquals(988, Barometer.altitudeMeters(900), 10);
        assertEquals(1949, Barometer.altitudeMeters(800), 15);
    }

    @Test
    public void oneHectopascalIsAboutEightMetres() {
        double low = Barometer.altitudeMeters(1000);
        double high = Barometer.altitudeMeters(999);
        assertTrue("one hPa should be roughly 8 m near sea level, got " + (high - low),
                high - low > 6 && high - low < 10);
    }

    @Test
    public void nonsensePressureIsNaN() {
        assertTrue(Double.isNaN(Barometer.altitudeMeters(0)));
        assertTrue(Double.isNaN(Barometer.altitudeMeters(-5)));
        assertTrue(Double.isNaN(Barometer.altitudeMeters(Double.NaN)));
    }

    @Test
    public void aSteadyClimbIsCountedToWithinTheGate() {
        Barometer.Gain gain = new Barometer.Gain(3);
        for (int i = 0; i <= 30; i++) gain.feed(100 + i);
        assertEquals(30, gain.gainMeters(), 3.1);
        assertEquals(0, gain.lossMeters(), 0.001);
    }

    @Test
    public void aSteadyDescentIsLossNotGain() {
        Barometer.Gain gain = new Barometer.Gain(3);
        for (int i = 0; i <= 30; i++) gain.feed(130 - i);
        assertEquals(30, gain.lossMeters(), 3.1);
        assertEquals(0, gain.gainMeters(), 0.001);
    }

    @Test
    public void noiseAroundAValueAddsNothing() {
        Barometer.Gain gain = new Barometer.Gain(3);
        double[] wobble = {100, 101.5, 99.5, 100.8, 99.2, 100.4, 99.9, 100.6};
        for (double altitude : wobble) gain.feed(altitude);
        assertEquals("a wobble smaller than the gate is not a climb", 0.0, gain.gainMeters(), 0.001);
        assertEquals(0.0, gain.lossMeters(), 0.001);
    }

    @Test
    public void upThenDownCountsBoth() {
        Barometer.Gain gain = new Barometer.Gain(3);
        for (int i = 0; i <= 20; i++) gain.feed(100 + i);
        for (int i = 0; i <= 20; i++) gain.feed(120 - i);
        assertEquals(20, gain.gainMeters(), 3.1);
        assertEquals(20, gain.lossMeters(), 3.1);
    }

    @Test
    public void resetForgetsEverything() {
        Barometer.Gain gain = new Barometer.Gain(3);
        for (int i = 0; i <= 20; i++) gain.feed(100 + i);
        gain.reset();
        assertEquals(0.0, gain.gainMeters(), 0.001);
        // And the next reading seeds a new reference instead of banking a jump.
        gain.feed(500);
        gain.feed(501);
        assertEquals(0.0, gain.gainMeters(), 0.001);
    }
}
