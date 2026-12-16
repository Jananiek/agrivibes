"""Pieces shared by every tool: the field ID argument and the read-only hints."""


from mcp.types import ToolAnnotations

# Hints for the client and the model. They describe the tool; they enforce nothing.
READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)

