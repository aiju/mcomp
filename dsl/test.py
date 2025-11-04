"""
Simple test for the parser and semantic checker.

Tests a 3-input XOR circuit using 74HC00 NAND gates.
"""

import parse
import sem
import dat


# Test circuit: 3-input XOR using NAND gates
# XOR(A, B) is built from NAND gates:
#   temp1 = NAND(A, B)
#   temp2 = NAND(A, temp1)
#   temp3 = NAND(B, temp1)
#   xor_ab = NAND(temp2, temp3)
# Then XOR(xor_ab, C) for the final result

test_code = """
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
"""

def main():
    print("Testing parser and semantic checker...")
    print("=" * 60)

    try:
        # Parse
        print("Parsing...")
        ast = parse.parse(test_code)
        print("✓ Parse successful")
        print()

        # Pretty print AST
        print("AST:")
        print(parse.pretty_print_ast(ast))
        print()

        # Semantic check
        print("=" * 60)
        print("Running semantic analysis...")
        design = sem.check(ast)
        print("✓ Semantic analysis successful")
        print()

        # Print the IR
        print("=" * 60)
        print("Design IR:")
        for board_name, board in design.boards.items():
            print(f"\nBoard: {board_name}")
            print(f"  Signals: {len(board.signals)}")
            for sig_name, sig in board.signals.items():
                direction = sig.direction.value if sig.direction else "wire"
                width = sig.type.width
                print(f"    {sig_name}: {direction} (width={width})")

            print(f"  Instances: {len(board.instances)}")
            for inst_name, inst in board.instances.items():
                print(f"    {inst_name}: {inst.chip_def.name}")
                print(f"      Connections: {len(inst.connections)}")
                for pin_name, expr in inst.connections.items():
                    if expr is None:
                        print(f"        {pin_name}: <unconnected>")
                    else:
                        print(f"        {pin_name}: {type(expr).__name__}")

            print(f"  Connections: {len(board.connections)}")

        print()
        print("=" * 60)
        print("✓ All tests passed!")

    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
