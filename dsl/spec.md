# Mini-DSL Specification for Digital Circuit Description

## Basic Syntax

All statements are terminated by semicolons (`;`).

## Comments

Single-line comments use `//`:
```
// This is a comment
```

Multi-line comments use `/* */`:
```
/* This is a
   multi-line comment */
```

## Wire and Bus Declarations

**Single wire:**
```
Z:wire;
```

**Bus (multiple wires):**
```
DATA:wire[8];      // 8-bit bus: DATA[0] through DATA[7]
ADDR:wire[16];     // 16-bit bus: ADDR[0] through ADDR[15]
```

**Bus access:**
```
DATA[3]            // Single wire at index 3
DATA[7:0]          // Sub-bus, bits 7 down to 0 (MSB:LSB notation)
ADDR[15:8]         // Upper byte
```

Bus indexing uses `[MSB:LSB]` notation (e.g., `[7:0]`). The reverse notation `[0:7]` is not valid.

**Concatenation:**

The comma operator (`,`) performs concatenation when used in contexts where commas don't otherwise separate items. Concatenation combines multiple wires or buses into a single bus:

```
Z = A, B, C;                              // Concatenate A, B, C and assign to Z
(DATA[7], DATA[5], DATA[3], DATA[1])     // Concatenate non-contiguous bits
```

In concatenation, the leftmost operand is placed in the most significant bit positions. For example, `A, B` places A in the MSB positions and B in the LSB positions.

In chip instantiation, commas separate arguments, so parentheses are needed to create a concatenation:
```
74HC00(A, B, C)           // Three separate arguments A, B, C
74HC00((A, B, C), D)      // First argument is concatenation of A, B, C; second is D
```

## Chip Instantiation

**Anonymous chip instance:**
```
74HC00(A, B);                    // Positional arguments
74HC00(A=sig1, B=sig2);          // Named arguments
74HC00(sig1, sig2, Y=output);    // Mixed: positional then named
```

**Named chip instance:**
```
IC4:74HC00(A, B);
IC5:74HC181(A=bus[0:3], B=data[0:3], S=op, M=0);
```

**Argument rules:**
- Positional and named arguments can be mixed
- When mixing, all positional arguments must come before named arguments
- Some arguments may be forced to be named (specific to chip definition)
- All arguments can be addressed by name
- Reusing an instance name (e.g., declaring `IC4` twice) is an error

## Pin Access

**Accessing pins by name:**
```
IC4.Y              // Access pin Y of instance IC4
IC4.COUT           // Access pin COUT of instance IC4
```

Both input and output pins use the same syntax for access.

**Accessing physical pins by number:**
```
IC4.3              // Access physical pin 3 of IC4
```

**Can be used on anonymous instances:**
```
temp = 74HC00(A, B).Y;
```

**Or on named instances:**
```
IC4:74HC00(A, B);
result = IC4.Y;
```

**Forward references:**

Pins can be accessed before the chip is instantiated. For example, `IC4.Y` can be referenced before the line `IC4:74HC00(...);` appears.

## Wire Assignment

Assigns the result of a chip output to an existing wire:

```
Z:wire;
Z = 74HC00(A, B).Y;
```

**Combined declaration and assignment:**

Declaration and assignment can be combined in a single statement:
```
Z:wire = 74HC00(A, B).Y;
```

## Board Definitions

**Basic structure:**
```
board ALU {
    // Board contents
}
```

**Input/Output declarations:**
```
board Adder {
    A:input;
    B:input;
    CIN:input;
    SUM:output;
    COUT:output;

    // Internal logic...
}
```

**Bus inputs/outputs:**
```
board CPU {
    ADDR:output[16];
    DATA:input[8];

    // ...
}
```

**Bidirectional pins:**

For tristate data buses and other bidirectional signals, use `bidir`:
```
board Device {
    DATA:bidir[8];

    // ...
}
```

**Scoping and connections:**
- Internal wires are scoped locally to the board
- Boards are automatically instantiated
- At the top level, all signals with the same name are automatically connected
- Power (VCC) and ground (GND) are implicit

## Constants

Constant values are specified using `0` and `1`:
```
IC1:74HC00(A=1, B=0);  // A tied high, B tied low
```

## Unused Pins

When instantiating chips with positional arguments, unused pins can be indicated with `_` or simply skipped:
```
74HC00(A, _, C);     // Using underscore
74HC00(A, C=C);      // Skipping via named argument
```

## Example

```
board HalfAdder {
    A:input;
    B:input;
    SUM:output;
    CARRY:output;

    // Internal wires
    temp:wire;

    // Logic
    IC1:74HC00(A, B);
    temp = IC1.Y;
    SUM = 74HC00(temp, temp).Y;     // XOR via NAND
    CARRY = 74HC00(A, B).Y;         // Outputs are implicitly wires
}
```

Note: Outputs (like `SUM` and `CARRY`) are implicitly wires and do not need a separate `:wire` declaration.

## Chip Definitions

Chips define reusable components with a defined interface. A chip definition uses the `chip` keyword instead of `board` and can only contain port declarations.

**Basic structure with positional parameters:**
```
chip 74HC32(A, B, Y) {
    A:input;
    B:input;
    Y:output;
}
```

The parameter list `(A, B, Y)` defines the order for positional arguments when instantiating the chip.

**Chip without positional parameters:**
```
chip 74HC123 {
    CLR:input;
    A:input;
    B:input;
    Q:output;
}
```

Without a parameter list, all pins must be connected using named arguments.

**Port types:**
Chips can declare ports of any type:
- `input` - Input pins
- `output` - Output pins
- `bidir` - Bidirectional pins

**Restrictions:**
- Chips can **only** contain port declarations (input, output, bidir)
- Chips cannot contain:
  - Internal wires
  - Chip instances
  - Assignments or logic
- If a positional parameter list is provided, all names must correspond to declared pins
- The order of declarations inside the chip body does not affect positional parameter order

**Examples:**

Single OR gate from 74HC32 with positional parameters:
```
chip 74HC32(A, B, Y) {
    A:input;
    B:input;
    Y:output;
}
```

Single D flip-flop from 74HC374 with positional parameters:
```
chip 74HC374(D, CLK, Q) {
    D:input;
    CLK:input;
    Q:output;
}
```

Using chips in a board:
```
board Example {
    sig1:input;
    sig2:input;
    clk:input;
    result:output;

    // Positional arguments (uses order from chip definition)
    temp:wire = IC1:74HC32(sig1, sig2).Y;

    // Named arguments
    result = IC2:74HC374(D=temp, CLK=clk).Q;
}
```

## Type System

All signals are binary (high/low). Buses represent multiple binary signals.

## Formal Grammar

The following EBNF grammar defines the language syntax:

```ebnf
(* Top-level structure *)
file = { definition } ;

definition = board | chip ;

board = "board" identifier "{" { expression ";" } "}" ;

chip = "chip" identifier [ "(" [ param_list ] ")" ] "{" { expression ";" } "}" ;

param_list = identifier { "," identifier } ;

(* Expressions - precedence encoded in grammar structure *)
expression = assignment_expr ;

(* Assignment: right-associative, lowest precedence *)
assignment_expr = concat_expr [ "=" assignment_expr ] ;

(* Concatenation: comma operator, left-associative *)
concat_expr = expr { "," expr } ;

(* Expression with postfix-like operators (left-recursive) *)
expr = primary_expr
     | expr ":" type [ bus_width ] [ "(" [ argument_list ] ")" ]
     | expr "." ( identifier | number )
     | expr "[" index_spec "]"
     | expr "(" [ argument_list ] ")"
     ;

(* Primary expressions: atoms and parenthesized expressions *)
primary_expr = identifier
             | constant
             | "_"
             | "(" expression ")"
             ;

(* Types - can be wire/input/output/bidir or a chip name *)
type = "wire" | "input" | "output" | "bidir" | identifier ;

(* Bus width for declarations *)
bus_width = "[" number "]" ;

(* Chip instantiation arguments *)
argument_list = positional_args [ "," named_args ]
              | named_args
              ;

positional_args = expression { "," expression } ;

named_args = named_arg { "," named_arg } ;

named_arg = identifier "=" expression ;

(* Bus indexing specifications *)
index_spec = number                    (* Single bit: DATA[3] *)
           | number ":" number         (* Range: DATA[7:0], must be MSB:LSB *)
           ;

(* Constants *)
constant = "0" | "1" ;

(* Lexical elements *)
identifier = letter { letter | digit | "_" } ;

number = digit { digit } ;

letter = "A" | "B" | "C" | "D" | "E" | "F" | "G" | "H" | "I" | "J" | "K" | "L" | "M"
       | "N" | "O" | "P" | "Q" | "R" | "S" | "T" | "U" | "V" | "W" | "X" | "Y" | "Z"
       | "a" | "b" | "c" | "d" | "e" | "f" | "g" | "h" | "i" | "j" | "k" | "l" | "m"
       | "n" | "o" | "p" | "q" | "r" | "s" | "t" | "u" | "v" | "w" | "x" | "y" | "z"
       ;

digit = "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" ;
```

**Operator Precedence** (lowest to highest):
1. `=` (assignment) - right-associative
2. `,` (concatenation) - left-associative
3. `:` (declaration)
4. Postfix operators `.` `[` `(` - left-associative

**Grammar Notes:**

- Comments (`//` and `/* */`) are handled at the lexical level
- Whitespace is ignored except where it separates tokens
- Keywords `board`, `chip`, `wire`, `input`, `output`, `bidir` are reserved and cannot be used as identifiers
- In `argument_list`, commas separate arguments (not concatenation); use parentheses for concatenated arguments, e.g., `74HC00((A, B, C), D)`
- The grammar allows many syntactically valid but semantically invalid constructs. These are rejected during semantic analysis for better error messages:
  - Assignments to non-wires: `74HC00(A, B) = C` or `A:input = B`
  - Chained assignments: `A = B = C` (parses as `A = (B = C)` but assignments have no value)
  - Invalid declarations: `A:wire(B, C)` without chip type
  - Chip definitions can only contain port declarations (input/output/bidir), not wires, instances, or assignments
  - Chip parameter lists must reference pins declared in the chip body
  - Duplicate names in chip parameter lists are not allowed
- Nested concatenations like `((A, B), (C, D))` and `(A, B, C, D)` parse differently but are semantically equivalent

**Expression Examples:**
- `A:wire;` → declaration
- `IC1:74HC00(A, B);` → declaration with chip type and args
- `Z = A, B;` → assignment with concatenation: `Z = (A, B)`
- `A:wire = B, C;` → declaration with assignment: `(A:wire) = (B, C)`
- `74HC00(A, B).Y` → chip call with pin access
- `A, B:wire, C` → concatenation with declaration: `A, (B:wire), C` (only B is declared)

**Chip Definition Examples:**
- `chip 74HC32(A, B, Y) { A:input; B:input; Y:output; }` → chip with positional parameters
- `chip 74HC123 { CLR:input; A:input; B:input; Q:output; }` → chip with no positional parameters (named only)

**Semantic Checking:**

- Bus index bounds checking (e.g., `DATA:wire[8]` but code uses `DATA[15]`) is a semantic error, not a syntax error
- The specification does not impose maximum limits on identifier length or number size

## Width Checking

The semantic analyzer validates that signal widths match in all contexts:

**Bus Index Validation:**
- Single index must be within bounds: `DATA[n]` requires `n < width`
- Range MSB must be within bounds: `DATA[msb:lsb]` requires `msb < width`
- Range must be well-ordered: `msb >= lsb` (MSB:LSB notation required)
- Negative indices are not supported (syntax error)

**Assignment Width Matching:**
- Target and source must have matching widths
- Example: `DATA:wire[8] = VALUE:wire[16]` is an error
- Example: `BIT:wire = DATA[7:4]` is an error (1 ≠ 4)

**Concatenation Widths:**
- Concatenation width is the sum of component widths
- Example: `A:wire, B:wire[4]` has width 5
- Example: `A[7:4], A[3:0]` has width 8

**Chip Pin Widths:**
- Connection width must match pin width
- Currently all standard pins are 1-bit
- Multi-bit pins may be supported in future versions

## Future Ideas

The following features may be considered for future versions:

- **Timing information**: Support for timing constraints and propagation delays
- **Multi-gate packages**: Syntax for addressing individual gates within packages like the 74HC00 (which contains 4 NAND gates), e.g., `IC1.2:74HC00(...)`
- **Module/library system**: Import mechanisms for chip definitions
- **Hierarchical naming**: Qualified naming like `board.wire` notation
- **Arrays of instances**: Declaring multiple instances with array syntax, e.g., `IC[0:7]:74HC00`
- **Generate/loop constructs**: Language constructs for repetitive structures