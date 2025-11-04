"""
Comprehensive tests for width checking in the digital circuit DSL.

Tests cover:
- Bus index validation (single and range)
- Assignment width matching
- Concatenation width calculations
- Chip pin width matching
"""

import pytest
from pathlib import Path
import sys

# Add parent directory to path so we can import modules
sys.path.insert(0, str(Path(__file__).parent.parent))

import parse
import sem


class TestBusIndexValidation:
    """Test validation of bus indexing operations."""

    def test_valid_single_index(self):
        """Test valid single bit indexing."""
        code = """
        board Test {
            DATA:wire[8];
            BIT:wire;
            BIT = DATA[7];
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_single_index_out_of_bounds(self):
        """Test that out-of-bounds single index is rejected."""
        code = """
        board Test {
            DATA:wire[8];
            BIT:wire;
            BIT = DATA[8];
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Index 8 out of bounds.*width 8"):
            sem.check(ast)

    # Note: Negative indices are not supported by the grammar (syntax error, not semantic error)
    # So we don't test for negative single indices here

    def test_valid_range_index(self):
        """Test valid range indexing."""
        code = """
        board Test {
            DATA:wire[8];
            NIBBLE:wire[4];
            NIBBLE = DATA[7:4];
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_range_index_msb_out_of_bounds(self):
        """Test that range with MSB out of bounds is rejected."""
        code = """
        board Test {
            DATA:wire[8];
            RESULT:wire[4];
            RESULT = DATA[15:12];
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Range MSB 15 out of bounds.*width 8"):
            sem.check(ast)

    def test_range_index_inverted(self):
        """Test that inverted range (MSB < LSB) is rejected."""
        code = """
        board Test {
            DATA:wire[8];
            RESULT:wire[4];
            RESULT = DATA[3:6];
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Invalid range.*MSB must be >= LSB"):
            sem.check(ast)

    # Note: Negative LSB is not supported by the grammar (syntax error, not semantic error)
    # So we don't test for negative LSB here

    def test_full_width_range(self):
        """Test range covering full signal width."""
        code = """
        board Test {
            DATA:wire[8];
            COPY:wire[8];
            COPY = DATA[7:0];
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None


class TestAssignmentWidthMatching:
    """Test width matching in assignments."""

    def test_single_to_single(self):
        """Test single wire to single wire assignment."""
        code = """
        board Test {
            A:wire;
            B:wire;
            A = B;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_bus_to_bus_same_width(self):
        """Test bus to bus assignment with matching width."""
        code = """
        board Test {
            A:wire[8];
            B:wire[8];
            A = B;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_bus_to_bus_different_width(self):
        """Test bus to bus assignment with mismatched width."""
        code = """
        board Test {
            A:wire[8];
            B:wire[16];
            A = B;
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Width mismatch.*width 8.*width 16"):
            sem.check(ast)

    def test_single_to_bus(self):
        """Test single wire to bus assignment (should fail)."""
        code = """
        board Test {
            A:wire[8];
            B:wire;
            A = B;
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Width mismatch.*width 8.*width 1"):
            sem.check(ast)

    def test_bus_to_single(self):
        """Test bus to single wire assignment (should fail)."""
        code = """
        board Test {
            A:wire;
            B:wire[8];
            A = B;
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Width mismatch.*width 1.*width 8"):
            sem.check(ast)

    def test_range_to_matching_bus(self):
        """Test range assignment to matching width bus."""
        code = """
        board Test {
            A:wire[4];
            B:wire[8];
            A = B[7:4];
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_range_to_mismatched_bus(self):
        """Test range assignment to mismatched width bus."""
        code = """
        board Test {
            A:wire[4];
            B:wire[8];
            A = B[7:3];
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Width mismatch.*width 4.*width 5"):
            sem.check(ast)


class TestConcatenationWidths:
    """Test width calculations for concatenations."""

    def test_two_single_wires(self):
        """Test concatenation of two single wires."""
        code = """
        board Test {
            A:wire;
            B:wire;
            C:wire[2];
            C = A, B;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_mixed_widths(self):
        """Test concatenation of mixed width signals."""
        code = """
        board Test {
            A:wire;
            B:wire[4];
            C:wire[3];
            D:wire[8];
            D = A, B, C;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_concat_width_mismatch(self):
        """Test concatenation with mismatched target width."""
        code = """
        board Test {
            A:wire;
            B:wire;
            C:wire[3];
            C = A, B;
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Width mismatch.*width 3.*width 2"):
            sem.check(ast)

    def test_concat_with_constants(self):
        """Test concatenation with constants."""
        code = """
        board Test {
            A:wire;
            B:wire[3];
            B = 1, 0, A;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_concat_with_ranges(self):
        """Test concatenation with range selections."""
        code = """
        board Test {
            A:wire[8];
            B:wire[4];
            C:wire[4];
            D:wire[8];
            D = B, C;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None


class TestChipPinWidths:
    """Test chip pin width validation."""

    def test_single_bit_pin_connection(self):
        """Test connecting single wire to single-bit pin."""
        code = """
        board Test {
            A:input;
            B:input;
            Y:output;
            Y = IC1:74HC00(A, B).Y;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_constant_to_pin(self):
        """Test connecting constant to pin."""
        code = """
        board Test {
            A:input;
            Y:output;
            Y = IC1:74HC00(A, 1).Y;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_pin_width_mismatch(self):
        """Test connecting bus to single-bit pin (should fail)."""
        code = """
        board Test {
            A:input[8];
            B:input;
            Y:output;
            Y = IC1:74HC00(A, B).Y;
        }
        """
        ast = parse.parse(code)
        with pytest.raises(sem.SemanticError, match=r"Width mismatch on pin.*expects width 1.*got 8"):
            sem.check(ast)


class TestComplexScenarios:
    """Test complex combinations of width checking."""

    def test_chained_assignments(self):
        """Test multiple assignments with proper widths."""
        code = """
        board Test {
            A:input[8];
            B:wire[8];
            C:wire[4];
            D:output[4];

            B = A;
            C = B[7:4];
            D = C;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_concat_to_pin_chain(self):
        """Test concatenation feeding into chip, then to output."""
        code = """
        board Test {
            A:input;
            B:input;
            Y:output;

            temp:wire;
            temp = IC1:74HC00(A, B).Y;
            Y = IC2:74HC00(temp, temp).Y;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_partial_bus_extraction(self):
        """Test extracting and reassembling bus parts."""
        code = """
        board Test {
            DATA:input[8];
            HIGH:wire[4];
            LOW:wire[4];
            SWAPPED:output[8];

            HIGH = DATA[7:4];
            LOW = DATA[3:0];
            SWAPPED = LOW, HIGH;
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None


class TestEdgeCases:
    """Test edge cases in width checking."""

    def test_single_bit_bus(self):
        """Test 1-bit bus behaves like single wire."""
        code = """
        board Test {
            A:wire[1];
            B:wire;
            B = A[0];
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_zero_width_range_edge(self):
        """Test single-bit range [n:n]."""
        code = """
        board Test {
            A:wire[8];
            B:wire;
            B = A[5:5];
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None

    def test_full_width_concatenation(self):
        """Test concatenating all bits individually."""
        code = """
        board Test {
            A:wire[4];
            B:wire[4];
            B = A[3], A[2], A[1], A[0];
        }
        """
        ast = parse.parse(code)
        design = sem.check(ast)
        assert design is not None
