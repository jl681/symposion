"""Compatibility imports for the original argument graph API."""

from symposion.domain.argument import (
    ARGUMENT_SCHEMA_VERSION, INFERENCE_FIELDS, LOCAL_ID, NODE_FIELDS,
    Argument, ArgumentBasis, ArgumentNode, Inference, NodeRole, is_argument_id,
)

__all__ = [
    "ARGUMENT_SCHEMA_VERSION", "INFERENCE_FIELDS", "LOCAL_ID", "NODE_FIELDS",
    "Argument", "ArgumentBasis", "ArgumentNode", "Inference", "NodeRole", "is_argument_id",
]
