// Demonstration of bus operations and width checking
// This example shows various valid bus operations

board BusDemo {
    // 8-bit input bus
    DATA_IN:input[8];

    // Individual outputs for demonstration
    BIT7:output;
    BIT0:output;

    // 4-bit output buses
    HIGH_NIBBLE:output[4];
    LOW_NIBBLE:output[4];

    // 8-bit output (swapped nibbles)
    DATA_OUT:output[8];

    // Extract individual bits
    BIT7 = DATA_IN[7];
    BIT0 = DATA_IN[0];

    // Extract nibbles (4-bit chunks)
    HIGH_NIBBLE = DATA_IN[7:4];
    LOW_NIBBLE = DATA_IN[3:0];

    // Concatenate nibbles in reverse order (swap high/low)
    DATA_OUT = LOW_NIBBLE, HIGH_NIBBLE;
}
