package app.fitnessunified;

/**
 * Decoders for the Bluetooth measurement characteristics a ride carries.
 *
 * Ported from Endurain's phone app ({@code BleBytes}, {@code CyclingPowerGattClient} and
 * {@code CadenceGattClient}, endurain-flutter v0.13.0, commit f229835, AGPL-3.0). Their shared vector
 * files describe exactly these decoders, and our tests run the same cases, so the wire format is
 * proven rather than guessed.
 *
 *   Cycling Power Measurement  0x2A63 on service 0x1818
 *   CSC Measurement            0x2A5B on service 0x1816 (cycling)
 *   RSC Measurement            0x2A53 on service 0x1814 (running)
 */
final class BleParsers {

    /** Flags in a CSC Measurement saying which counter blocks follow. */
    static final int FLAG_WHEEL_DATA_PRESENT = 0x01;
    static final int FLAG_CRANK_DATA_PRESENT = 0x02;

    private BleParsers() { }

    /** The unsigned byte at {@code index}, 0 to 255. */
    static int u8(byte[] data, int index) {
        return data[index] & 0xFF;
    }

    /** The little-endian UINT16 at {@code offset}, the byte order every GATT characteristic uses. */
    static int u16Le(byte[] data, int offset) {
        return u8(data, offset) | (u8(data, offset + 1) << 8);
    }

    /**
     * Instantaneous power in watts from a Cycling Power Measurement: a UINT16 flags field, then a
     * SINT16 in watts. Some trainers report negative power while coasting, which reads as 0. Returns
     * null for a payload too short to hold the field.
     */
    static Integer parsePowerWatts(byte[] data) {
        if (data == null || data.length < 4) return null;
        int raw = u16Le(data, 2);
        int signed = (raw & 0x8000) != 0 ? raw - 0x10000 : raw;
        return signed < 0 ? 0 : signed;
    }

    /**
     * The cumulative crank revolutions and last crank event time (1/1024 s) from a CSC Measurement,
     * or null when the payload is truncated or carries no crank data.
     */
    static int[] parseCscCrank(byte[] data) {
        if (data == null || data.length == 0) return null;
        int flags = u8(data, 0);
        if ((flags & FLAG_CRANK_DATA_PRESENT) == 0) return null;
        int offset = 1;
        if ((flags & FLAG_WHEEL_DATA_PRESENT) != 0) {
            // UINT32 cumulative wheel revolutions, then UINT16 last wheel event time.
            offset += 6;
        }
        if (data.length < offset + 4) return null;
        return new int[] { u16Le(data, offset), u16Le(data, offset + 2) };
    }

    /** Instantaneous cadence in steps per minute from an RSC Measurement, or null when truncated. */
    static Integer parseRscCadenceSpm(byte[] data) {
        if (data == null || data.length < 4) return null;
        return u8(data, 3);
    }
}
