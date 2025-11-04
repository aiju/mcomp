// 3-input XOR circuit using NAND gates
// XOR(A, B) is built from NAND gates:
//   temp1 = NAND(A, B)
//   temp2 = NAND(A, temp1)
//   temp3 = NAND(B, temp1)
//   xor_ab = NAND(temp2, temp3)
// Then XOR(xor_ab, C) for the final result

board XOR3 {
    A:input;
    B:input;
    C:input;
    OUT:output;

    // First XOR: A XOR B
    temp1:wire;
    temp2:wire;
    temp3:wire;
    xor_ab:wire;

    temp1 = IC1:74HC00(A, B).Y;
    temp2 = IC2:74HC00(A, temp1).Y;
    temp3 = IC3:74HC00(B, temp1).Y;
    xor_ab = IC4:74HC00(temp2, temp3).Y;

    // Second XOR: (A XOR B) XOR C
    temp4:wire;
    temp5:wire;
    temp6:wire;

    temp4 = IC5:74HC00(xor_ab, C).Y;
    temp5 = IC6:74HC00(xor_ab, temp4).Y;
    temp6 = IC7:74HC00(C, temp4).Y;
    OUT = IC8:74HC00(temp5, temp6).Y;
}
