package app.fitnessunified;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import org.junit.Test;

/**
 * The shared BLE parse vectors, transcribed from endurain-project/endurain-flutter v0.13.0 (commit
 * f229835): {@code ble_cycling_power_vectors.json}, {@code ble_cycling_speed_cadence_vectors.json}
 * and {@code ble_running_speed_cadence_vectors.json}. Those files drive their Dart and Kotlin
 * decoders; ours runs the same cases, so the wire format is proven rather than assumed.
 */
public class BleParsersTest {

    /** Hex as the vector files write it: two characters per byte, big-endian order in the text. */
    private static byte[] hex(String text) {
        if (text == null || text.isEmpty()) return new byte[0];
        int n = text.length() / 2;
        byte[] out = new byte[n];
        for (int i = 0; i < n; i++) {
            out[i] = (byte) Integer.parseInt(text.substring(i * 2, i * 2 + 2), 16);
        }
        return out;
    }

    // Cycling Power Measurement, 0x2A63.

    @Test public void power250Watts() { assertEquals(Integer.valueOf(250), BleParsers.parsePowerWatts(hex("0000FA00"))); }
    @Test public void powerZero() { assertEquals(Integer.valueOf(0), BleParsers.parsePowerWatts(hex("00000000"))); }
    @Test public void powerLargestPositive() { assertEquals(Integer.valueOf(32767), BleParsers.parsePowerWatts(hex("0000FF7F"))); }
    @Test public void powerNegativeIsClampedToZero() { assertEquals(Integer.valueOf(0), BleParsers.parsePowerWatts(hex("0000FFFF"))); }
    @Test public void powerTruncatedIsNull() { assertNull(BleParsers.parsePowerWatts(hex("0000FA"))); }
    @Test public void powerEmptyIsNull() { assertNull(BleParsers.parsePowerWatts(new byte[0])); }

    // CSC Measurement, 0x2A5B: crank counters.

    private static void expectCrank(String hexValue, int revolutions, int eventTime) {
        int[] crank = BleParsers.parseCscCrank(hex(hexValue));
        assertEquals("revolutions", revolutions, crank[0]);
        assertEquals("event time", eventTime, crank[1]);
    }

    @Test public void crankDataOnly() { expectCrank("0210000004", 16, 1024); }
    @Test public void wheelAndCrankData() { expectCrank("0364000000000220000008", 32, 2048); }
    @Test public void crankCountersAtTheirMaximum() { expectCrank("02FFFFFFFF", 65535, 65535); }
    @Test public void noCrankDataIsNull() { assertNull(BleParsers.parseCscCrank(hex("0100000000000000"))); }
    @Test public void truncatedCscIsNull() { assertNull(BleParsers.parseCscCrank(hex("021000"))); }
    @Test public void emptyCscIsNull() { assertNull(BleParsers.parseCscCrank(new byte[0])); }

    // RSC Measurement, 0x2A53: running cadence.

    @Test public void runningCadence() { assertEquals(Integer.valueOf(180), BleParsers.parseRscCadenceSpm(hex("000003B4"))); }
    @Test public void runningCadenceWithStrideAndDistance() {
        assertEquals(Integer.valueOf(80), BleParsers.parseRscCadenceSpm(hex("03000350780010000000")));
    }
    @Test public void runningCadenceAtItsMaximum() {
        assertEquals(Integer.valueOf(255), BleParsers.parseRscCadenceSpm(hex("000000FF")));
    }
    @Test public void runningCadenceZero() { assertEquals(Integer.valueOf(0), BleParsers.parseRscCadenceSpm(hex("00000300"))); }
    @Test public void runningCadenceTruncated() { assertNull(BleParsers.parseRscCadenceSpm(hex("000003"))); }
    @Test public void runningCadenceEmpty() { assertNull(BleParsers.parseRscCadenceSpm(new byte[0])); }

    // The crank sequences, which prove the derivation rather than just the field offsets.

    private static Integer feed(SensorReadings.CrankCadence calc, String hexValue, long atMillis) {
        int[] crank = BleParsers.parseCscCrank(hex(hexValue));
        return calc.onMeasurement(crank[0], crank[1], atMillis);
    }

    @Test
    public void baselineThenSteadyPedalling() {
        SensorReadings.CrankCadence calc = new SensorReadings.CrankCadence();
        assertNull("the first sample is only a baseline", feed(calc, "0264000004", 0));
        assertEquals(Integer.valueOf(120), feed(calc, "0266000008", 1000));
    }

    @Test
    public void coastingReportsZeroOnceTheCrankStopsAdvancing() {
        SensorReadings.CrankCadence calc = new SensorReadings.CrankCadence();
        assertNull(feed(calc, "0264000004", 0));
        assertEquals(Integer.valueOf(120), feed(calc, "0266000008", 1000));
        // The same counters again: not yet long enough to call it stopped.
        assertNull(feed(calc, "0266000008", 2000));
        // Past the timeout, every notification says zero rather than the last pedalling cadence.
        assertEquals(Integer.valueOf(0), feed(calc, "0266000008", 3600));
        assertEquals(Integer.valueOf(0), feed(calc, "0266000008", 4600));
    }

    @Test
    public void countersWrappingRoundDoNotProduceANonsenseCadence() {
        SensorReadings.CrankCadence calc = new SensorReadings.CrankCadence();
        assertNull(feed(calc, "02FFFF0000", 0));
        // One revolution over the wrap: 65535 -> 0 is one turn, not minus sixty-five thousand.
        assertEquals(Integer.valueOf(60), feed(calc, "0200000004", 1024));
    }

    @Test
    public void aStaleReadingReadsAsNull() {
        SensorReadings.Fresh fresh = new SensorReadings.Fresh();
        assertNull(fresh.value(0));
        fresh.update(250, 1000);
        assertEquals(Integer.valueOf(250), fresh.value(6000));
        assertNull("a sensor that stops notifying must not keep stamping its last value",
                fresh.value(6001));
        fresh.update(240, 7000);
        assertEquals(Integer.valueOf(240), fresh.value(7000));
        fresh.clear();
        assertNull(fresh.value(7000));
    }
}
