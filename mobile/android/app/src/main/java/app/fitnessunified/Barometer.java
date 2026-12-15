package app.fitnessunified;

/**
 * Altitude from the phone's pressure sensor, and the climb and descent it implies.
 *
 * Neither upstream has this: Endurain's app reads no pressure sensor at all, and openGym has none, so
 * this is ours. The approach is FitoTrack's (its {@code PressureComponent} feeds the barometer into
 * the same recording stream as the fixes), and the reason to have it is accuracy: GPS altitude is
 * noisy, sometimes wildly, and on a wooded or hilly route it turns a flat walk into a climb. A
 * barometer measures the thing that actually changes when you go uphill.
 *
 * Two pieces, both pure so they can be tested without a phone:
 *
 * - {@link #altitudeMeters(double)} converts a pressure reading to altitude with the standard
 *   atmosphere. It assumes sea-level pressure, which is why the number is only good for *changes*:
 *   a weather change of 5 hPa moves it by about 40 m over a day. The climb and descent below are
 *   differences, so the drift cancels out.
 * - {@link Gain} accumulates climb and descent with a hysteresis gate, so sensor noise around a
 *   threshold does not add metres. Without the gate, a walk on flat ground with a noisy sensor
 *   reports tens of metres of climb.
 */
final class Barometer {

    /** Standard sea-level pressure, in hPa. */
    static final double SEA_LEVEL_HPA = 1013.25;
    /** Default noise gate: a change smaller than this is not a climb. */
    static final double DEFAULT_GATE_METERS = 3.0;

    private Barometer() { }

    /** Altitude in metres for a pressure in hPa, by the standard atmosphere formula. */
    static double altitudeMeters(double hPa) {
        if (Double.isNaN(hPa) || hPa <= 0) return Double.NaN;
        return 44330.0 * (1.0 - Math.pow(hPa / SEA_LEVEL_HPA, 1.0 / 5.255));
    }

    /**
     * Running climb and descent, with a gate so noise does not count as elevation.
     *
     * Feed every altitude reading. The accumulator tracks the direction of travel and only banks a
     * change once it clears the gate, so a sensor wobbling by a metre or two around a value adds
     * nothing, while a real climb is counted to within the gate.
     */
    static final class Gain {
        private final double gateMeters;
        private double reference;      // the last altitude a direction was banked against
        private double extreme;        // the furthest the altitude has gone in the current direction
        private int direction;         // +1 climbing, -1 descending, 0 not yet known
        private double gain;
        private double loss;
        private boolean seeded;

        Gain() {
            this(DEFAULT_GATE_METERS);
        }

        Gain(double gateMeters) {
            this.gateMeters = Math.max(0.1, gateMeters);
        }

        /** Feeds one altitude reading, in metres. */
        void feed(double altitudeMeters) {
            if (Double.isNaN(altitudeMeters)) return;
            if (!seeded) {
                reference = altitudeMeters;
                extreme = altitudeMeters;
                seeded = true;
                return;
            }
            if (direction >= 0 && altitudeMeters > extreme) {
                extreme = altitudeMeters;
                if (extreme - reference >= gateMeters) {
                    gain += extreme - reference;
                    reference = extreme;
                    direction = 1;
                }
            }
            if (direction <= 0 && altitudeMeters < extreme) {
                extreme = altitudeMeters;
                if (reference - extreme >= gateMeters) {
                    loss += reference - extreme;
                    reference = extreme;
                    direction = -1;
                }
            }
            // A reversal only takes effect once it clears the gate, which is what stops noise on a
            // threshold from being counted twice.
            if (direction == 1 && reference - altitudeMeters >= gateMeters) {
                loss += reference - altitudeMeters;
                reference = altitudeMeters;
                extreme = altitudeMeters;
                direction = -1;
            } else if (direction == -1 && altitudeMeters - reference >= gateMeters) {
                gain += altitudeMeters - reference;
                reference = altitudeMeters;
                extreme = altitudeMeters;
                direction = 1;
            }
        }

        double gainMeters() {
            return gain;
        }

        double lossMeters() {
            return loss;
        }

        void reset() {
            reference = 0;
            extreme = 0;
            direction = 0;
            gain = 0;
            loss = 0;
            seeded = false;
        }
    }
}
