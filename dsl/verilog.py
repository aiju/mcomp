"""
Verilog backend for the digital circuit DSL.

Converts the IR (from sem.py) into Verilog simulation models.
Assumes chip simulation models are provided with names like ic_74HC00, ic_74HC04, etc.
"""

from typing import Dict, List, Set, Optional
import dat


class VerilogGenerator:
    """Generates Verilog code from the IR."""

    def __init__(self, design: dat.Design):
        self.design = design
        self.anon_counter = 0  # Counter for anonymous instance names

    def generate(self) -> str:
        """Generate Verilog code for the entire design."""
        modules = []

        for board_name, board in self.design.boards.items():
            module_code = self.generate_board(board)
            modules.append(module_code)

        return "\n\n".join(modules)

    def generate_board(self, board: dat.Board) -> str:
        """Generate a Verilog module for a board."""
        lines = []

        # Module declaration
        lines.append(f"module {board.name}(")

        # Port list
        ports = []
        for sig_name, signal in board.signals.items():
            if signal.direction:  # Only ports, not internal wires
                port_decl = self._generate_port_declaration(sig_name, signal)
                ports.append(port_decl)

        lines.append(",\n".join(f"    {p}" for p in ports))
        lines.append(");")
        lines.append("")

        # Internal wire declarations
        for sig_name, signal in board.signals.items():
            if not signal.direction:  # Internal wires only
                wire_decl = self._generate_wire_declaration(sig_name, signal)
                lines.append(f"    {wire_decl};")

        if any(not sig.direction for sig in board.signals.values()):
            lines.append("")  # Blank line after wires

        # Declare wires for chip output pins
        # We need a wire for each output pin of each instance
        output_wires = self._collect_output_wires(board)
        for wire_name in sorted(output_wires):
            lines.append(f"    wire {wire_name};")

        if output_wires:
            lines.append("")  # Blank line after output wires

        # Chip instantiations
        for inst_name, instance in board.instances.items():
            inst_code = self._generate_instance(inst_name, instance)
            lines.append(inst_code)
            lines.append("")

        # Assignment statements (connections)
        for net in board.connections:
            assign_stmt = self._generate_assignment(net)
            lines.append(f"    {assign_stmt};")

        lines.append("endmodule")

        return "\n".join(lines)

    def _generate_port_declaration(self, name: str, signal: dat.Signal) -> str:
        """Generate a port declaration (input/output/inout)."""
        direction_map = {
            dat.PortDirection.INPUT: "input",
            dat.PortDirection.OUTPUT: "output",
            dat.PortDirection.BIDIR: "inout"
        }

        direction = direction_map[signal.direction]

        if signal.type.is_bus():
            return f"{direction} [{signal.type.width-1}:0] {name}"
        else:
            return f"{direction} {name}"

    def _generate_wire_declaration(self, name: str, signal: dat.Signal) -> str:
        """Generate a wire declaration."""
        if signal.type.is_bus():
            return f"wire [{signal.type.width-1}:0] {name}"
        else:
            return f"wire {name}"

    def _collect_output_wires(self, board: dat.Board) -> Set[str]:
        """
        Collect all output pin wires that need to be declared.

        For each chip instance, we need wires for its output pins.
        """
        output_wires = set()

        for inst_name, instance in board.instances.items():
            # Find all output pins
            for pin_name, pin_def in instance.chip_def.pins.items():
                if pin_def.direction == dat.PinDirection.OUTPUT:
                    # Create wire name: instance_pin
                    wire_name = f"{inst_name}_{pin_name}"
                    output_wires.add(wire_name)

        return output_wires

    def _generate_instance(self, inst_name: str, instance: dat.ChipInstance) -> str:
        """Generate a chip instance."""
        lines = []

        # Chip model name retains original case: ic_74HC00, ic_74HC04, etc.
        module_name = f"ic_{instance.chip_def.name}"

        lines.append(f"    {module_name} {inst_name}(")

        # Generate port connections
        connections = []
        for pin_name, pin_def in instance.chip_def.pins.items():
            if pin_name in instance.connections:
                expr = instance.connections[pin_name]
                if expr is None:
                    # Unconnected (underscore) - use Verilog .foo() syntax
                    connections.append(f"        .{pin_name}()")
                else:
                    # Connected
                    expr_str = self._generate_expression(expr)
                    connections.append(f"        .{pin_name}({expr_str})")
            elif pin_def.direction == dat.PinDirection.OUTPUT:
                # Output pin - connect to the output wire
                wire_name = f"{inst_name}_{pin_name}"
                connections.append(f"        .{pin_name}({wire_name})")
            else:
                # Input pin with no connection - use .foo() syntax
                # (ERC will generate warnings for unconnected inputs)
                connections.append(f"        .{pin_name}()")

        lines.append(",\n".join(connections))
        lines.append("    );")

        return "\n".join(lines)

    def _generate_expression(self, expr: dat.Expression) -> str:
        """Generate Verilog expression from IR expression."""
        if isinstance(expr, dat.SignalExpr):
            return self._generate_signal_ref(expr.ref)
        elif isinstance(expr, dat.PinExpr):
            return self._generate_pin_ref(expr.ref)
        elif isinstance(expr, dat.ConstantExpr):
            return f"1'b{expr.value}"
        elif isinstance(expr, dat.ConcatExpr):
            # Verilog concatenation: {expr1, expr2, ...}
            exprs = [self._generate_expression(e) for e in expr.exprs]
            return "{" + ", ".join(exprs) + "}"
        else:
            raise ValueError(f"Unknown expression type: {type(expr)}")

    def _generate_signal_ref(self, ref: dat.SignalRef) -> str:
        """Generate Verilog signal reference."""
        base = ref.signal.name

        if ref.index:
            if isinstance(ref.index, dat.SingleIndex):
                return f"{base}[{ref.index.bit}]"
            elif isinstance(ref.index, dat.RangeIndex):
                return f"{base}[{ref.index.msb}:{ref.index.lsb}]"

        return base

    def _generate_pin_ref(self, ref: dat.PinRef) -> str:
        """Generate Verilog reference to a chip pin output."""
        # Pin outputs are wired to instance_pin
        return f"{ref.instance.name}_{ref.pin}"

    def _generate_assignment(self, net: dat.Net) -> str:
        """Generate an assign statement for a net."""
        target = self._generate_signal_ref(net.target)
        source = self._generate_expression(net.source)

        return f"assign {target} = {source}"


def generate_verilog(design: dat.Design) -> str:
    """
    Generate Verilog code from a design.

    Args:
        design: The design IR from semantic analysis

    Returns:
        Verilog code as a string
    """
    generator = VerilogGenerator(design)
    return generator.generate()
