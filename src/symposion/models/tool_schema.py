"""Build strict function-calling schemas for model requests."""


def tool(name, description, properties):
    return {"type": "function", "function": {
        "name": name, "description": description, "strict": True,
        "parameters": {
            "type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False,
        },
    }}
