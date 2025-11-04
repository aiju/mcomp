"""
Data structures for semantic analysis results.

This module defines the intermediate representation (IR) after semantic checking.
Unlike the AST (parse.py), these structures represent validated, resolved designs.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Union
from enum import Enum


# ============================================================================
# Signal Types and Directions
# ============================================================================

class PortDirection(Enum):
    """Direction of a port."""
    INPUT = "input"
    OUTPUT = "output"
    BIDIR = "bidir"


@dataclass
class SignalType:
    """Type information for a signal."""
    width: int = 1  # Bus width (1 for single wire)

    def is_bus(self) -> bool:
        return self.width > 1


# ============================================================================
# Signals and Nets
# ============================================================================

@dataclass
class Signal:
    """
    A signal (wire or port) in the design.

    Only represents declared signals, not derived sub-buses like DATA[7:4].
    """
    name: str
    type: SignalType
    direction: Optional[PortDirection] = None  # None for internal wires

    # TODO: Track source location for error reporting?


@dataclass
class Net:
    """
    A net represents a connection between signals/pins.
    """
    # The signal being driven (left-hand side)
    target: 'SignalRef'

    # What drives this net (right-hand side)
    source: 'Expression'


# ============================================================================
# Signal and Pin References
# ============================================================================

@dataclass
class SignalRef:
    """
    Reference to a signal, possibly with indexing.

    Examples:
    - Simple: DATA
    - Indexed: DATA[3]
    - Range: DATA[7:0]
    """
    signal: Signal  # Resolved reference to the actual signal
    index: Optional['Index'] = None


@dataclass
class Index:
    """Index specification for signal reference."""
    pass


@dataclass
class SingleIndex(Index):
    """Single bit index: [n]"""
    bit: int


@dataclass
class RangeIndex(Index):
    """Range index: [msb:lsb]"""
    msb: int
    lsb: int

    @property
    def width(self) -> int:
        return self.msb - self.lsb + 1


@dataclass
class PinRef:
    """
    Reference to a pin on a chip instance.

    Example: IC1.Y or IC1.3
    """
    instance: 'ChipInstance'  # Resolved reference to the instance
    pin: str  # Pin name (resolved from name or number)


# ============================================================================
# Chip Definitions and Instances
# ============================================================================

class PinDirection(Enum):
    """Direction of a chip pin."""
    INPUT = "input"
    OUTPUT = "output"
    BIDIR = "bidir"
    POWER = "power"  # VCC/GND (usually implicit)


@dataclass
class PinDefinition:
    """
    Definition of a single pin on a chip.
    """
    name: str  # Logical name (e.g., "A", "B", "Y", "CLK")
    direction: PinDirection
    width: int = 1  # Bus width for multi-bit pins (default 1)
    # TODO: Physical pin number for package? (e.g., pin 1, 2, 3...)


@dataclass
class ChipDefinition:
    """
    Definition of a chip type.

    For now, these will be hardcoded. In the future, could be loaded from a library.
    """
    name: str  # e.g., "74HC00"

    # Pin definitions - dict for fast lookup by name
    pins: Dict[str, PinDefinition] = field(default_factory=dict)

    # Positional pin order - list of pin names for positional argument mapping
    # E.g., ["A", "B", "Y"] means first positional arg goes to A, second to B, etc.
    positional_pins: List[str] = field(default_factory=list)

    # TODO: Add behavioral model or simulation function?
    # TODO: Multi-gate packages (74HC00 has 4 gates) - how to represent?

    def get_pin(self, name: str) -> Optional[PinDefinition]:
        """Get a pin definition by name."""
        return self.pins.get(name)

    def validate_positional_count(self, count: int) -> bool:
        """Check if the number of positional arguments is valid."""
        return count <= len(self.positional_pins)

    def get_positional_pin_name(self, index: int) -> Optional[str]:
        """Get the pin name for a positional argument index."""
        if index < len(self.positional_pins):
            return self.positional_pins[index]
        return None


@dataclass
class ChipInstance:
    """
    An instantiated chip on a board.

    Example: IC1:74HC00(A, B)
    """
    name: str
    chip_def: ChipDefinition  # Reference to the chip definition

    # Pin connections: pin name -> expression (or None for unconnected/underscore)
    connections: Dict[str, Optional['Expression']] = field(default_factory=dict)


# ============================================================================
# Expressions (for connections)
# ============================================================================

@dataclass
class Expression:
    """Base class for expressions in the IR."""

    def width(self) -> int:
        """
        Calculate the bit width of this expression.

        Returns:
            Width in bits (1 for single wire, N for N-bit bus)

        Raises:
            NotImplementedError: Subclasses must implement this
        """
        raise NotImplementedError(f"{type(self).__name__} must implement width()")


@dataclass
class SignalExpr(Expression):
    """Reference to a signal."""
    ref: SignalRef

    def width(self) -> int:
        """Calculate width based on signal type and indexing."""
        base_width = self.ref.signal.type.width

        if self.ref.index is None:
            # Full signal reference
            return base_width
        elif isinstance(self.ref.index, SingleIndex):
            # Single bit: always 1
            return 1
        elif isinstance(self.ref.index, RangeIndex):
            # Range: msb - lsb + 1
            return self.ref.index.width
        else:
            raise ValueError(f"Unknown index type: {type(self.ref.index)}")


@dataclass
class PinExpr(Expression):
    """Reference to a chip pin."""
    ref: PinRef

    def width(self) -> int:
        """Get width from pin definition."""
        pin_def = self.ref.instance.chip_def.get_pin(self.ref.pin)
        if pin_def is None:
            raise ValueError(f"Unknown pin {self.ref.pin} on {self.ref.instance.chip_def.name}")

        # Get width from pin definition (default to 1 for backward compatibility)
        return getattr(pin_def, 'width', 1)


@dataclass
class ConstantExpr(Expression):
    """Constant value (0 or 1)."""
    value: int

    def width(self) -> int:
        """Constants are always 1-bit."""
        return 1


@dataclass
class ConcatExpr(Expression):
    """Concatenation of multiple expressions."""
    exprs: List[Expression]

    def width(self) -> int:
        """Width is sum of all sub-expression widths."""
        return sum(e.width() for e in self.exprs)


# Note: Underscore (unconnected pins) are represented as None in connections dict


# ============================================================================
# Board Definition
# ============================================================================

@dataclass
class Board:
    """
    A board definition after semantic analysis.

    This is the validated, resolved version of a board.
    """
    name: str

    # All signals (ports and wires) - direction in Signal distinguishes them
    signals: Dict[str, Signal] = field(default_factory=dict)

    # Chip instances
    instances: Dict[str, ChipInstance] = field(default_factory=dict)

    # Connections (assignments)
    connections: List[Net] = field(default_factory=list)


# ============================================================================
# Top-level Design
# ============================================================================

@dataclass
class Design:
    """
    Complete design after semantic analysis.

    Contains all boards in the design.
    """
    boards: Dict[str, Board] = field(default_factory=dict)

    def get_board(self, name: str) -> Optional[Board]:
        """Get a board by name."""
        return self.boards.get(name)


# ============================================================================
# Chip Library (Hardcoded Definitions)
# ============================================================================

# TODO: Move this to a separate file or load from external definitions?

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


def get_chip_definition(chip_type: str) -> Optional[ChipDefinition]:
    """
    Look up a chip definition by type name.

    Returns None if chip type is not found.
    """
    return CHIP_LIBRARY.get(chip_type)


# TODO: Should we have a separate phase for elaboration (after semantic analysis)
# that resolves all references and builds the full netlist?

# TODO: Error tracking - should semantic checker build up a list of errors,
# or raise exceptions immediately?

# TODO: Do we need to track wire widths in connections and validate they match?
