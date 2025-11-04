# Agent Notes for DSL Project

## Project Goals

This is a DSL for describing board-level TTL-style digital circuitry. The goal is to create a simple, clean language for defining circuit boards with chip instantiations and wire connections.

## Design Philosophy

**Permissive grammar**: The grammar allows many syntactically valid but semantically nonsensical constructs. Semantic validation happens after parsing. This keeps the parser simpler and provides better error messages to users.

**Simplicity over features**: When in doubt, defer features to "Future Ideas" rather than adding complexity now. The user explicitly rejected several features with "ignore for now."

## Communication Conventions

When working on the spec or asking questions, use these annotations:

- **`TODO:`** - Written by Claude when something is undefined or needs clarification
- **`A:`** - Written by the user as an answer to a TODO
- **`FIX:`** - Written by the user as instructions to Claude for corrections

**Workflow**: Claude adds TODOs for unclear aspects. User responds with answers (A:) or corrections (FIX:). Claude then incorporates these into the spec, removing the annotations. Final spec should have no TODO/A/FIX comments.

## Working with the User

- **Don't assume**: Use TODO for anything undefined or underdefined
- **Be explicit**: When the user says "ignore for now," move it to Future Ideas (without TODO annotation)
- **Stay focused**: Remove information from agent notes that can be easily deduced from reading the spec
- **Be brief**: Keep documentation concise and high-level

## Current State

The spec.md contains a complete EBNF grammar and all design decisions. All TODOs have been answered and incorporated. No implementation exists yet.
