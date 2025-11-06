"""
Chip library management for the digital circuit DSL.

Loads chip definitions from .dsl files and provides them to the elaborator.
Replaces the hardcoded CHIP_LIBRARY in board.py.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
from enum import Enum
from pathlib import Path

import parse


# ============================================================================
# Chip Definition (from board.py - will be moved here eventually)
# ============================================================================

class PinDirection(Enum):
    """Pin direction."""
    INPUT = "input"
    OUTPUT = "output"
    BIDIR = "bidir"
    POWER = "power"


@dataclass
class PinDefinition:
    """Definition of a single pin (all pins are 1-bit for now)."""
    name: str
    direction: PinDirection


@dataclass
class ChipDefinition:
    """
    Definition of a chip type.

    Defines the pins and their order for a chip type.
    """
    name: str
    pins: Dict[str, PinDefinition]
    positional_pins: List[str]  # Order for positional arguments

    def get_pin(self, name: str) -> Optional[PinDefinition]:
        """Get pin definition by name."""
        return self.pins.get(name)


# ============================================================================
# Chip Library
# ============================================================================

class ChipLibrary:
    """
    Manages chip definitions loaded from .dsl files.

    Usage:
        library = ChipLibrary()

        # Load chips from file
        ast = parse.parse_file("my_chips.dsl")
        library.add_file(ast)

        chip_def = library.get("74HC00")
    """

    def __init__(self):
        """Initialize empty chip library."""
        self.chips: Dict[str, ChipDefinition] = {}

    def get(self, chip_name: str) -> Optional[ChipDefinition]:
        """
        Look up a chip definition by name.

        Returns None if chip is not found.
        """
        return self.chips.get(chip_name)

    def add_chip(self, chip_def: ChipDefinition) -> None:
        """
        Add a chip definition to the library.

        Raises ValueError if chip already exists.
        """
        if chip_def.name in self.chips:
            raise ValueError(f"Chip '{chip_def.name}' already defined")
        self.chips[chip_def.name] = chip_def

    def add_file(self, file_ast: parse.File) -> None:
        """
        Add chip definitions from a parsed File AST.

        Extracts all 'chip' definitions from the file.
        Ignores 'board' definitions.

        Args:
            file_ast: Parsed File AST (from parse.parse() or parse.parse_file())

        Raises:
            ValueError: If chip definition is invalid or chip already exists
        """
        # Extract chip definitions
        for chip_ast in file_ast.chips:
            chip_def = self._convert_chip_ast(chip_ast)
            self.add_chip(chip_def)

    def _convert_chip_ast(self, chip_ast: parse.Chip) -> ChipDefinition:
        """
        Convert a parsed Chip AST node into a ChipDefinition.

        A chip definition should only contain port declarations (input/output/bidir).
        If it contains anything else (wires, instances, assignments), that's an error.

        Multi-bit pins are not supported yet - all pins must be single-bit.

        The positional parameter order is defined by chip_ast.params (if provided).
        """
        chip_name = chip_ast.name.name  # chip_ast.name is an Identifier

        pins: Dict[str, PinDefinition] = {}

        # Process each expression in the chip body to build pins dict
        for expr in chip_ast.expressions:
            # Validate that it's a declaration
            if not isinstance(expr, parse.Declaration):
                raise ValueError(
                    f"Chip '{chip_name}' contains non-declaration statement: {type(expr).__name__}"
                )

            # Get pin name (should be Identifier)
            if not isinstance(expr.expr, parse.Identifier):
                raise ValueError(
                    f"Chip '{chip_name}' port declaration must use simple identifier, "
                    f"got {type(expr.expr).__name__}"
                )
            pin_name = expr.expr.name

            # Check for multi-bit (not supported yet)
            if expr.width is not None:
                raise ValueError(
                    f"Chip '{chip_name}' pin '{pin_name}': multi-bit pins not supported yet"
                )

            # Check that declaration has no call arguments
            if expr.args is not None:
                raise ValueError(
                    f"Chip '{chip_name}' pin '{pin_name}': port declarations cannot have arguments"
                )

            # Convert type to direction
            direction = self._convert_port_type(expr.type)

            # Check for duplicate pin name
            if pin_name in pins:
                raise ValueError(f"Chip '{chip_name}' has duplicate pin '{pin_name}'")

            # Add pin
            pins[pin_name] = PinDefinition(name=pin_name, direction=direction)

        # Validate positional parameters
        # chip_ast.params is a list of parameter names (strings)
        positional_pins = chip_ast.params  # Use parameter list directly

        # Check for duplicates in positional parameters
        if len(positional_pins) != len(set(positional_pins)):
            raise ValueError(f"Chip '{chip_name}' has duplicate names in parameter list")

        # Validate that all positional parameters correspond to declared pins
        for param_name in positional_pins:
            if param_name not in pins:
                raise ValueError(
                    f"Chip '{chip_name}' parameter '{param_name}' does not correspond to any declared pin"
                )

        return ChipDefinition(
            name=chip_name,
            pins=pins,
            positional_pins=positional_pins
        )

    def _convert_port_type(self, type_node: parse.Type) -> PinDirection:
        """
        Convert a parse.Type node to a PinDirection.

        parse.InputType -> PinDirection.INPUT
        parse.OutputType -> PinDirection.OUTPUT
        parse.BidirType -> PinDirection.BIDIR

        Raises ValueError for WireType or ChipType (invalid in chip definitions).
        """
        if isinstance(type_node, parse.InputType):
            return PinDirection.INPUT
        elif isinstance(type_node, parse.OutputType):
            return PinDirection.OUTPUT
        elif isinstance(type_node, parse.BidirType):
            return PinDirection.BIDIR
        elif isinstance(type_node, parse.WireType):
            raise ValueError("Chip definitions cannot contain 'wire' type (only input/output/bidir)")
        elif isinstance(type_node, parse.ChipType):
            raise ValueError(f"Chip definitions cannot contain chip type '{type_node.name}'")
        else:
            raise ValueError(f"Unknown type node: {type(type_node).__name__}")


# ============================================================================
# Standard Library
# ============================================================================

def load_standard_chips() -> ChipLibrary:
    """
    Load standard chip library.

    Loads standard 74HC series chips from stdlib.py.

    Returns:
        ChipLibrary with standard chips (74HC00, 74HC02, 74HC04, 74HC32, 74HC86, 74HC374)
    """
    from stdlib import STDLIB_DSL

    library = ChipLibrary()
    ast = parse.parse(STDLIB_DSL)
    library.add_file(ast)
    return library
