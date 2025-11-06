"""
New IR for digital circuit DSL.

This is a flat, net-based representation that simplifies elaboration and manipulation.
Instead of nested Expression objects, we use Nets (int wrappers) to represent connectivity.

Key design principles:
- Nets represent single-bit connections (like a wire in SPICE)
- Nets 0 and 1 are reserved for constant 0 and 1
- All connectivity is represented as net joining (equivalence classes)
- Two-pass elaboration: (1) extract definitions, (2) evaluate expressions and join nets
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Union
from enum import Enum
import parse
from util import UnionFind


# ============================================================================
# Net Representation
# ============================================================================

@dataclass(frozen=True)
class Net:
    """
    Represents a single-bit connection in the circuit.

    A Net is essentially a unique identifier (int) that can be joined with other nets
    to represent electrical connectivity. Think of it like a node in SPICE.

    Net is immutable (frozen=True) to ensure it's only used as a value.
    """
    id: int

    def __repr__(self) -> str:
        return f"Net({self.id})"


# ============================================================================
# Signal (Named Collection of Nets)
# ============================================================================

class PortDirection(Enum):
    """Direction of a port."""
    INPUT = "input"
    OUTPUT = "output"
    BIDIR = "bidir"


@dataclass
class Signal:
    """
    A named signal (wire or port) consisting of one or more nets.

    For single-bit signals: nets has length 1
    For buses: nets[i] represents bit i (e.g., DATA[0], DATA[1], ...)

    Design note: Index ordering - nets[0] is bit 0 (LSB). This matches the spec's
    DATA[0] through DATA[7] notation.
    """
    name: str
    nets: List[Net]
    direction: Optional[PortDirection] = None  # None for internal wires

    @property
    def width(self) -> int:
        """Return the width of this signal (number of bits)."""
        return len(self.nets)

    def __getitem__(self, index: Union[int, slice]) -> Union[Net, List[Net]]:
        """
        Index operator for accessing bits.

        signal[3] -> Net at bit 3
        signal[7:0] -> List[Net] for bits 7 down to 0

        Returns Net or List[Net] (not Signal) since slice operations shouldn't
        carry the signal name.
        """
        if isinstance(index, int):
            # Single bit access: signal[3]
            if index < 0 or index >= len(self.nets):
                raise IndexError(
                    f"Bit index {index} out of range for signal '{self.name}' "
                    f"with width {len(self.nets)}"
                )
            return self.nets[index]

        elif isinstance(index, slice):
            # Range access: signal[MSB:LSB]
            if index.step is not None:
                raise ValueError("Step not supported in bit slice notation")

            msb = index.start
            lsb = index.stop

            if msb is None or lsb is None:
                raise ValueError(
                    "Both MSB and LSB must be specified in bit slice notation"
                )

            # Validate MSB:LSB notation (descending order required)
            if msb < lsb:
                raise ValueError(
                    f"Bit slice must be MSB:LSB (descending), got [{msb}:{lsb}]"
                )

            # Bounds checking
            if lsb < 0 or msb >= len(self.nets):
                raise IndexError(
                    f"Bit slice [{msb}:{lsb}] out of range for signal '{self.name}' "
                    f"with width {len(self.nets)}"
                )

            # Return bits from lsb to msb inclusive
            # Result is a list where index i represents bit i, with bit 0 being the LSB
            # So for DATA[7:4], we return [nets[4], nets[5], nets[6], nets[7]]
            # where index 0 is bit 4 (LSB of range) and index 3 is bit 7 (MSB of range)
            return [self.nets[i] for i in range(lsb, msb + 1)]

        else:
            raise TypeError(
                f"Signal indices must be integers or slices, not {type(index).__name__}"
            )


# ============================================================================
# Chip Instance
# ============================================================================

@dataclass
class ChipDefinition:
    """
    Definition of a chip type.

    Defines the pins and their order for a chip type.
    """
    name: str
    pins: Dict[str, 'PinDefinition']
    positional_pins: List[str]  # Order for positional arguments

    def get_pin(self, name: str) -> Optional['PinDefinition']:
        """Get pin definition by name."""
        return self.pins.get(name)


@dataclass
class PinDefinition:
    """Definition of a single pin (all pins are 1-bit)."""
    name: str
    direction: 'PinDirection'


class PinDirection(Enum):
    """Pin direction."""
    INPUT = "input"
    OUTPUT = "output"
    BIDIR = "bidir"
    POWER = "power"


# ============================================================================
# Chip Library
# ============================================================================

def build_chip_library() -> Dict[str, ChipDefinition]:
    """
    Build the hardcoded chip library.

    Returns a dict mapping chip type names to their definitions.
    """
    library = {}

    # 74HC00 - Quad 2-input NAND gate
    # For simplicity, defining just one gate's logical interface
    # TODO: Handle multi-gate packages properly
    chip_74hc00 = ChipDefinition(
        name="74HC00",
        pins={
            "A": PinDefinition("A", PinDirection.INPUT),
            "B": PinDefinition("B", PinDirection.INPUT),
            "Y": PinDefinition("Y", PinDirection.OUTPUT),
        },
        positional_pins=["A", "B", "Y"]
    )
    library["74HC00"] = chip_74hc00

    # TODO: Add more chips (74HC04, 74HC08, 74HC32, 74HC181, etc.)

    return library


# Global chip library
CHIP_LIBRARY = build_chip_library()


# ============================================================================
# Instance
# ============================================================================

@dataclass
class Instance:
    """
    A chip instance on the board.

    All pins are single-bit, so each pin maps to exactly one Net.
    """
    name: str
    chip: ChipDefinition
    pins: Dict[str, Net]  # pin_name -> net (all pins are 1-bit)

    def get_pin_net(self, pin_name: str) -> Optional[Net]:
        """Get the net connected to a pin by name."""
        return self.pins.get(pin_name)


# ============================================================================
# Board (Top-level Container)
# ============================================================================

@dataclass
class Board:
    """
    A board contains signals, instances, and net connectivity information.

    Net allocation:
    - Net 0: constant 0 (GND)
    - Net 1: constant 1 (VCC)
    - Net 2+: user nets (allocated by new_net)

    Net connectivity is tracked using a union-find data structure to
    efficiently manage which nets are electrically connected.
    """
    name: str

    # Signal and instance storage
    signals: Dict[str, Signal] = field(default_factory=dict)
    instances: Dict[str, Instance] = field(default_factory=dict)

    # Net allocation
    _next_net_id: int = field(default=2, init=False)  # Start at 2 (0 and 1 reserved)
    _net_names: Dict[int, str] = field(default_factory=dict, init=False)  # Net ID -> name

    # Union-Find for net connectivity
    _net_uf: UnionFind = field(default_factory=UnionFind, init=False)

    # Constants
    NET_GND: Net = field(default=Net(0), init=False)
    NET_VCC: Net = field(default=Net(1), init=False)

    def __post_init__(self):
        """Initialize union-find for constant nets."""
        self._net_uf.make_set(0)  # GND
        self._net_uf.make_set(1)  # VCC

    def new_net(self, name: Optional[str] = None) -> Net:
        """
        Allocate a new net.

        If name is provided, associate it with the net for debugging/printing.
        Returns the newly created Net.
        """
        net_id = self._next_net_id
        self._next_net_id += 1

        if name is not None:
            self._net_names[net_id] = name

        self._net_uf.make_set(net_id)

        return Net(net_id)

    def join_nets(self, net1: Net, net2: Net) -> None:
        """
        Join two nets, making them electrically equivalent.

        Uses union-find to merge the equivalence classes.
        Delegates to self._net_uf.union().

        Note: Joining GND and VCC is allowed here but should be detected
        later in electrical rule checking as a short circuit.
        """
        self._net_uf.union(net1.id, net2.id)

    def find_net(self, net: Net) -> Net:
        """
        Find the canonical (root) net for a given net.

        Delegates to self._net_uf.find() and wraps result in Net.
        """
        root_id = self._net_uf.find(net.id)
        return Net(root_id)

    def add_signal(self, signal: Signal) -> None:
        """
        Add a signal to the board.

        Check for duplicate names.
        """
        if signal.name in self.signals:
            raise ElaborationError(f"Duplicate signal: {signal.name}")
        self.signals[signal.name] = signal

    def add_instance(self, instance: Instance) -> None:
        """
        Add a chip instance to the board.

        Check for duplicate names.
        """
        if instance.name in self.instances:
            raise ElaborationError(f"Duplicate instance: {instance.name}")
        self.instances[instance.name] = instance

    def get_signal(self, name: str) -> Optional[Signal]:
        """Look up a signal by name."""
        return self.signals.get(name)

    def get_instance(self, name: str) -> Optional[Instance]:
        """Look up an instance by name."""
        return self.instances.get(name)

    # ========================================================================
    # Debug printing
    # ========================================================================

    def dump(self) -> str:
        """
        Generate a debug representation of the board.

        Returns a multi-line string showing:
        - Board name and statistics
        - All signals with their nets
        - All instances with their pin connections
        - Net equivalence classes (which nets are joined)
        """
        lines = []
        lines.append(f"Board: {self.name}")
        lines.append("=" * 70)
        lines.append(f"Signals: {len(self.signals)}")
        lines.append(f"Instances: {len(self.instances)}")
        lines.append(f"Nets allocated: {self._next_net_id}")
        lines.append("")

        # Dump signals
        if self.signals:
            lines.append("Signals:")
            lines.append("-" * 70)
            for signal in sorted(self.signals.values(), key=lambda s: s.name):
                lines.extend(self._dump_signal(signal))
            lines.append("")

        # Dump instances
        if self.instances:
            lines.append("Instances:")
            lines.append("-" * 70)
            for instance in sorted(self.instances.values(), key=lambda i: i.name):
                lines.extend(self._dump_instance(instance))
            lines.append("")

        # Dump net equivalence classes
        lines.append("Net Connectivity:")
        lines.append("-" * 70)
        lines.extend(self._dump_net_classes())

        return "\n".join(lines)

    def _dump_signal(self, signal: Signal) -> List[str]:
        """Generate debug output for a single signal."""
        lines = []

        # Signal header
        direction_str = f" ({signal.direction.value})" if signal.direction else ""
        lines.append(f"  {signal.name}[{signal.width}]{direction_str}")

        # Show nets and their canonical forms
        for i, net in enumerate(signal.nets):
            root_net = self.find_net(net)
            net_name = self._net_names.get(net.id, "")
            root_name = self._net_names.get(root_net.id, "")

            if net == root_net:
                # Net is its own root
                name_part = f" ({net_name})" if net_name else ""
                lines.append(f"    [{i}] = Net({net.id}){name_part}")
            else:
                # Net has been joined with another
                name_part = f" ({net_name})" if net_name else ""
                root_part = f" ({root_name})" if root_name else ""
                lines.append(f"    [{i}] = Net({net.id}){name_part} -> Net({root_net.id}){root_part}")

        return lines

    def _dump_instance(self, instance: Instance) -> List[str]:
        """Generate debug output for a single instance."""
        lines = []

        # Instance header
        lines.append(f"  {instance.name}: {instance.chip.name}")

        # Show pin connections
        for pin_name in sorted(instance.pins.keys()):
            net = instance.pins[pin_name]
            root_net = self.find_net(net)
            net_name = self._net_names.get(net.id, "")
            root_name = self._net_names.get(root_net.id, "")

            if net == root_net:
                # Pin net is its own root
                name_part = f" ({net_name})" if net_name else ""
                lines.append(f"    .{pin_name} = Net({net.id}){name_part}")
            else:
                # Pin net has been joined
                name_part = f" ({net_name})" if net_name else ""
                root_part = f" ({root_name})" if root_name else ""
                lines.append(f"    .{pin_name} = Net({net.id}){name_part} -> Net({root_net.id}){root_part}")

        return lines

    def _dump_net_classes(self) -> List[str]:
        """Generate debug output showing net equivalence classes."""
        lines = []

        # Build a map from root net -> list of nets in that class
        classes: Dict[int, List[int]] = {}
        for net_id in range(self._next_net_id):
            root_id = self._net_uf.find(net_id)
            if root_id not in classes:
                classes[root_id] = []
            classes[root_id].append(net_id)

        # Show each equivalence class
        for root_id in sorted(classes.keys()):
            members = classes[root_id]
            if len(members) == 1:
                # Single net (no joins)
                net_name = self._net_names.get(root_id, "")
                name_part = f" ({net_name})" if net_name else ""
                lines.append(f"  Net({root_id}){name_part}")
            else:
                # Multiple nets joined together
                root_name = self._net_names.get(root_id, "")
                root_part = f" ({root_name})" if root_name else ""
                lines.append(f"  Net({root_id}){root_part} = {{")

                for net_id in sorted(members):
                    if net_id == root_id:
                        continue
                    net_name = self._net_names.get(net_id, "")
                    name_part = f" ({net_name})" if net_name else ""
                    lines.append(f"    Net({net_id}){name_part}")

                lines.append("  }")

        return lines


# ============================================================================
# Evaluation Result Types
# ============================================================================

class Value:
    """Base class for evaluation results."""
    pass


@dataclass
class NoValue(Value):
    """
    Represents operations that don't return a value (e.g., assignments).

    Using an explicit type instead of None for better type clarity.
    """
    pass


@dataclass
class BitsValue(Value):
    """
    Represents a bit vector (list of nets).

    This is the result of evaluating signal references, concatenations, etc.
    """
    nets: List[Net]

    @property
    def width(self) -> int:
        """Return the width (number of bits)."""
        return len(self.nets)


@dataclass
class InstanceValue(Value):
    """
    Represents a chip instance.

    This is the result of evaluating instance declarations or references.
    Used for pin access (instance.pin_name).
    """
    instance: Instance


# ============================================================================
# Errors
# ============================================================================

class ElaborationError(Exception):
    """Error during elaboration from AST to Board IR."""
    # TODO: Add source location info
    pass


# ============================================================================
# Elaboration (AST -> Board)
# ============================================================================

class Elaborator:
    """
    Converts AST to Board IR using a two-pass algorithm.

    Pass 1: Extract definitions
    - Walk AST and find all signal declarations (foo:wire[8], bar:input)
    - Find all chip instances (IC3:74HC00(...), anonymous 74HC00(...))
    - Create Signal and Instance objects
    - For instances, create nets for all pins but don't process connections yet
    - These may be nested arbitrarily deep, so recursion is required

    Pass 2: Evaluate and join
    - Walk AST with eval() function
    - eval() returns Value (NoValue | BitsValue | InstanceValue)
    - Process assignments by evaluating both sides and joining nets
    - Handle concatenation, indexing, pin access

    Notes:
    - Forward references are supported since Pass 1 extracts all definitions first
    - Anonymous instances get auto-generated names (e.g., _anon_0, _anon_1)
    """

    def __init__(self):
        """Initialize elaborator."""
        self.board: Optional[Board] = None
        self._anon_instance_counter: int = 0
        # TODO: Track source locations for error reporting?

    def elaborate_board(self, board_ast: parse.Board) -> Board:
        """
        Elaborate a board AST node into a Board IR.

        Main entry point for elaboration.
        """
        self.board = Board(name=board_ast.name.name)

        # Pass 1: Extract all definitions
        for expr in board_ast.expressions:
            self._extract_definitions(expr)

        # Pass 2: Evaluate expressions and join nets
        for expr in board_ast.expressions:
            self._eval(expr)

        return self.board

    def _extract_definitions(self, expr: parse.Expression) -> None:
        """
        Pass 1: Extract signal and instance definitions.

        Recursively walks the AST to find Declaration nodes.
        Creates Signal and Instance objects and adds them to the board.

        For instances, we create nets for all pins but don't process the
        arguments yet (that happens in Pass 2).
        """
        # First, handle this node if it's a definition
        if isinstance(expr, parse.Declaration):
            if isinstance(expr.type, (parse.WireType, parse.InputType, parse.OutputType, parse.BidirType)):
                # Signal declaration: A:wire, B:input[8], etc.
                self._create_signal(expr)

            elif isinstance(expr.type, parse.ChipType):
                # Named instance declaration: IC1:74HC00(...)
                if not isinstance(expr.expr, parse.Identifier):
                    raise ElaborationError("Instance name must be an identifier")

                instance_name = expr.expr.name
                chip_name = expr.type.name

                # Create the instance
                self._create_chip_instance(chip_name, instance_name)

            else:
                raise ElaborationError(f"Unknown type: {expr.type}")

        elif isinstance(expr, parse.Call):
            # Anonymous chip instance: 74HC00(A, B)
            if not isinstance(expr.expr, parse.Identifier):
                raise ElaborationError("Chip call must use an identifier")

            chip_name = expr.expr.name

            # Create anonymous instance (will validate chip exists)
            self._create_chip_instance(chip_name, instance_name=None)

        # Then recurse into children to find nested declarations
        if isinstance(expr, parse.Assignment):
            self._extract_definitions(expr.target)
            self._extract_definitions(expr.value)
        elif isinstance(expr, parse.Concatenation):
            for e in expr.exprs:
                self._extract_definitions(e)
        elif isinstance(expr, parse.MemberAccess):
            self._extract_definitions(expr.expr)
        elif isinstance(expr, parse.BusIndex):
            self._extract_definitions(expr.expr)
        elif isinstance(expr, parse.Call):
            # Recurse into arguments
            if expr.args:
                for arg in expr.args.positional:
                    self._extract_definitions(arg)
                for named_arg in expr.args.named:
                    self._extract_definitions(named_arg.expr)
        elif isinstance(expr, parse.Declaration):
            # Recurse into instance arguments
            if expr.args:
                for arg in expr.args.positional:
                    self._extract_definitions(arg)
                for named_arg in expr.args.named:
                    self._extract_definitions(named_arg.expr)

    def _create_signal(self, decl: parse.Declaration) -> None:
        """
        Create a signal from a declaration.

        Extracts name, width, direction, allocates nets, and adds to board.
        """
        # Signal declaration
        if not isinstance(decl.expr, parse.Identifier):
            raise ElaborationError("Signal name must be an identifier")

        name = decl.expr.name
        width = decl.width if decl.width is not None else 1

        # Determine direction
        direction = None
        if isinstance(decl.type, parse.InputType):
            direction = PortDirection.INPUT
        elif isinstance(decl.type, parse.OutputType):
            direction = PortDirection.OUTPUT
        elif isinstance(decl.type, parse.BidirType):
            direction = PortDirection.BIDIR

        # Create nets for the signal
        nets = [self.board.new_net(f"{name}[{i}]" if width > 1 else name)
                for i in range(width)]

        # Create and add signal
        signal = Signal(name=name, nets=nets, direction=direction)
        self.board.add_signal(signal)

    def _create_chip_instance(self, chip_name: str, instance_name: Optional[str] = None) -> Instance:
        """
        Create a chip instance.

        If instance_name is None, generates an anonymous name.
        Looks up chip definition, creates instance, allocates pin nets, adds to board.
        """
        # Look up chip definition from library
        chip_def = CHIP_LIBRARY.get(chip_name)
        if chip_def is None:
            raise ElaborationError(f"Unknown chip type: {chip_name}")

        # Generate name if not provided (anonymous instance)
        if instance_name is None:
            instance_name = self._generate_anon_name()

        # Create instance with empty pins (will be populated next)
        instance = Instance(name=instance_name, chip=chip_def, pins={})

        # Allocate nets for all pins
        self._create_instance_nets(instance)

        # Add instance to board
        self.board.add_instance(instance)

        return instance

    def _create_instance_nets(self, instance: Instance) -> None:
        """
        Create nets for all pins of an instance.

        Called during Pass 1 for each instance.
        Allocates a new net for each pin (all pins are 1-bit).
        """
        for pin_name, pin_def in instance.chip.pins.items():
            # Allocate a net for this pin with a descriptive name
            net = self.board.new_net(f"{instance.name}.{pin_name}")
            instance.pins[pin_name] = net

    def _eval(self, expr: parse.Expression) -> Value:
        """
        Pass 2: Evaluate an expression and return its value.

        Returns:
        - NoValue: for assignments and other non-value expressions
        - BitsValue: for signal refs, concatenations, constants, pin access
        - InstanceValue: for instance references

        Side effects:
        - Assignments call join_nets to connect nets
        - Instance arguments (in Call nodes) call join_nets

        Handles:
        - Identifier: look up signal or instance
        - Constant (0/1): return BitsValue with NET_GND or NET_VCC
        - Declaration: return the declared signal/instance (created in Pass 1)
        - Assignment: eval both sides, join nets, return NoValue
        - Concatenation: eval all exprs, concatenate BitsValue results
        - BusIndex: eval base (must be BitsValue), index into it
        - MemberAccess: eval base (must be InstanceValue), return pin nets
        - Call: process instance arguments, join nets, return InstanceValue
        - Underscore: error (should only appear in argument context)
        """
        if isinstance(expr, parse.Identifier):
            return self._eval_identifier(expr)
        elif isinstance(expr, parse.Constant):
            return self._eval_constant(expr)
        elif isinstance(expr, parse.Underscore):
            raise ElaborationError("Underscore '_' can only be used in chip arguments")
        elif isinstance(expr, parse.Declaration):
            return self._eval_declaration(expr)
        elif isinstance(expr, parse.Assignment):
            return self._eval_assignment(expr)
        elif isinstance(expr, parse.Concatenation):
            return self._eval_concatenation(expr)
        elif isinstance(expr, parse.BusIndex):
            return self._eval_bus_index(expr)
        elif isinstance(expr, parse.MemberAccess):
            return self._eval_member_access(expr)
        elif isinstance(expr, parse.Call):
            return self._eval_call(expr)
        else:
            raise ElaborationError(f"Unknown expression type: {type(expr).__name__}")

    def _eval_identifier(self, ident: parse.Identifier) -> Value:
        """
        Evaluate an identifier reference.

        Look up in board.signals and board.instances.
        Return BitsValue or InstanceValue.
        """
        name = ident.name

        # Try to find a signal
        signal = self.board.get_signal(name)
        if signal is not None:
            return BitsValue(nets=signal.nets)

        # Try to find an instance
        instance = self.board.get_instance(name)
        if instance is not None:
            return InstanceValue(instance=instance)

        # Not found
        raise ElaborationError(f"Undefined identifier: {name}")

    def _eval_constant(self, const: parse.Constant) -> BitsValue:
        """
        Evaluate a constant (0 or 1).

        Return BitsValue wrapping NET_GND or NET_VCC.
        """
        if const.value == 0:
            return BitsValue(nets=[self.board.NET_GND])
        elif const.value == 1:
            return BitsValue(nets=[self.board.NET_VCC])
        else:
            raise ElaborationError(f"Invalid constant value: {const.value}")

    def _eval_declaration(self, decl: parse.Declaration) -> Value:
        """
        Evaluate a declaration.

        The signal/instance was already created in Pass 1.
        Look it up and return its value.
        """
        # Extract the name from the declaration
        if not isinstance(decl.expr, parse.Identifier):
            raise ElaborationError("Declaration expression must be an identifier")

        name = decl.expr.name

        # Check what type of declaration this is
        if isinstance(decl.type, (parse.WireType, parse.InputType, parse.OutputType, parse.BidirType)):
            # Signal declaration - look up the signal
            signal = self.board.get_signal(name)
            if signal is None:
                raise ElaborationError(f"Signal {name} was not created in Pass 1")
            return BitsValue(nets=signal.nets)

        elif isinstance(decl.type, parse.ChipType):
            # Instance declaration - look up the instance and process arguments
            instance = self.board.get_instance(name)
            if instance is None:
                raise ElaborationError(f"Instance {name} was not created in Pass 1")

            # Process chip arguments to connect pins
            self._process_chip_arguments(instance, decl.args)

            return InstanceValue(instance=instance)

        else:
            raise ElaborationError(f"Unknown declaration type: {type(decl.type).__name__}")

    def _eval_assignment(self, assign: parse.Assignment) -> NoValue:
        """
        Evaluate an assignment: target = source.

        Both sides must evaluate to BitsValue.
        Widths must match exactly - mismatches are an error.
        Joins corresponding nets bit-by-bit.
        """
        target_value = self._eval(assign.target)
        source_value = self._eval(assign.value)

        # Both sides must be BitsValue
        if not isinstance(target_value, BitsValue):
            raise ElaborationError("Assignment target must be a bit vector")
        if not isinstance(source_value, BitsValue):
            raise ElaborationError("Assignment source must be a bit vector")

        # Widths must match
        target_width = len(target_value.nets)
        source_width = len(source_value.nets)
        if target_width != source_width:
            raise ElaborationError(
                f"Width mismatch in assignment: target has {target_width} bits, "
                f"source has {source_width} bits"
            )

        # Join corresponding nets
        for i in range(target_width):
            self.board.join_nets(target_value.nets[i], source_value.nets[i])

        return NoValue()

    def _eval_concatenation(self, concat: parse.Concatenation) -> BitsValue:
        """
        Evaluate a concatenation: A, B, C.

        All sub-expressions must evaluate to BitsValue.
        Concatenates the net lists with leftmost operand in MSB positions.
        For example, (A, B) places A's bits in the MSB and B's bits in the LSB.
        """
        all_nets = []

        # Evaluate each expression and collect nets
        # Process in REVERSE order: rightmost goes in LSB positions (lower indices)
        for expr in reversed(concat.exprs):
            value = self._eval(expr)
            if not isinstance(value, BitsValue):
                raise ElaborationError("Concatenation operands must be bit vectors")
            # Append nets: rightmost first (LSB), then leftmost (MSB)
            all_nets.extend(value.nets)

        return BitsValue(nets=all_nets)

    def _eval_bus_index(self, bus_idx: parse.BusIndex) -> BitsValue:
        """
        Evaluate bus indexing: signal[3] or signal[7:0].

        Base expression must evaluate to BitsValue.
        Extract the appropriate nets.

        Handle:
        - SingleIndex: return 1-bit BitsValue
        - RangeIndex: return multi-bit BitsValue with MSB:LSB ordering

        Bounds checking required.
        """
        # Evaluate the base expression
        base_value = self._eval(bus_idx.expr)
        if not isinstance(base_value, BitsValue):
            raise ElaborationError("Bus indexing can only be applied to bit vectors")

        nets = base_value.nets
        width = len(nets)

        # Handle single index: signal[3]
        if isinstance(bus_idx.index, parse.IndexSingle):
            idx = bus_idx.index.index
            if idx < 0 or idx >= width:
                raise ElaborationError(
                    f"Bit index {idx} out of range for {width}-bit vector"
                )
            return BitsValue(nets=[nets[idx]])

        # Handle range index: signal[7:0]
        elif isinstance(bus_idx.index, parse.IndexRange):
            msb = bus_idx.index.msb
            lsb = bus_idx.index.lsb

            # Validate MSB:LSB notation (descending)
            if msb < lsb:
                raise ElaborationError(
                    f"Bit range must be MSB:LSB (descending), got [{msb}:{lsb}]"
                )

            # Bounds checking
            if lsb < 0 or msb >= width:
                raise ElaborationError(
                    f"Bit range [{msb}:{lsb}] out of range for {width}-bit vector"
                )

            # Extract nets from lsb to msb (inclusive)
            # Result has bit i at index i-lsb
            result_nets = [nets[i] for i in range(lsb, msb + 1)]
            return BitsValue(nets=result_nets)

        else:
            raise ElaborationError(f"Unknown index type: {type(bus_idx.index).__name__}")

    def _eval_member_access(self, member: parse.MemberAccess) -> BitsValue:
        """
        Evaluate member access: instance.pin.

        Base expression must evaluate to InstanceValue.
        Return BitsValue with the pin's net (single-bit).

        Pin name could be a string (logical name) or int (physical pin number).
        """
        # Evaluate the base expression (should be an instance)
        base_value = self._eval(member.expr)
        if not isinstance(base_value, InstanceValue):
            raise ElaborationError("Member access can only be applied to chip instances")

        instance = base_value.instance

        # Extract the pin name
        # Parser stores member as str (named pin) or int (numbered pin)
        if isinstance(member.member, str):
            pin_name = member.member
        elif isinstance(member.member, int):
            # Physical pin number
            pin_name = str(member.member)
        else:
            raise ElaborationError(
                f"Invalid member access: {type(member.member).__name__}"
            )

        # Look up the pin
        net = instance.get_pin_net(pin_name)
        if net is None:
            raise ElaborationError(
                f"Pin '{pin_name}' not found on instance '{instance.name}' "
                f"of type '{instance.chip.name}'"
            )

        # Return as single-bit BitsValue
        return BitsValue(nets=[net])

    def _eval_call(self, call: parse.Call) -> InstanceValue:
        """
        Evaluate a chip instantiation call.

        This handles anonymous instances. Named instances are handled by _eval_declaration.

        Process arguments:
        - For positional args: map to pin names using chip definition
        - For named args: use pin name directly
        - For underscore: skip (leave unconnected)
        - For other expressions: eval to BitsValue and join with pin net (single-bit)

        Return InstanceValue so it can be used in member access chains.
        """
        # Get chip name
        if not isinstance(call.expr, parse.Identifier):
            raise ElaborationError("Chip call must use an identifier")

        chip_name = call.expr.name

        # Get chip definition
        chip_def = CHIP_LIBRARY.get(chip_name)
        if chip_def is None:
            raise ElaborationError(f"Unknown chip type: {chip_name}")

        # Find the anonymous instance created in Pass 1
        # For now, we'll look for instances of this chip type
        # TODO: Better tracking of anonymous instances (this is fragile)
        instance = None
        for inst in self.board.instances.values():
            if inst.chip.name == chip_name and inst.name.startswith("_anon_"):
                # Check if this instance has already been connected
                # (all pins should be unconnected still)
                if all(self.board.find_net(net) == net for net in inst.pins.values()):
                    instance = inst
                    break

        if instance is None:
            raise ElaborationError(
                f"No anonymous instance found for {chip_name} "
                f"(this might be a bug in Pass 1)"
            )

        # Process arguments and connect to pins
        self._process_chip_arguments(instance, call.args)

        return InstanceValue(instance=instance)

    def _process_chip_arguments(self, instance: Instance, args: Optional[parse.Arguments]) -> None:
        """
        Process chip arguments and join nets to instance pins.

        Handles both positional and named arguments.
        Skips underscore (unconnected pins).
        """
        if args is None:
            return

        chip_def = instance.chip
        connected_pins: Set[str] = set()  # Track which pins have been connected

        # Process positional arguments
        if args.positional:
            if len(args.positional) > len(chip_def.positional_pins):
                raise ElaborationError(
                    f"Too many positional arguments for {chip_def.name}: "
                    f"expected {len(chip_def.positional_pins)}, got {len(args.positional)}"
                )

            for i, arg in enumerate(args.positional):
                pin_name = chip_def.positional_pins[i]
                self._connect_pin_argument(instance, pin_name, arg, connected_pins)

        # Process named arguments
        if args.named:
            for named_arg in args.named:
                pin_name = named_arg.name

                # Check pin exists (positional pins are guaranteed to exist by chip definition)
                if pin_name not in chip_def.pins:
                    raise ElaborationError(
                        f"Pin '{pin_name}' not found on chip {chip_def.name}"
                    )

                self._connect_pin_argument(instance, pin_name, named_arg.expr, connected_pins)

    def _connect_pin_argument(
        self,
        instance: Instance,
        pin_name: str,
        arg: parse.Expression,
        connected_pins: Set[str]
    ) -> None:
        """
        Connect a single pin argument to an instance pin.

        Handles validation and net joining for one pin connection.
        Skips underscore (leaves pin unconnected).
        Updates connected_pins set to track duplicate connections.
        """
        # Skip underscore (unconnected pin)
        if isinstance(arg, parse.Underscore):
            return

        # Check if pin already connected
        if pin_name in connected_pins:
            raise ElaborationError(
                f"Pin '{pin_name}' on {instance.chip.name} specified multiple times"
            )

        # Evaluate argument
        arg_value = self._eval(arg)
        if not isinstance(arg_value, BitsValue):
            raise ElaborationError(
                f"Pin argument must be a bit vector, got {type(arg_value).__name__}"
            )

        # Check single-bit (all pins are 1-bit)
        if len(arg_value.nets) != 1:
            raise ElaborationError(
                f"Pin '{pin_name}' on {instance.chip.name} must be connected to a single bit, "
                f"got {len(arg_value.nets)} bits"
            )

        # Get pin net and join
        pin_net = instance.get_pin_net(pin_name)
        if pin_net is None:
            raise ElaborationError(f"Pin '{pin_name}' not found on instance")

        self.board.join_nets(pin_net, arg_value.nets[0])
        connected_pins.add(pin_name)

    def _generate_anon_name(self) -> str:
        """Generate a unique name for an anonymous instance."""
        name = f"_anon_{self._anon_instance_counter}"
        self._anon_instance_counter += 1
        return name
