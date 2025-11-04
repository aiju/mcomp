"""
Semantic analysis for the digital circuit DSL.

This module transforms the AST (parse.py) into the validated IR (dat.py).
It performs two passes:
1. analyze() - symbol collection and basic validation
2. elaborate() - reference resolution and IR construction
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
import parse
import dat


# ============================================================================
# Symbol Tables
# ============================================================================

@dataclass
class SymbolTable:
    """
    Symbol table for a single board.

    Tracks all declared signals and instances for name resolution.
    """
    # Signal name -> Signal info (before full IR construction)
    signals: Dict[str, 'SignalInfo'] = field(default_factory=dict)

    # Instance name -> Instance info
    instances: Dict[str, 'InstanceInfo'] = field(default_factory=dict)

    def add_signal(self, name: str, info: 'SignalInfo') -> None:
        """Add a signal, checking for duplicates."""
        if name in self.signals:
            raise SemanticError(f"Duplicate signal declaration: {name}")
        self.signals[name] = info

    def add_instance(self, name: str, info: 'InstanceInfo') -> None:
        """Add an instance, checking for duplicates."""
        if name in self.instances:
            raise SemanticError(f"Duplicate instance declaration: {name}")
        self.instances[name] = info

    def lookup_signal(self, name: str) -> Optional['SignalInfo']:
        """Look up a signal by name."""
        return self.signals.get(name)

    def lookup_instance(self, name: str) -> Optional['InstanceInfo']:
        """Look up an instance by name."""
        return self.instances.get(name)


@dataclass
class SignalInfo:
    """Information about a declared signal (collected during collect pass)."""
    name: str
    width: int  # Bus width
    direction: Optional[dat.PortDirection]  # None for wires
    # TODO: Track AST node for error reporting?
    # TODO: Could use dat.Signal directly instead of this intermediate structure?


@dataclass
class InstanceInfo:
    """Information about a chip instance (collected during analyze pass)."""
    name: str
    chip_type: str
    ast_node: parse.Declaration  # Keep reference to AST for elaborate pass
    # TODO: Store resolved ChipDefinition here?


# ============================================================================
# Errors
# ============================================================================

class SemanticError(Exception):
    """Semantic analysis error."""
    # TODO: Add line/column information from AST nodes
    pass


# ============================================================================
# Pass 0: Collect (Declaration Collection)
# ============================================================================

def collect_board(board_ast: parse.Board) -> SymbolTable:
    """
    First pass: collect all declarations in a board.

    - Gather all signal and instance declarations
    - Check for duplicates
    - Does NOT validate references or semantics

    This enables forward references to work.
    """
    symtab = SymbolTable()

    for expr in board_ast.expressions:
        # Recursively collect declarations from expressions
        collect_expression(expr, symtab)

    return symtab


def collect_expression(expr: parse.Expression, symtab: SymbolTable) -> None:
    """
    Recursively collect declarations from an expression.

    Walks the expression tree to find any Declaration nodes.
    """
    if isinstance(expr, parse.Declaration):
        collect_declaration(expr, symtab)

    elif isinstance(expr, parse.Assignment):
        # Both target and value may contain declarations
        collect_expression(expr.target, symtab)
        collect_expression(expr.value, symtab)

    elif isinstance(expr, parse.Concatenation):
        # Each element may be a declaration
        for e in expr.exprs:
            collect_expression(e, symtab)

    elif isinstance(expr, parse.MemberAccess):
        # The base expression may contain declarations
        collect_expression(expr.expr, symtab)

    elif isinstance(expr, parse.BusIndex):
        # The base expression may contain declarations
        collect_expression(expr.expr, symtab)

    elif isinstance(expr, parse.Call):
        # The callee expression may contain declarations
        collect_expression(expr.expr, symtab)
        # Arguments are handled when elaborating the call, not during collection

    # Leaf nodes (Identifier, Constant, Underscore) don't contain declarations
    # so we don't need to do anything for them


# Mapping from AST type classes to port directions
TYPE_TO_DIRECTION = {
    parse.WireType: None,
    parse.InputType: dat.PortDirection.INPUT,
    parse.OutputType: dat.PortDirection.OUTPUT,
    parse.BidirType: dat.PortDirection.BIDIR,
}


def collect_declaration(decl: parse.Declaration, symtab: SymbolTable) -> None:
    """Collect a declaration and add to symbol table."""

    # Get the name being declared
    if not isinstance(decl.expr, parse.Identifier):
        raise SemanticError(f"Can only declare identifiers, got {type(decl.expr)}")

    name = decl.expr.name

    # Chip instantiation
    if isinstance(decl.type, parse.ChipType):
        chip_type = decl.type.name
        symtab.add_instance(name, InstanceInfo(name, chip_type, decl))
    # Signal declaration (wire/input/output/bidir)
    else:
        direction = TYPE_TO_DIRECTION.get(type(decl.type))
        if direction is None and not isinstance(decl.type, parse.WireType):
            raise SemanticError(f"Unknown declaration type: {type(decl.type)}")
        width = decl.width if decl.width else 1
        symtab.add_signal(name, SignalInfo(name, width, direction))


def collect(ast: parse.File) -> Dict[str, SymbolTable]:
    """
    First pass: collect all declarations in all boards.

    Returns a dict mapping board names to their symbol tables.
    Checks for duplicate board and symbol names, but does not validate references.
    """
    symbol_tables = {}

    for board in ast.boards:
        if not isinstance(board.name, parse.Identifier):
            raise SemanticError(f"Board name must be identifier, got {type(board.name)}")

        board_name = board.name.name

        if board_name in symbol_tables:
            raise SemanticError(f"Duplicate board declaration: {board_name}")

        symbol_tables[board_name] = collect_board(board)

    return symbol_tables


# ============================================================================
# Pass 1: Analyze (Semantic Validation)
# ============================================================================

def analyze_board(board_ast: parse.Board, symtab: SymbolTable) -> None:
    """
    Second pass: validate semantics in a board.

    Uses the already-collected symbol table to validate:
    - Assignments target valid lvalues (wires/outputs, not inputs)
    - Chip types exist in library
    - Other semantic constraints

    Modifies symtab in place (though currently no modifications needed).
    """
    for expr in board_ast.expressions:
        if isinstance(expr, parse.Declaration):
            # Validate chip types exist
            if isinstance(expr.type, parse.ChipType):
                # expr.type.name is a string
                chip_type_name = expr.type.name
                if dat.get_chip_definition(chip_type_name) is None:
                    raise SemanticError(f"Unknown chip type: {chip_type_name}")
        elif isinstance(expr, parse.Assignment):
            analyze_assignment(expr, symtab)
        # TODO: Handle other expression types?


def analyze_assignment(assign: parse.Assignment, symtab: SymbolTable) -> None:
    """
    Validate assignment target.

    Assignments can only target:
    - Wires (internal signals)
    - Outputs
    - Pin accesses (e.g., IC1.Y)

    Cannot assign to:
    - Inputs
    - Chip instances directly
    """
    # Check what's being assigned
    if isinstance(assign.target, parse.Identifier):
        # Simple identifier - check if it's a signal or instance
        sig = symtab.lookup_signal(assign.target.name)
        if sig:
            # It's a signal - check direction
            if sig.direction == dat.PortDirection.INPUT:
                raise SemanticError(f"Cannot assign to input: {assign.target.name}")
        else:
            # Check if it's an instance
            inst = symtab.lookup_instance(assign.target.name)
            if inst:
                raise SemanticError(f"Cannot assign to chip instance: {assign.target.name}")
            # If neither signal nor instance, will be caught in elaborate phase

    # Pin accesses (e.g., IC1.Y) are allowed as targets
    # Bus indexing (e.g., DATA[3:0]) is allowed as targets
    # These will be validated during elaboration


def analyze(ast: parse.File, symbol_tables: Dict[str, SymbolTable]) -> None:
    """
    Second pass: validate semantics in all boards.

    Uses the already-collected symbol tables.
    Does not return anything; modifies symbol_tables in place if needed.
    """
    for board in ast.boards:
        board_name = board.name.name
        symtab = symbol_tables[board_name]
        analyze_board(board, symtab)


# ============================================================================
# Pass 2: Elaborate (Reference Resolution and IR Construction)
# ============================================================================

def elaborate_board(board_ast: parse.Board, symtab: SymbolTable) -> dat.Board:
    """
    Second pass: build the IR for a board.

    - Resolve all references
    - Build dat.py structures
    - Validate semantics (bounds checking, type checking, etc.)
    """
    board_name = board_ast.name.name

    # Create IR signals from symbol table
    ir_signals: Dict[str, dat.Signal] = {}
    for name, sig_info in symtab.signals.items():
        ir_signals[name] = dat.Signal(
            name=name,
            type=dat.SignalType(width=sig_info.width),
            direction=sig_info.direction
        )

    # Create IR instances
    ir_instances: Dict[str, dat.ChipInstance] = {}
    for name, inst_info in symtab.instances.items():
        chip_def = get_chip_definition(inst_info.chip_type)

        # Elaborate connections
        connections = elaborate_connections(
            inst_info.ast_node.args,
            symtab,
            ir_signals,
            ir_instances,
            chip_def
        )

        ir_instances[name] = dat.ChipInstance(
            name=name,
            chip_def=chip_def,
            connections=connections
        )

    # Create IR connections (assignments)
    ir_connections: List[dat.Net] = []
    for expr in board_ast.expressions:
        if isinstance(expr, parse.Assignment):
            net = elaborate_assignment(expr, symtab, ir_signals, ir_instances)
            ir_connections.append(net)

    return dat.Board(
        name=board_name,
        signals=ir_signals,
        instances=ir_instances,
        connections=ir_connections
    )


def get_chip_definition(chip_type: str) -> dat.ChipDefinition:
    """
    Get the chip definition for a chip type.

    Raises SemanticError if chip type is not found.
    """
    chip_def = dat.get_chip_definition(chip_type)
    if chip_def is None:
        raise SemanticError(f"Unknown chip type: {chip_type}")
    return chip_def


def elaborate_connections(
    args: Optional[parse.ArgumentList],
    symtab: SymbolTable,
    ir_signals: Dict[str, dat.Signal],
    ir_instances: Dict[str, dat.ChipInstance],
    chip_def: dat.ChipDefinition
) -> Dict[str, Optional[dat.Expression]]:
    """
    Elaborate chip instantiation arguments into pin connections.

    Maps positional and named arguments to chip pins.
    Validates pin names and counts.
    """
    if args is None:
        return {}

    connections: Dict[str, Optional[dat.Expression]] = {}

    # Handle positional arguments - map to pins using chip definition
    for i, pos_expr in enumerate(args.positional):
        pin_name = chip_def.get_positional_pin_name(i)
        if pin_name is None:
            raise SemanticError(
                f"Too many positional arguments for {chip_def.name}: "
                f"expected at most {len(chip_def.positional_pins)}, got {len(args.positional)}"
            )

        # Validate pin exists
        if chip_def.get_pin(pin_name) is None:
            raise SemanticError(f"Internal error: positional pin {pin_name} not defined in {chip_def.name}")

        if isinstance(pos_expr, parse.Underscore):
            connections[pin_name] = None
        else:
            connections[pin_name] = elaborate_expression(
                pos_expr, symtab, ir_signals, ir_instances
            )

    # Handle named arguments
    for named_arg in args.named:
        pin_name = named_arg.name

        # Validate pin exists on this chip
        if chip_def.get_pin(pin_name) is None:
            raise SemanticError(f"Unknown pin '{pin_name}' for chip {chip_def.name}")

        # Check for duplicate connection
        if pin_name in connections:
            raise SemanticError(f"Pin '{pin_name}' connected multiple times on {chip_def.name}")

        connections[pin_name] = elaborate_expression(
            named_arg.expr, symtab, ir_signals, ir_instances
        )

    # Validate pin connection widths
    for pin_name, expr in connections.items():
        if expr is not None:  # Skip unconnected pins (underscore)
            pin_def = chip_def.get_pin(pin_name)
            if pin_def is None:
                raise SemanticError(f"Internal error: pin {pin_name} not found in {chip_def.name}")

            pin_width = pin_def.width
            expr_width = expr.width()

            if pin_width != expr_width:
                raise SemanticError(
                    f"Width mismatch on pin '{pin_name}' of {chip_def.name}: "
                    f"pin expects width {pin_width}, but got {expr_width}"
                )

    # Note: Validation of required pins and output pin driving
    # will be handled by a separate ERC (Electrical Rule Check) pass later

    return connections


def get_instance_name_from_expr(expr: parse.Expression) -> Optional[str]:
    """
    Extract instance name from an expression.

    Supports:
    - Simple identifier: IC1
    - Inline declaration: IC1:74HC00(...)

    Returns None if expression cannot be resolved to an instance name.
    """
    if isinstance(expr, parse.Identifier):
        return expr.name
    elif isinstance(expr, parse.Declaration):
        if isinstance(expr.expr, parse.Identifier):
            return expr.expr.name
    return None


def elaborate_expression(
    expr: parse.Expression,
    symtab: SymbolTable,
    ir_signals: Dict[str, dat.Signal],
    ir_instances: Dict[str, dat.ChipInstance]
) -> dat.Expression:
    """
    Elaborate an AST expression into an IR expression.

    Resolve all references to actual Signal/ChipInstance objects.
    """
    if isinstance(expr, parse.Identifier):
        # Look up the signal
        if expr.name not in ir_signals:
            raise SemanticError(f"Undefined signal: {expr.name}")
        signal = ir_signals[expr.name]
        return dat.SignalExpr(ref=dat.SignalRef(signal=signal, index=None))

    elif isinstance(expr, parse.Constant):
        return dat.ConstantExpr(value=expr.value)

    elif isinstance(expr, parse.Concatenation):
        ir_exprs = [
            elaborate_expression(e, symtab, ir_signals, ir_instances)
            for e in expr.exprs
        ]
        return dat.ConcatExpr(exprs=ir_exprs)

    elif isinstance(expr, parse.MemberAccess):
        # This is a pin access: instance.pin or (IC1:74HC00(...)).pin

        # Validate: if base is a declaration, it must be a chip type
        if isinstance(expr.expr, parse.Declaration):
            if not isinstance(expr.expr.type, parse.ChipType):
                raise SemanticError(f"Can only access pins on chip instances")

        # Extract instance name from expression
        inst_name = get_instance_name_from_expr(expr.expr)
        if inst_name is None:
            raise SemanticError(f"Can only access members of instances")

        # Look up the instance
        if inst_name not in ir_instances:
            raise SemanticError(f"Undefined instance: {inst_name}")

        instance = ir_instances[inst_name]
        pin_name = str(expr.member)

        return dat.PinExpr(ref=dat.PinRef(instance=instance, pin=pin_name))

    elif isinstance(expr, parse.BusIndex):
        # Signal with indexing
        if not isinstance(expr.expr, parse.Identifier):
            raise SemanticError(f"Can only index signals")

        sig_name = expr.expr.name
        if sig_name not in ir_signals:
            raise SemanticError(f"Undefined signal: {sig_name}")

        signal = ir_signals[sig_name]

        # Elaborate the index
        if isinstance(expr.index, parse.IndexSingle):
            bit_index = expr.index.index

            # Validate index is within signal width
            if bit_index >= signal.type.width:
                raise SemanticError(
                    f"Index {bit_index} out of bounds for signal '{sig_name}' "
                    f"(width {signal.type.width}). Valid indices: 0-{signal.type.width-1}"
                )
            if bit_index < 0:
                raise SemanticError(
                    f"Negative index {bit_index} not allowed for signal '{sig_name}'"
                )

            index = dat.SingleIndex(bit=bit_index)
        elif isinstance(expr.index, parse.IndexRange):
            msb = expr.index.msb
            lsb = expr.index.lsb

            # Validate msb >= lsb (spec requires MSB:LSB notation)
            if msb < lsb:
                raise SemanticError(
                    f"Invalid range [{msb}:{lsb}] for signal '{sig_name}': "
                    f"MSB must be >= LSB. Did you mean [{lsb}:{msb}]?"
                )

            # Validate range is within signal width
            if msb >= signal.type.width:
                raise SemanticError(
                    f"Range MSB {msb} out of bounds for signal '{sig_name}' "
                    f"(width {signal.type.width}). Valid range: 0-{signal.type.width-1}"
                )
            if lsb < 0:
                raise SemanticError(
                    f"Range LSB {lsb} cannot be negative for signal '{sig_name}'"
                )

            index = dat.RangeIndex(msb=msb, lsb=lsb)
        else:
            raise SemanticError(f"Unknown index type: {type(expr.index)}")

        return dat.SignalExpr(ref=dat.SignalRef(signal=signal, index=index))

    elif isinstance(expr, parse.Call):
        # Anonymous chip instantiation in expression (e.g., 74HC00(A, B).Y)
        # This should have been handled by MemberAccess wrapping it
        raise SemanticError("Bare chip calls not allowed; must access a pin")

    elif isinstance(expr, parse.Declaration):
        # Declarations appearing in expressions (e.g., in concatenations)
        raise SemanticError("Declarations not allowed in expression context")

    elif isinstance(expr, parse.Assignment):
        # Assignment expressions have no value
        raise SemanticError("Assignments cannot be used as values")

    else:
        raise SemanticError(f"Unknown expression type: {type(expr)}")


def elaborate_assignment(
    assign: parse.Assignment,
    symtab: SymbolTable,
    ir_signals: Dict[str, dat.Signal],
    ir_instances: Dict[str, dat.ChipInstance]
) -> dat.Net:
    """
    Elaborate an assignment into a Net.

    Validates that target and source widths match.
    """
    # Elaborate target
    # Target should resolve to a SignalRef
    target_expr = elaborate_expression(assign.target, symtab, ir_signals, ir_instances)

    if not isinstance(target_expr, dat.SignalExpr):
        raise SemanticError("Assignment target must be a signal")

    target = target_expr.ref

    # Elaborate source
    source = elaborate_expression(assign.value, symtab, ir_signals, ir_instances)

    # Validate widths match
    target_width = target_expr.width()
    source_width = source.width()

    if target_width != source_width:
        raise SemanticError(
            f"Width mismatch in assignment: target has width {target_width}, "
            f"but source has width {source_width}"
        )

    return dat.Net(target=target, source=source)


def elaborate(
    ast: parse.File,
    symbol_tables: Dict[str, SymbolTable]
) -> dat.Design:
    """
    Second pass: elaborate all boards into IR.

    Takes the AST and symbol tables from analyze(), produces final IR.
    """
    design = dat.Design()

    for board_ast in ast.boards:
        board_name = board_ast.name.name
        symtab = symbol_tables[board_name]

        ir_board = elaborate_board(board_ast, symtab)
        design.boards[board_name] = ir_board

    return design


# ============================================================================
# Main Entry Point
# ============================================================================

def check(ast: parse.File) -> dat.Design:
    """
    Perform semantic analysis on an AST.

    Returns a validated Design IR.
    """
    # Pass 0: Collect all declarations (enables forward references)
    symbol_tables = collect(ast)

    # Pass 1: Validate semantics
    analyze(ast, symbol_tables)

    # Pass 2: Resolve references and build IR
    design = elaborate(ast, symbol_tables)

    return design


# TODO: Should we have a separate validate() function that checks additional
# constraints after elaboration? (e.g., no circular dependencies, etc.)

# TODO: Error accumulation - should we collect all errors and report them together,
# or fail on first error?
