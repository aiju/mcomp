"""
Standard chip library for the digital circuit DSL.

This module contains DSL definitions for common 74HC series chips.
These are parsed at runtime via chip.load_standard_chips().
"""

# Standard library definition in DSL format
# Note: These represent single gates/elements from multi-gate packages
STDLIB_DSL = """
chip 74HC00(A, B, Y) {
    A:input;
    B:input;
    Y:output;
}

chip 74HC02(A, B, Y) {
    A:input;
    B:input;
    Y:output;
}

chip 74HC04(A, Y) {
    A:input;
    Y:output;
}

chip 74HC32(A, B, Y) {
    A:input;
    B:input;
    Y:output;
}

chip 74HC86(A, B, Y) {
    A:input;
    B:input;
    Y:output;
}

chip 74HC374(D, CLK, Q) {
    D:input;
    CLK:input;
    Q:output;
}
"""
