"""
Parser for the digital circuit DSL using Lark.

This is an early draft - see TODO comments for areas needing review.
"""

from lark import Lark, Transformer, v_args, Tree, Token
from typing import Any, List, Optional, Union
from dataclasses import dataclass

# Note: The grammar handles argument_list comma ambiguity by having positional_arg
# and named_arg use decl_expr instead of full expression. This means concatenation
# in arguments requires parentheses: 74HC00((A, B), C). This is intentional.


# ============================================================================
# AST Node Definitions
# ============================================================================

@dataclass
class ASTNode:
    """Base class for all AST nodes."""
    # TODO: Add source location info (line, column) for error reporting
    pass


# Top-level structures
@dataclass
class File(ASTNode):
    """Top-level file containing boards and chips."""
    boards: List['Board']
    chips: List['Chip']


@dataclass
class Board(ASTNode):
    """Board definition."""
    name: str
    expressions: List['Expression']


@dataclass
class Chip(ASTNode):
    """Chip definition."""
    name: str
    params: List[str]  # List of parameter names for positional arguments (empty = named-only)
    expressions: List['Expression']


# Type annotations
@dataclass
class Type(ASTNode):
    """Base class for types."""
    pass


@dataclass
class WireType(Type):
    """Wire type."""
    pass


@dataclass
class InputType(Type):
    """Input port type."""
    pass


@dataclass
class OutputType(Type):
    """Output port type."""
    pass


@dataclass
class BidirType(Type):
    """Bidirectional port type."""
    pass


@dataclass
class ChipType(Type):
    """Chip type (identified by name)."""
    name: str


# Expressions
@dataclass
class Expression(ASTNode):
    """Base class for expressions."""
    pass


@dataclass
class Identifier(Expression):
    """Identifier reference."""
    name: str


@dataclass
class Constant(Expression):
    """Constant value (0 or 1)."""
    value: int


@dataclass
class Underscore(Expression):
    """Underscore placeholder for unused pins."""
    pass


@dataclass
class Assignment(Expression):
    """Assignment expression: target = value."""
    target: Expression
    value: Expression


@dataclass
class Declaration(Expression):
    """Declaration: expr : type [width] [(args)]."""
    expr: Expression
    type: Type
    width: Optional[int] = None
    args: Optional['ArgumentList'] = None


@dataclass
class Concatenation(Expression):
    """Concatenation: expr1, expr2, ..."""
    exprs: List[Expression]


@dataclass
class MemberAccess(Expression):
    """Member access: expr.member (for pin access)."""
    expr: Expression
    member: Union[str, int]  # Can be identifier or pin number


@dataclass
class BusIndex(Expression):
    """Bus indexing: expr[index]."""
    expr: Expression
    index: 'IndexSpec'


@dataclass
class Call(Expression):
    """Function/chip call: expr(args)."""
    expr: Expression
    args: Optional['ArgumentList']


# Index specifications
@dataclass
class IndexSpec(ASTNode):
    """Base class for index specifications."""
    pass


@dataclass
class IndexSingle(IndexSpec):
    """Single bit index: [n]."""
    index: int


@dataclass
class IndexRange(IndexSpec):
    """Range index: [msb:lsb]."""
    msb: int
    lsb: int


# Arguments
@dataclass
class ArgumentList(ASTNode):
    """Argument list for chip calls."""
    positional: List[Expression]
    named: List['NamedArg']


@dataclass
class NamedArg(ASTNode):
    """Named argument: name=expr."""
    name: str
    expr: Expression


# ============================================================================
# Grammar Definition
# ============================================================================

grammar = r"""
    start: (board | chip)*

    board: "board" IDENTIFIER "{" (expression ";")* "}"

    chip: "chip" IDENTIFIER ["(" [chip_params] ")"] "{" (expression ";")* "}"

    chip_params: IDENTIFIER ("," IDENTIFIER)*

    // Expressions - precedence encoded in rule hierarchy
    ?expression: assignment_expr

    // Assignment: right-associative, lowest precedence
    assignment_expr: concat_expr ("=" assignment_expr)?

    // Concatenation: comma operator, left-associative
    concat_expr: expr ("," expr)*

    // Expression with postfix-like operators (left-recursive)
    expr: primary_expr                                        -> expr_base
        | expr ":" type bus_width? ("(" argument_list? ")")? -> expr_decl
        | expr "." (IDENTIFIER | NUMBER)                      -> expr_member
        | expr "[" index_spec "]"                             -> expr_index
        | expr "(" argument_list? ")"                         -> expr_call

    primary_expr: IDENTIFIER
                | constant
                | "_"           -> underscore
                | "(" expression ")"

    // Types
    type: "wire"       -> type_wire
        | "input"      -> type_input
        | "output"     -> type_output
        | "bidir"      -> type_bidir
        | IDENTIFIER   -> type_chip

    bus_width: "[" NUMBER "]"

    // Argument lists
    argument_list: positional_args ("," named_args)?
                 | named_args

    positional_args: expr ("," expr)*

    named_args: named_arg ("," named_arg)*

    named_arg: IDENTIFIER "=" expr

    // Bus indexing
    index_spec: NUMBER ":" NUMBER  -> index_range
              | NUMBER              -> index_single

    // Constants
    constant: "0" -> const_zero
            | "1" -> const_one

    // Lexical elements
    // IDENTIFIER must contain at least one letter (to distinguish from pure numbers)
    // This allows chip names like 74HC00 while keeping pure numbers as NUMBER tokens
    IDENTIFIER: /[a-zA-Z_][a-zA-Z0-9_]*|[0-9]+[a-zA-Z_][a-zA-Z0-9_]*/
    NUMBER: /[0-9]+/

    // Comments
    COMMENT: /\/\/[^\n]*/
    BLOCK_COMMENT: /\/\*(.|\n)*?\*\//

    // Whitespace
    %import common.WS
    %ignore WS
    %ignore COMMENT
    %ignore BLOCK_COMMENT
"""

parser = Lark(
    grammar,
    start='start',
    parser='lalr',
    propagate_positions=True,
)


class ASTBuilder(Transformer):
    """
    Transforms Lark parse tree into a custom AST.
    """

    # Top-level structures
    def start(self, definitions):
        boards = [d for d in definitions if isinstance(d, Board)]
        chips = [d for d in definitions if isinstance(d, Chip)]
        return File(boards=boards, chips=chips)

    @v_args(inline=True)
    def board(self, name, *expressions):
        return Board(name=name, expressions=list(expressions))

    def chip(self, children):
        """
        Transform chip definition.

        children can be:
        - [name, expr1, expr2, ...] - no params
        - [name, None, expr1, expr2, ...] - no params (Lark includes None for optional)
        - [name, params_list, expr1, expr2, ...] - with params

        We distinguish by checking if second element is a list (params).
        """
        name = children[0]

        # Filter out None values that Lark may include for optional elements
        children = [c for c in children if c is not None]

        # Check if second element is params (list) or expression
        if len(children) > 1 and isinstance(children[1], list):
            # Has params
            params = children[1]
            expressions = children[2:]
        else:
            # No params
            params = []
            expressions = children[1:]

        return Chip(name=name, params=params, expressions=list(expressions))

    def chip_params(self, identifiers):
        """
        Transform chip parameter list.

        Returns list of parameter name strings.
        """
        # identifiers are Identifier nodes, extract names
        return [ident.name for ident in identifiers]

    # Types
    def type_wire(self, _):
        return WireType()

    def type_input(self, _):
        return InputType()

    def type_output(self, _):
        return OutputType()

    def type_bidir(self, _):
        return BidirType()

    @v_args(inline=True)
    def type_chip(self, name):
        # name is an Identifier, extract the string
        return ChipType(name=name.name)

    # Assignment
    @v_args(inline=True)
    def assignment_expr(self, target, value=None):
        if value is None:
            return target
        return Assignment(target=target, value=value)

    # Concatenation
    def concat_expr(self, exprs):
        if len(exprs) == 1:
            return exprs[0]
        return Concatenation(exprs=exprs)

    @v_args(inline=True)
    def bus_width(self, width):
        return width

    # Primary expressions
    @v_args(inline=True)
    def primary_expr(self, child):
        """Pass through primary expression."""
        return child

    # Expression - left-recursive rules (labeled variants)
    @v_args(inline=True)
    def expr_base(self, child):
        """Base case: just pass through primary expression."""
        return child

    def expr_decl(self, children):
        """Handle declaration: expr ":" type [width] [args]"""
        left_expr = children[0]
        type_ = children[1]
        width = None
        args = None

        # Process optional width and args
        for child in children[2:]:
            if isinstance(child, int):
                width = child
            elif isinstance(child, ArgumentList):
                args = child

        return Declaration(expr=left_expr, type=type_, width=width, args=args)

    def expr_member(self, children):
        """Handle member access: expr "." member"""
        left_expr = children[0]
        member = children[1]

        # member is either Identifier or int
        if isinstance(member, Identifier):
            member = member.name

        return MemberAccess(expr=left_expr, member=member)

    @v_args(inline=True)
    def expr_index(self, left_expr, index_spec):
        """Handle bus index: expr "[" index_spec "]" """
        return BusIndex(expr=left_expr, index=index_spec)

    def expr_call(self, children):
        """Handle call: expr "(" args? ")" """
        left_expr = children[0]
        args = children[1] if len(children) > 1 else None
        return Call(expr=left_expr, args=args)

    # Index specifications
    @v_args(inline=True)
    def index_single(self, index):
        return IndexSingle(index=index)

    @v_args(inline=True)
    def index_range(self, msb, lsb):
        return IndexRange(msb=msb, lsb=lsb)

    # Arguments
    @v_args(inline=True)
    def argument_list(self, *args):
        positional = []
        named = []

        # Process arguments - they come as either positional_args, named_args, or both
        for arg in args:
            if isinstance(arg, list):
                # Check first element to determine type
                if arg and isinstance(arg[0], NamedArg):
                    named.extend(arg)
                elif arg and isinstance(arg[0], Expression):
                    positional.extend(arg)

        return ArgumentList(positional=positional, named=named)

    def positional_args(self, args):
        return args

    def named_args(self, args):
        return args

    @v_args(inline=True)
    def named_arg(self, name, expr):
        return NamedArg(name=name, expr=expr)

    # Primary expressions
    @v_args(inline=True)
    def IDENTIFIER(self, token):
        return Identifier(name=str(token))

    @v_args(inline=True)
    def NUMBER(self, token):
        return int(token)

    def const_zero(self, _):
        return Constant(value=0)

    def const_one(self, _):
        return Constant(value=1)

    def underscore(self, _):
        return Underscore()


def parse(source_code: str) -> File:
    """
    Parse DSL source code and return AST.

    TODO: Add error handling and reporting
    """
    tree = parser.parse(source_code)
    ast = ASTBuilder().transform(tree)
    return ast


def parse_file(filename: str) -> File:
    """
    Parse a DSL file.

    TODO: Add file reading error handling
    """
    with open(filename, 'r') as f:
        return parse(f.read())


def pretty_print_ast(node: ASTNode, indent: int = 0) -> str:
    """
    Pretty-print an AST node for debugging.

    TODO: Improve formatting for better readability
    """
    prefix = "  " * indent
    if isinstance(node, File):
        lines = [f"{prefix}File:"]
        for chip in node.chips:
            lines.append(pretty_print_ast(chip, indent + 1))
        for board in node.boards:
            lines.append(pretty_print_ast(board, indent + 1))
        return "\n".join(lines)
    elif isinstance(node, Board):
        lines = [f"{prefix}Board({node.name}):"]
        for expr in node.expressions:
            lines.append(pretty_print_ast(expr, indent + 1))
        return "\n".join(lines)
    elif isinstance(node, Chip):
        if len(node.params) == 0:
            params_str = ""
        else:
            params_str = f"({', '.join(node.params)})"
        lines = [f"{prefix}Chip({node.name}{params_str}):"]
        for expr in node.expressions:
            lines.append(pretty_print_ast(expr, indent + 1))
        return "\n".join(lines)
    elif isinstance(node, Assignment):
        lines = [f"{prefix}Assignment:"]
        lines.append(f"{prefix}  target:")
        lines.append(pretty_print_ast(node.target, indent + 2))
        lines.append(f"{prefix}  value:")
        lines.append(pretty_print_ast(node.value, indent + 2))
        return "\n".join(lines)
    elif isinstance(node, Declaration):
        lines = [f"{prefix}Declaration:"]
        lines.append(f"{prefix}  expr: {pretty_print_ast(node.expr, 0).strip()}")
        lines.append(f"{prefix}  type: {node.type.__class__.__name__}")
        if node.width:
            lines.append(f"{prefix}  width: {node.width}")
        if node.args:
            lines.append(f"{prefix}  args: {pretty_print_ast(node.args, 0).strip()}")
        return "\n".join(lines)
    elif isinstance(node, Concatenation):
        lines = [f"{prefix}Concatenation:"]
        for expr in node.exprs:
            lines.append(pretty_print_ast(expr, indent + 1))
        return "\n".join(lines)
    elif isinstance(node, MemberAccess):
        return f"{prefix}MemberAccess({pretty_print_ast(node.expr, 0).strip()}.{node.member})"
    elif isinstance(node, BusIndex):
        return f"{prefix}BusIndex({pretty_print_ast(node.expr, 0).strip()}[{node.index}])"
    elif isinstance(node, Call):
        args_str = f"({node.args})" if node.args else "()"
        return f"{prefix}Call({pretty_print_ast(node.expr, 0).strip()}{args_str})"
    elif isinstance(node, Identifier):
        return f"{prefix}Identifier({node.name})"
    elif isinstance(node, Constant):
        return f"{prefix}Constant({node.value})"
    elif isinstance(node, Underscore):
        return f"{prefix}Underscore"
    else:
        return f"{prefix}{node.__class__.__name__}(...)"
