#!/usr/bin/env python3
"""
Command-line interface for the digital circuit DSL.

Usage:
    python main.py --ast <file.dsl>       # Print AST
    python main.py --verilog <file.dsl>   # Generate Verilog
"""

import sys
import argparse
from pathlib import Path

import parse
import board
import verilog


def print_ast(filename: str) -> int:
    """Parse file and print AST."""
    try:
        ast = parse.parse_file(filename)
        print(parse.pretty_print_ast(ast))
        return 0
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def generate_verilog(filename: str) -> int:
    """Parse file, elaborate board, and generate Verilog."""
    try:
        ast = parse.parse_file(filename)

        # Elaborate the first board
        # TODO: Support multiple boards
        if not ast.boards:
            print(f"Error: No boards found in {filename}", file=sys.stderr)
            return 1

        elaborator = board.Elaborator()
        brd = elaborator.elaborate_board(ast.boards[0])

        # Generate Verilog
        verilog_code = verilog.generate_verilog(brd)
        print(verilog_code)
        return 0
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Digital circuit DSL compiler",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --ast examples/halfadder.dsl
  %(prog)s --verilog examples/xor3.dsl > xor3.v
        """
    )

    parser.add_argument(
        'filename',
        type=str,
        help='DSL source file to process'
    )

    # Operation mode (mutually exclusive)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        '--ast',
        action='store_true',
        help='Print abstract syntax tree'
    )
    group.add_argument(
        '--verilog',
        action='store_true',
        help='Generate Verilog output'
    )

    args = parser.parse_args()

    # Check file exists
    if not Path(args.filename).exists():
        print(f"Error: File not found: {args.filename}", file=sys.stderr)
        return 1

    # Dispatch to appropriate handler
    if args.ast:
        return print_ast(args.filename)
    elif args.verilog:
        return generate_verilog(args.filename)


if __name__ == "__main__":
    sys.exit(main())
