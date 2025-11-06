"""
Tests for utility data structures.
"""

import pytest
from pathlib import Path
import sys

# Add parent directory to path so we can import modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from util import UnionFind


class TestUnionFind:
    """Test the UnionFind data structure."""

    def test_make_set_creates_singleton(self):
        """Test that make_set creates a singleton set."""
        uf = UnionFind()
        uf.make_set(1)
        assert uf.find(1) == 1

    def test_make_set_multiple_elements(self):
        """Test creating multiple singleton sets."""
        uf = UnionFind()
        uf.make_set(1)
        uf.make_set(2)
        uf.make_set(3)
        assert uf.find(1) == 1
        assert uf.find(2) == 2
        assert uf.find(3) == 3

    def test_make_set_idempotent(self):
        """Test that calling make_set twice on same element is a no-op."""
        uf = UnionFind()
        uf.make_set(1)
        uf.make_set(1)
        assert uf.find(1) == 1

    def test_find_nonexistent_raises(self):
        """Test that find on non-existent element raises ValueError."""
        uf = UnionFind()
        with pytest.raises(ValueError, match="Element 1 not in union-find structure"):
            uf.find(1)

    def test_union_two_elements(self):
        """Test unioning two elements."""
        uf = UnionFind()
        uf.make_set(1)
        uf.make_set(2)
        uf.union(1, 2)
        assert uf.find(1) == uf.find(2)

    def test_union_multiple_elements(self):
        """Test unioning multiple elements."""
        uf = UnionFind()
        for i in range(5):
            uf.make_set(i)

        uf.union(0, 1)
        uf.union(2, 3)
        uf.union(1, 2)

        # 0, 1, 2, 3 should all be in same set
        root = uf.find(0)
        assert uf.find(1) == root
        assert uf.find(2) == root
        assert uf.find(3) == root

        # 4 should be in its own set
        assert uf.find(4) != root

    def test_union_already_connected(self):
        """Test that unioning already-connected elements is a no-op."""
        uf = UnionFind()
        uf.make_set(1)
        uf.make_set(2)
        uf.union(1, 2)

        root = uf.find(1)
        uf.union(1, 2)  # Union again
        assert uf.find(1) == root
        assert uf.find(2) == root

    def test_connected_same_set(self):
        """Test that connected returns True for elements in same set."""
        uf = UnionFind()
        uf.make_set(1)
        uf.make_set(2)
        uf.union(1, 2)
        assert uf.connected(1, 2)

    def test_connected_different_sets(self):
        """Test that connected returns False for elements in different sets."""
        uf = UnionFind()
        uf.make_set(1)
        uf.make_set(2)
        assert not uf.connected(1, 2)

    def test_connected_self(self):
        """Test that an element is connected to itself."""
        uf = UnionFind()
        uf.make_set(1)
        assert uf.connected(1, 1)

    def test_union_chains(self):
        """Test unioning in a chain: 1-2-3-4-5."""
        uf = UnionFind()
        for i in range(1, 6):
            uf.make_set(i)

        uf.union(1, 2)
        uf.union(2, 3)
        uf.union(3, 4)
        uf.union(4, 5)

        # All should be in same set
        root = uf.find(1)
        for i in range(2, 6):
            assert uf.find(i) == root

    def test_union_star_pattern(self):
        """Test unioning in a star pattern: all connect to center."""
        uf = UnionFind()
        center = 0
        uf.make_set(center)

        for i in range(1, 10):
            uf.make_set(i)
            uf.union(center, i)

        # All should be in same set
        root = uf.find(center)
        for i in range(1, 10):
            assert uf.find(i) == root

    def test_multiple_disjoint_sets(self):
        """Test maintaining multiple disjoint sets."""
        uf = UnionFind()

        # Create three separate groups
        for i in range(9):
            uf.make_set(i)

        # Group 1: 0, 1, 2
        uf.union(0, 1)
        uf.union(1, 2)

        # Group 2: 3, 4, 5
        uf.union(3, 4)
        uf.union(4, 5)

        # Group 3: 6, 7, 8
        uf.union(6, 7)
        uf.union(7, 8)

        # Check connectivity within groups
        assert uf.connected(0, 2)
        assert uf.connected(3, 5)
        assert uf.connected(6, 8)

        # Check no connectivity between groups
        assert not uf.connected(0, 3)
        assert not uf.connected(0, 6)
        assert not uf.connected(3, 6)

    def test_path_compression(self):
        """Test that path compression works by checking parent after find."""
        uf = UnionFind()

        # Create a chain: 0 -> 1 -> 2 -> 3
        for i in range(4):
            uf.make_set(i)

        uf.union(0, 1)
        uf.union(1, 2)
        uf.union(2, 3)

        # Find the root starting from 0
        root = uf.find(0)

        # After path compression, 0's parent should point directly to root
        assert uf._parent[0] == root

    def test_union_by_rank(self):
        """Test that union by rank keeps trees shallow."""
        uf = UnionFind()

        # Create two trees of different ranks
        for i in range(8):
            uf.make_set(i)

        # Build a deeper tree: 0-1, 2-3, 0-2
        uf.union(0, 1)
        uf.union(2, 3)
        uf.union(0, 2)  # This should attach the shallower tree under deeper

        # Build a single edge tree: 4-5
        uf.union(4, 5)

        # Union the two trees
        uf.union(0, 4)

        # The larger tree's root should be the root of the combined tree
        root_large = uf.find(0)
        root_small = uf.find(4)
        assert root_large == root_small  # They're now in same set
        assert uf._rank[root_large] >= uf._rank[4]  # Rank constraint

    def test_large_number_of_elements(self):
        """Test with a large number of elements."""
        uf = UnionFind()
        n = 1000

        for i in range(n):
            uf.make_set(i)

        # Union all elements into one set
        for i in range(1, n):
            uf.union(0, i)

        # All should have same root
        root = uf.find(0)
        for i in range(1, n):
            assert uf.find(i) == root

    def test_union_with_zero(self):
        """Test that element 0 can be used (edge case)."""
        uf = UnionFind()
        uf.make_set(0)
        uf.make_set(1)
        uf.union(0, 1)
        assert uf.connected(0, 1)

    def test_negative_numbers(self):
        """Test that negative numbers can be used as elements."""
        uf = UnionFind()
        uf.make_set(-1)
        uf.make_set(-2)
        uf.union(-1, -2)
        assert uf.connected(-1, -2)
