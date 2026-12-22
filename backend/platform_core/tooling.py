def function_tool(name, description, parameters):
    """Shared OpenAI-compatible tool schema; no dependency on a feature plugin."""
    return {'type': 'function', 'function': {'name': name, 'description': description, 'parameters': parameters}}
