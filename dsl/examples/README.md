# DSL Examples

This directory contains example circuits written in the DSL.

## Examples

### simple.dsl
A minimal test circuit - just connects an input to an output through a NAND gate.

Usage:
```bash
python3 main.py --ast simple.dsl
python3 main.py --verilog simple.dsl
```

### halfadder.dsl
Half adder circuit built from NAND gates (74HC00).

Implements:
- SUM = A XOR B
- CARRY = A AND B

Usage:
```bash
python3 main.py --verilog halfadder.dsl > halfadder.v
```

### xor3.dsl
3-input XOR circuit built from 8 NAND gates.

Computes: OUT = A XOR B XOR C

This demonstrates:
- Multiple chip instances
- Building complex logic from simple gates
- Wire declarations for intermediate signals

Usage:
```bash
python3 main.py --verilog xor3.dsl > xor3.v
```

## Testing with iverilog

To simulate the generated Verilog:

1. Generate Verilog with chip model:
```bash
python3 main.py --verilog xor3.dsl > xor3.v
cat >> xor3.v << 'EOF'

// 74HC00 - Quad 2-input NAND gate
module ic_74HC00(
    input A,
    input B,
    output Y
);
    assign Y = ~(A & B);
endmodule
EOF
```

2. Compile with iverilog:
```bash
iverilog -o circuit.vvp xor3.v
```

3. Create a testbench and simulate:
```bash
# Create testbench (see ../xor_tb.v for example)
iverilog -o test.vvp xor3.v testbench.v
vvp test.vvp
```
