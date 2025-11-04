// Half adder circuit using NAND gates
board HalfAdder {
    A:input;
    B:input;
    SUM:output;
    CARRY:output;

    temp:wire;

    temp = IC1:74HC00(A, B).Y;
    SUM = IC2:74HC00(temp, temp).Y;
    CARRY = IC3:74HC00(A, B).Y;
}
