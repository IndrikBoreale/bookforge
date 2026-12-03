"""JSON schema of the script analysis answer (enforced by the API)."""

_STRINGS = {"type": "array", "items": {"type": "string"}}

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["character", "place", "organization", "item", "term"],
                    },
                    "name": {"type": "string"},
                    "aliases": _STRINGS,
                    "description": {"type": "string"},
                    "attributes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "key": {"type": "string"},
                                "value": {"type": "string"},
                            },
                            "required": ["key", "value"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["type", "name", "aliases", "description", "attributes"],
                "additionalProperties": False,
            },
        },
        "plot_points": _STRINGS,
        "timeline": _STRINGS,
        "world_rules": _STRINGS,
        "open_questions": _STRINGS,
        "contradictions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string"},
                    "explanation": {"type": "string"},
                    "passages": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "file": {"type": "string"},
                                "quote": {"type": "string"},
                            },
                            "required": ["file", "quote"],
                            "additionalProperties": False,
                        },
                    },
                    "options": _STRINGS,
                },
                "required": ["topic", "explanation", "passages", "options"],
                "additionalProperties": False,
            },
        },
    },
    "required": [
        "summary",
        "entities",
        "plot_points",
        "timeline",
        "world_rules",
        "open_questions",
        "contradictions",
    ],
    "additionalProperties": False,
}
