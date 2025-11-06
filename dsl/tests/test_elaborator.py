"""
Tests for the Elaborator (AST -> Board IR).
"""

import pytest
from pathlib import Path
import sys

# Add parent directory to path so we can import modules
sys.path.insert(0, str(Path(__file__).parent.parent))

import parse
from board import Elaborator, Board, Signal, PortDirection, ElaborationError


class TestExtractDefinitions:
    """Test Pass 1: extracting definitions from AST."""

    def test_simple_wire(self):
        """Test extracting a simple wire declaration."""
        code = "board Test { A:wire; }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert "A" in board.signals
        signal = board.signals["A"]
        assert signal.name == "A"
        assert signal.width == 1
        assert signal.direction is None

    def test_multi_bit_wire(self):
        """Test extracting a multi-bit wire declaration."""
        code = "board Test { DATA:wire[8]; }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert "DATA" in board.signals
        signal = board.signals["DATA"]
        assert signal.name == "DATA"
        assert signal.width == 8

    def test_input_port(self):
        """Test extracting an input port."""
        code = "board Test { A:input; }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert "A" in board.signals
        signal = board.signals["A"]
        assert signal.direction == PortDirection.INPUT

    def test_output_port(self):
        """Test extracting an output port."""
        code = "board Test { Y:output; }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert "Y" in board.signals
        signal = board.signals["Y"]
        assert signal.direction == PortDirection.OUTPUT

    def test_bidir_port(self):
        """Test extracting a bidirectional port."""
        code = "board Test { DATA:bidir[8]; }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert "DATA" in board.signals
        signal = board.signals["DATA"]
        assert signal.direction == PortDirection.BIDIR
        assert signal.width == 8

    def test_multiple_signals(self):
        """Test extracting multiple signal declarations."""
        code = """
        board Test {
            A:input;
            B:input;
            Y:output;
            temp:wire;
        }
        """
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert len(board.signals) == 4
        assert "A" in board.signals
        assert "B" in board.signals
        assert "Y" in board.signals
        assert "temp" in board.signals

    def test_nested_declaration_in_assignment(self):
        """Test extracting declarations nested in assignments."""
        code = "board Test { (A:wire) = (B:wire); }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert "A" in board.signals
        assert "B" in board.signals

    def test_nested_declaration_in_concatenation(self):
        """Test extracting declarations in concatenations."""
        code = "board Test { Z:wire[3] = (A:wire, B:wire, C:wire); }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert "Z" in board.signals
        assert "A" in board.signals
        assert "B" in board.signals
        assert "C" in board.signals

    def test_duplicate_signal_name_error(self):
        """Test that duplicate signal names raise an error."""
        code = """
        board Test {
            A:wire;
            A:wire;
        }
        """
        ast = parse.parse(code)

        elaborator = Elaborator()
        with pytest.raises(ElaborationError, match="Duplicate signal"):
            elaborator.elaborate_board(ast.boards[0])

    def test_signal_nets_created(self):
        """Test that nets are created for signals."""
        code = "board Test { A:wire; DATA:wire[4]; }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        # Check single-bit signal
        signal_a = board.signals["A"]
        assert len(signal_a.nets) == 1

        # Check multi-bit signal
        signal_data = board.signals["DATA"]
        assert len(signal_data.nets) == 4

        # Nets should be different
        assert signal_a.nets[0] != signal_data.nets[0]

    def test_net_naming(self):
        """Test that nets are named appropriately."""
        code = "board Test { A:wire; DATA:wire[3]; }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        # Single-bit signal should use simple name
        signal_a = board.signals["A"]
        net_id = signal_a.nets[0].id
        assert board._net_names[net_id] == "A"

        # Multi-bit signal should use indexed names
        signal_data = board.signals["DATA"]
        for i, net in enumerate(signal_data.nets):
            assert board._net_names[net.id] == f"DATA[{i}]"

    def test_empty_board(self):
        """Test elaborating an empty board."""
        code = "board Empty { }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert board.name == "Empty"
        assert len(board.signals) == 0
        assert len(board.instances) == 0

    def test_board_name(self):
        """Test that board name is preserved."""
        code = "board MyCircuit { A:wire; }"
        ast = parse.parse(code)

        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        assert board.name == "MyCircuit"
