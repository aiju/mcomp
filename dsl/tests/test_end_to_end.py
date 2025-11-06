"""
End-to-end tests for the elaborator.
"""

import pytest
from pathlib import Path
import sys

# Add parent directory to path so we can import modules
sys.path.insert(0, str(Path(__file__).parent.parent))

import parse
from board import Elaborator


class TestEndToEnd:
    """End-to-end elaboration tests."""

    def test_simple_example(self):
        """Test elaborating the simple.dsl example."""
        # Parse the file
        ast = parse.parse_file("examples/simple.dsl")

        # Elaborate the first board
        elaborator = Elaborator()
        board = elaborator.elaborate_board(ast.boards[0])

        # Basic sanity checks
        assert board is not None
        assert board.name == "Test"
        assert "A" in board.signals
        assert "B" in board.signals
        assert "IC1" in board.instances
