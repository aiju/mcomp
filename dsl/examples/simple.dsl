// Simple test circuit
board Test {
    A:input;
    B:output;

    B = IC1:74HC00(A, A).Y;
}
