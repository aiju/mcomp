// Example showing underscore for unconnected pins
board UnderscoreTest {
    A:input;
    OUT:output;

    // Connect only first input, leave second unconnected
    IC1:74HC00(A, _);
    OUT = IC1.Y;
}
