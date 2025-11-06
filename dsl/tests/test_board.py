"""
Tests for the Board IR.
"""

import pytest
from pathlib import Path
import sys

# Add parent directory to path so we can import modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from board import Board, Net, Signal, PortDirection


class TestBoard:
    """Test the Board class."""

    def test_board_creation(self):
        """Test creating a board."""
        board = Board(name="Test")
        assert board.name == "Test"
        assert len(board.signals) == 0
        assert len(board.instances) == 0

    def test_constant_nets_initialized(self):
        """Test that GND and VCC nets are initialized."""
        board = Board(name="Test")
        assert board.NET_GND == Net(0)
        assert board.NET_VCC == Net(1)

    def test_new_net_without_name(self):
        """Test allocating a new net without a name."""
        board = Board(name="Test")
        net1 = board.new_net()
        net2 = board.new_net()

        assert net1 == Net(2)  # First user net
        assert net2 == Net(3)  # Second user net
        assert net1 != net2

    def test_new_net_with_name(self):
        """Test allocating a new net with a name."""
        board = Board(name="Test")
        net = board.new_net("my_wire")

        assert net == Net(2)
        assert board._net_names[2] == "my_wire"

    def test_new_net_increments(self):
        """Test that net IDs increment correctly."""
        board = Board(name="Test")
        nets = [board.new_net() for _ in range(10)]

        for i, net in enumerate(nets):
            assert net == Net(i + 2)  # Start at 2 (0 and 1 are reserved)

    def test_join_nets_basic(self):
        """Test joining two nets."""
        board = Board(name="Test")
        net1 = board.new_net("A")
        net2 = board.new_net("B")

        board.join_nets(net1, net2)

        # They should have the same root
        assert board.find_net(net1) == board.find_net(net2)

    def test_join_nets_transitive(self):
        """Test that net joining is transitive."""
        board = Board(name="Test")
        net1 = board.new_net("A")
        net2 = board.new_net("B")
        net3 = board.new_net("C")

        board.join_nets(net1, net2)
        board.join_nets(net2, net3)

        # All three should have the same root
        root = board.find_net(net1)
        assert board.find_net(net2) == root
        assert board.find_net(net3) == root

    def test_join_nets_multiple_groups(self):
        """Test maintaining multiple separate net groups."""
        board = Board(name="Test")

        # Group 1: A, B
        netA = board.new_net("A")
        netB = board.new_net("B")
        board.join_nets(netA, netB)

        # Group 2: C, D
        netC = board.new_net("C")
        netD = board.new_net("D")
        board.join_nets(netC, netD)

        # Within groups should have same root
        assert board.find_net(netA) == board.find_net(netB)
        assert board.find_net(netC) == board.find_net(netD)

        # Between groups should have different roots
        assert board.find_net(netA) != board.find_net(netC)

    def test_find_net_on_unjoned_net(self):
        """Test that find_net on an unjoined net returns itself."""
        board = Board(name="Test")
        net = board.new_net("solo")

        # A net that hasn't been joined should be its own root
        assert board.find_net(net) == net

    def test_join_with_constants(self):
        """Test joining user nets with constant nets."""
        board = Board(name="Test")
        net = board.new_net("tied_low")

        board.join_nets(net, board.NET_GND)

        # Net should be in same group as GND
        assert board.find_net(net) == board.find_net(board.NET_GND)

    def test_join_gnd_and_vcc(self):
        """Test that we can join GND and VCC (even though it's a short)."""
        board = Board(name="Test")

        # This should work (error checking comes later)
        board.join_nets(board.NET_GND, board.NET_VCC)

        # They should now have the same root
        assert board.find_net(board.NET_GND) == board.find_net(board.NET_VCC)

    def test_add_signal(self):
        """Test adding a signal to the board."""
        board = Board(name="Test")
        net = board.new_net()
        signal = Signal(name="A", nets=[net])

        board.add_signal(signal)

        assert "A" in board.signals
        assert board.signals["A"] == signal

    def test_add_signal_duplicate_name(self):
        """Test that adding duplicate signal names raises an error."""
        board = Board(name="Test")
        net1 = board.new_net()
        net2 = board.new_net()

        signal1 = Signal(name="A", nets=[net1])
        signal2 = Signal(name="A", nets=[net2])

        board.add_signal(signal1)

        with pytest.raises(Exception, match="Duplicate signal"):
            board.add_signal(signal2)

    def test_get_signal(self):
        """Test retrieving a signal by name."""
        board = Board(name="Test")
        net = board.new_net()
        signal = Signal(name="DATA", nets=[net])

        board.add_signal(signal)

        assert board.get_signal("DATA") == signal
        assert board.get_signal("NONEXISTENT") is None


class TestSignal:
    """Test the Signal class."""

    def test_signal_width_single_bit(self):
        """Test width property for single-bit signal."""
        net = Net(0)
        signal = Signal(name="A", nets=[net])
        assert signal.width == 1

    def test_signal_width_multi_bit(self):
        """Test width property for multi-bit signal."""
        nets = [Net(i) for i in range(8)]
        signal = Signal(name="DATA", nets=nets)
        assert signal.width == 8

    def test_signal_index_single_bit(self):
        """Test indexing a single bit."""
        nets = [Net(i) for i in range(8)]
        signal = Signal(name="DATA", nets=nets)

        assert signal[0] == Net(0)
        assert signal[3] == Net(3)
        assert signal[7] == Net(7)

    def test_signal_index_out_of_bounds(self):
        """Test that indexing out of bounds raises an error."""
        nets = [Net(i) for i in range(4)]
        signal = Signal(name="DATA", nets=nets)

        with pytest.raises(IndexError, match="out of range"):
            signal[4]

        with pytest.raises(IndexError, match="out of range"):
            signal[-1]

    def test_signal_slice_msb_lsb(self):
        """Test slicing with MSB:LSB notation."""
        nets = [Net(i) for i in range(8)]
        signal = Signal(name="DATA", nets=nets)

        result = signal[7:4]
        assert result == [Net(4), Net(5), Net(6), Net(7)]

    def test_signal_slice_descending_required(self):
        """Test that ascending slices are rejected."""
        nets = [Net(i) for i in range(8)]
        signal = Signal(name="DATA", nets=nets)

        with pytest.raises(ValueError, match="must be MSB:LSB"):
            signal[4:7]

    def test_signal_slice_out_of_bounds(self):
        """Test that out-of-bounds slices are rejected."""
        nets = [Net(i) for i in range(8)]
        signal = Signal(name="DATA", nets=nets)

        with pytest.raises(IndexError, match="out of range"):
            signal[9:4]

        with pytest.raises(IndexError, match="out of range"):
            signal[7:-1]

    def test_signal_slice_full_width(self):
        """Test slicing entire signal."""
        nets = [Net(i) for i in range(8)]
        signal = Signal(name="DATA", nets=nets)

        result = signal[7:0]
        assert result == nets

    def test_signal_slice_single_bit_range(self):
        """Test slicing a single bit using range notation."""
        nets = [Net(i) for i in range(8)]
        signal = Signal(name="DATA", nets=nets)

        result = signal[3:3]
        assert result == [Net(3)]

    def test_signal_with_direction(self):
        """Test signal with port direction."""
        net = Net(0)
        signal = Signal(name="IN", nets=[net], direction=PortDirection.INPUT)

        assert signal.direction == PortDirection.INPUT

    def test_signal_without_direction(self):
        """Test signal without port direction (internal wire)."""
        net = Net(0)
        signal = Signal(name="W", nets=[net])

        assert signal.direction is None
