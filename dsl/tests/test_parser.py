"""
Tests for the parser.
"""

import pytest
from pathlib import Path
import sys

# Add parent directory to path so we can import modules
sys.path.insert(0, str(Path(__file__).parent.parent))

import parse


class TestParserExamples:
    """Test that example files parse without errors."""

    def test_simple_parses(self):
        """Test that simple.dsl parses."""
        parse.parse_file("examples/simple.dsl")

    def test_halfadder_parses(self):
        """Test that halfadder.dsl parses."""
        parse.parse_file("examples/halfadder.dsl")

    def test_xor3_parses(self):
        """Test that xor3.dsl parses."""
        parse.parse_file("examples/xor3.dsl")

    def test_underscore_parses(self):
        """Test that underscore.dsl parses."""
        parse.parse_file("examples/underscore.dsl")


class TestParserBasics:
    """Test basic parsing functionality."""

    def test_empty_board(self):
        """Test parsing an empty board."""
        code = "board Empty { }"
        ast = parse.parse(code)
        assert ast is not None
        assert len(ast.boards) == 1
        assert ast.boards[0].name.name == "Empty"

    def test_wire_declaration(self):
        """Test parsing a wire declaration."""
        code = "board Test { A:wire; }"
        ast = parse.parse(code)
        assert ast is not None

    def test_input_declaration(self):
        """Test parsing an input declaration."""
        code = "board Test { A:input; }"
        ast = parse.parse(code)
        assert ast is not None

    def test_output_declaration(self):
        """Test parsing an output declaration."""
        code = "board Test { A:output; }"
        ast = parse.parse(code)
        assert ast is not None

    def test_chip_instantiation(self):
        """Test parsing a chip instantiation."""
        code = "board Test { IC1:74HC00(A, B); }"
        ast = parse.parse(code)
        assert ast is not None

    def test_assignment(self):
        """Test parsing an assignment."""
        code = "board Test { A:wire; B:wire; A = B; }"
        ast = parse.parse(code)
        assert ast is not None

    def test_inline_chip_with_pin_access(self):
        """Test parsing inline chip instantiation with pin access."""
        code = "board Test { A:wire; A = IC1:74HC00(B, C).Y; }"
        ast = parse.parse(code)
        assert ast is not None

    def test_constant_zero(self):
        """Test parsing constant 0."""
        code = "board Test { IC1:74HC00(0, 1); }"
        ast = parse.parse(code)
        assert ast is not None

    def test_underscore(self):
        """Test parsing underscore for unconnected pin."""
        code = "board Test { IC1:74HC00(A, _); }"
        ast = parse.parse(code)
        assert ast is not None

    def test_comments(self):
        """Test parsing with comments."""
        code = """
        // Line comment
        board Test {
            /* Block comment */
            A:wire;
        }
        """
        ast = parse.parse(code)
        assert ast is not None

    def test_multiple_boards(self):
        """Test parsing multiple boards."""
        code = """
        board First { A:wire; }
        board Second { B:wire; }
        """
        ast = parse.parse(code)
        assert ast is not None
        assert len(ast.boards) == 2
