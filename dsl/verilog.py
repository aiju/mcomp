"""
Verilog backend for the digital circuit DSL.

Converts Board IR (from board.py) into Verilog simulation models.
Assumes chip simulation models are provided with names like ic_74HC00, ic_74HC04, etc.
"""

from typing import Dict, List, Optional
import board


class VerilogGenerator:
    """Generates Verilog code from Board IR."""

    def __init__(self, brd: board.Board):
        self.board = brd
        # Build a reverse mapping from net ID to (signal, bit_index)
        self._net_to_signal: Dict[int, tuple[board.Signal, int]] = {}
        self._build_net_mapping()

    def _build_net_mapping(self) -> None:
        """
        Build a mapping from net ID to (signal, bit_index).

        This allows us to quickly find which signal a net belongs to.
        """
        for signal in self.board.signals.values():
            for bit_idx, net in enumerate(signal.nets):
                # Map the canonical net (after union-find resolution)
                canonical_net = self.board.find_net(net)
                # Store the signal and bit index for this canonical net
                # If multiple signals map to the same canonical net, last one wins
                # (this is fine - they're all equivalent)
                self._net_to_signal[canonical_net.id] = (signal, bit_idx)

    def generate(self) -> str:
        """Generate Verilog module for the board."""
        lines = []

        # Module declaration with ports
        lines.append(f"module {self.board.name}(")

        # Collect all ports (signals with direction)
        ports = [sig for sig in self.board.signals.values() if sig.direction is not None]

        if ports:
            port_decls = []
            for signal in sorted(ports, key=lambda s: s.name):
                port_decl = self._generate_port_declaration(signal)
                port_decls.append(port_decl)
            lines.append(",\n".join(f"    {p}" for p in port_decls))

        lines.append(");")
        lines.append("")

        # Wire declarations (signals without direction)
        wires = [sig for sig in self.board.signals.values() if sig.direction is None]
        if wires:
            for signal in sorted(wires, key=lambda s: s.name):
                wire_decl = self._generate_wire_declaration(signal)
                lines.append(f"    {wire_decl};")
            lines.append("")

        # Chip instantiations
        for inst_name in sorted(self.board.instances.keys()):
            instance = self.board.instances[inst_name]
            inst_code = self._generate_instance(instance)
            lines.append(inst_code)
            lines.append("")

        lines.append("endmodule")

        return "\n".join(lines)

    def _generate_port_declaration(self, signal: board.Signal) -> str:
        """Generate a port declaration (input/output/inout)."""
        direction_map = {
            board.PortDirection.INPUT: "input",
            board.PortDirection.OUTPUT: "output",
            board.PortDirection.BIDIR: "inout"
        }

        direction = direction_map[signal.direction]

        if signal.width > 1:
            # Multi-bit port: input [7:0] DATA
            return f"{direction} [{signal.width-1}:0] {signal.name}"
        else:
            # Single-bit port: input A
            return f"{direction} {signal.name}"

    def _generate_wire_declaration(self, signal: board.Signal) -> str:
        """Generate a wire declaration for internal signals."""
        if signal.width > 1:
            # Multi-bit wire: wire [7:0] temp
            return f"wire [{signal.width-1}:0] {signal.name}"
        else:
            # Single-bit wire: wire temp
            return f"wire {signal.name}"

    def _generate_instance(self, instance: board.Instance) -> str:
        """Generate a chip instantiation."""
        lines = []

        # Chip model name: ic_74HC00, ic_74HC04, etc.
        module_name = f"ic_{instance.chip.name}"

        lines.append(f"    {module_name} {instance.name}(")

        # Generate port connections
        connections = []
        for pin_name in sorted(instance.pins.keys()):
            net = instance.pins[pin_name]
            # Get the Verilog expression for this net
            expr = self._net_to_verilog(net)
            connections.append(f"        .{pin_name}({expr})")

        lines.append(",\n".join(connections))
        lines.append("    );")

        return "\n".join(lines)

    def _net_to_verilog(self, net: board.Net) -> str:
        """
        Convert a net to a Verilog expression.

        Returns the appropriate Verilog identifier or constant for this net.
        Handles:
        - Constants (GND/VCC)
        - Signal references (single-bit and multi-bit)
        """
        # Find the canonical net after union-find resolution
        canonical = self.board.find_net(net)

        # Check for constants
        if canonical == self.board.NET_GND:
            return "1'b0"
        elif canonical == self.board.NET_VCC:
            return "1'b1"

        # Look up the signal for this canonical net
        if canonical.id in self._net_to_signal:
            signal, bit_idx = self._net_to_signal[canonical.id]

            if signal.width == 1:
                # Single-bit signal: just use the name
                return signal.name
            else:
                # Multi-bit signal: use indexed notation
                return f"{signal.name}[{bit_idx}]"

        # If we reach here, the net is not connected to any signal
        # This shouldn't happen in a well-formed circuit, but handle it gracefully
        return f"/* unconnected net {canonical.id} */ 1'bz"


def generate_verilog(brd: board.Board) -> str:
    """
    Generate Verilog code from a Board.

    Args:
        brd: The Board IR from elaboration

    Returns:
        Verilog code as a string
    """
    generator = VerilogGenerator(brd)
    return generator.generate()
