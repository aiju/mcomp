// Half adder circuit using NAND gates
// SUM = A XOR B, CARRY = A AND B
board HalfAdder {
    A:input;
    B:input;
    SUM:output;
    CARRY:output;

    temp:wire;   // A NAND B
    temp2:wire;  // A NAND temp
    temp3:wire;  // B NAND temp

    // Build XOR from NAND gates
    temp = IC1:74HC00(A, B).Y;
    temp2 = IC2:74HC00(A, temp).Y;
    temp3 = IC3:74HC00(B, temp).Y;
    SUM = IC4:74HC00(temp2, temp3).Y;

    // Build AND from NAND gates: (A NAND B) NAND (A NAND B) = A AND B
    CARRY = IC5:74HC00(temp, temp).Y;
}
