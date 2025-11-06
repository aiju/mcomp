"""
Utility data structures and algorithms.
"""

from typing import Dict


class UnionFind:
    """
    Generic union-find (disjoint-set) data structure.

    This is a standard union-find implementation with path compression
    and union-by-rank. Not circuit-specific - can be used for any
    application that needs to track equivalence classes.
    """

    def __init__(self):
        """Initialize empty union-find structure."""
        self._parent: Dict[int, int] = {}
        self._rank: Dict[int, int] = {}

    def make_set(self, x: int) -> None:
        """
        Create a new set containing only x.

        If x is already in a set, this is a no-op.
        """
        if x not in self._parent:
            self._parent[x] = x
            self._rank[x] = 0

    def find(self, x: int) -> int:
        """
        Find the root (representative) of the set containing x.

        Uses path compression: all nodes on the path to root are updated
        to point directly to the root for faster future queries.
        """
        if x not in self._parent:
            raise ValueError(f"Element {x} not in union-find structure")

        if self._parent[x] != x:
            # Path compression: update parent to point directly to root
            self._parent[x] = self.find(self._parent[x])
        return self._parent[x]

    def union(self, x: int, y: int) -> None:
        """
        Merge the sets containing x and y.

        Uses union-by-rank: attach the shorter tree under the taller one
        to keep trees shallow.
        """
        root_x = self.find(x)
        root_y = self.find(y)

        if root_x == root_y:
            return  # Already in same set

        # Union by rank: attach smaller tree under larger
        if self._rank[root_x] < self._rank[root_y]:
            self._parent[root_x] = root_y
        elif self._rank[root_x] > self._rank[root_y]:
            self._parent[root_y] = root_x
        else:
            # Same rank: choose one as root and increment its rank
            self._parent[root_y] = root_x
            self._rank[root_x] += 1

    def connected(self, x: int, y: int) -> bool:
        """Check if x and y are in the same set."""
        return self.find(x) == self.find(y)
