
"""Qwen3 local LLM dispatcher for the Autonomous Delivery OEL."""

import json

import ollama

from src.search import ALGORITHMS
from src.llm.tools import (
    TOOLS,
    plan_route_tool,
    simulate_tool,
    fragile_parcel_tool,
)

MODEL = "qwen3:4b"

TOOL_FUNCTIONS = {
    "plan_route_tool": plan_route_tool,
    "simulate_tool": simulate_tool,
    "fragile_parcel_tool": fragile_parcel_tool,
}

# Explicit argument rules for every available tool.
TOOL_ARGUMENT_RULES = {
    "plan_route_tool": {
        "required": {"algorithm"},
        "optional": {"heuristic"},
    },
    "simulate_tool": {
        "required": set(),
        "optional": {"algorithm", "heuristic", "seed", "max_steps"},
    },
    "fragile_parcel_tool": {
        "required": {
            "terrain_code",
            "carrying_fragile",
            "current_health",
        },
        "optional": set(),
    },
}

SYSTEM_PROMPT = """
You are a concise autonomous delivery dispatcher.

Select the correct tool for each request.

Rules:
- Use plan_route_tool for route planning.
- Use simulate_tool for delivery simulations.
- Use fragile_parcel_tool for fragile parcel safety.
- Pass all user-specified parameters accurately.
- Never invent tool results.
- Never claim delivery succeeded if the simulator reports a draw or failure.
- Follow fragile parcel safety recommendations.
- The planner uses fog-safe observations, never hidden terrain.
- After tool execution, give a brief factual answer.
"""


def validate_tool_arguments(name, arguments):
    """Validate tool name, argument names, required fields and values."""

    if name not in TOOL_FUNCTIONS:
        return False, f"Unknown tool: {name}"

    if not isinstance(arguments, dict):
        return False, "Tool arguments must be an object."

    rules = TOOL_ARGUMENT_RULES[name]
    required = rules["required"]
    optional = rules["optional"]

    supplied = set(arguments)

    missing = required - supplied
    unexpected = supplied - required - optional

    if missing:
        return False, f"Missing required arguments: {sorted(missing)}"

    if unexpected:
        return False, f"Unexpected arguments: {sorted(unexpected)}"

    if "algorithm" in arguments:
        algorithm = arguments["algorithm"]
        if not isinstance(algorithm, str) or algorithm not in ALGORITHMS:
            return False, "Invalid algorithm."

    if "heuristic" in arguments:
        heuristic = arguments["heuristic"]
        if not isinstance(heuristic, str) or not heuristic.strip():
            return False, "Heuristic must be a nonempty string."

    if "seed" in arguments:
        seed = arguments["seed"]
        if type(seed) is not int or seed < 0:
            return False, "Seed must be a nonnegative integer."

    if "max_steps" in arguments:
        max_steps = arguments["max_steps"]
        if type(max_steps) is not int or not 1 <= max_steps <= 500:
            return False, "max_steps must be between 1 and 500."

    if "terrain_code" in arguments:
        terrain_code = arguments["terrain_code"]
        if type(terrain_code) is not int or terrain_code not in range(4):
            return False, "terrain_code must be an integer from 0 to 3."

    if "carrying_fragile" in arguments:
        if type(arguments["carrying_fragile"]) is not bool:
            return False, "carrying_fragile must be true or false."

    if "current_health" in arguments:
        health = arguments["current_health"]
        if type(health) is not int or health < 0:
            return False, "current_health must be a nonnegative integer."

    return True, None


def dispatch_request(user_request, max_tool_calls=5):
    """Send a natural-language request to Qwen3 and execute validated tools."""

    if not isinstance(user_request, str) or not user_request.strip():
        return {
            "success": False,
            "error": "Please provide a nonempty delivery request.",
        }

    if type(max_tool_calls) is not int or not 1 <= max_tool_calls <= 10:
        return {
            "success": False,
            "error": "max_tool_calls must be an integer from 1 to 10.",
        }

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_request.strip()},
    ]

    tool_log = []
    total_calls = 0

    try:
        while total_calls < max_tool_calls:

            response = ollama.chat(
    		model=MODEL,
    		messages=messages,
    		tools=TOOLS,
    		think=False,
    		options={
        		"temperature": 0,
        		"num_predict": 512,
    			},
		)

            assistant_message = response.message
            messages.append(assistant_message)

            requested_calls = assistant_message.tool_calls or []

            if not requested_calls:
                return {
                    "success": True,
                    "response": assistant_message.content,
                    "tool_calls": total_calls,
                    "tool_log": tool_log,
                }

            for call in requested_calls:

                if total_calls >= max_tool_calls:
                    break

                name = call.function.name
                arguments = call.function.arguments

                log_entry = {
                    "tool": name,
                    "arguments": arguments,
                }

                valid, validation_error = validate_tool_arguments(
                    name, arguments
                )

                if not valid:
                    result = {
                        "success": False,
                        "error": validation_error,
                    }
                    log_entry["valid"] = False
                    log_entry["validation_error"] = validation_error

                else:
                    try:
                        result = TOOL_FUNCTIONS[name](**arguments)
                        log_entry["valid"] = True

                    except (TypeError, ValueError) as exc:
                        result = {
                            "success": False,
                            "error": str(exc),
                        }
                        log_entry["valid"] = False
                        log_entry["validation_error"] = str(exc)

                log_entry["result"] = result
                tool_log.append(log_entry)
                total_calls += 1

                messages.append({
                    "role": "tool",
                    "name": name,
                    "content": json.dumps(result, default=str),
                })

        return {
            "success": False,
            "error": "Maximum tool-call limit reached.",
            "tool_calls": total_calls,
            "tool_log": tool_log,
        }

    except Exception as exc:
        return {
            "success": False,
            "error": (
                f"LLM dispatcher error: "
                f"{type(exc).__name__}: {exc}"
            ),
            "tool_calls": total_calls,
            "tool_log": tool_log,
        }
