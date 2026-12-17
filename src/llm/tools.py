
"""Local LLM tools for the Autonomous Delivery OEL."""

from src.config import load_rules, make_problem, team_seed
from src.demo import prepare_demo_plan
from src.search import ALGORITHMS, plan_route
from src.simulator import simulate_episode


def plan_route_tool(algorithm="astar", heuristic="custom"):
    """Plan a fog-safe route using an existing search algorithm."""

    if algorithm not in ALGORITHMS:
        return {
            "success": False,
            "error": f"Invalid algorithm. Choose from: {', '.join(ALGORITHMS)}"
        }

    try:
        problem, rules, belief, limits = prepare_demo_plan()

        result = plan_route(
            belief,
            algorithm=algorithm,
            heuristic=heuristic,
            limits=limits,
            measure_memory=False
        )

        return {
            "success": result.status == "success",
            "result": result.to_dict(include_route=True)
        }

    except (ValueError, TypeError) as exc:
        return {"success": False, "error": str(exc)}



def simulate_tool(
    algorithm="astar",
    heuristic="custom",
    seed=None,
    max_steps=None
):
    """Run a delivery episode and distinguish execution from delivery success."""

    if algorithm not in ALGORITHMS:
        return {
            "tool_execution_success": False,
            "delivery_success": False,
            "error": f"Invalid algorithm. Choose from: {', '.join(ALGORITHMS)}"
        }

    if seed is not None and (type(seed) is not int or seed < 0):
        return {
            "tool_execution_success": False,
            "delivery_success": False,
            "error": "Seed must be a nonnegative integer."
        }

    if max_steps is not None and (
        type(max_steps) is not int or not 1 <= max_steps <= 500
    ):
        return {
            "tool_execution_success": False,
            "delivery_success": False,
            "error": "max_steps must be between 1 and 500."
        }

    try:
        rules = load_rules()
        problem = make_problem(rules=rules)

        if seed is None:
            seed = team_seed()

        episode = simulate_episode(
            problem,
            rules,
            seed,
            algorithm=algorithm,
            heuristic=heuristic,
            max_steps=max_steps,
            keep_trace=False
        )

        fields = (
            "status",
            "reason",
            "slips",
            "planning_calls",
            "blocked_moves",
            "movement_cost",
            "toll_used",
            "steps",
            "delivered_stops",
            "planning_statuses",
            "runtime_seconds"
        )

        summary = {
            key: episode[key]
            for key in fields
            if key in episode
        }

        # Delivery success means the episode reached its goal.
        delivery_success = episode.get("status") == "success"

        return {
            "tool_execution_success": True,
            "delivery_success": delivery_success,
            "seed": seed,
            "result": summary
        }

    except (ValueError, TypeError) as exc:
        return {
            "tool_execution_success": False,
            "delivery_success": False,
            "error": str(exc)
        }


def fragile_parcel_tool(terrain_code, carrying_fragile, current_health):
    """
    Check whether normal movement risks damaging the fragile parcel.
    Recommend careful movement when necessary.
    """

    if type(terrain_code) is not int or terrain_code not in range(4):
        return {
            "success": False,
            "error": "terrain_code must be an integer from 0 to 3."
        }

    if type(carrying_fragile) is not bool:
        return {
            "success": False,
            "error": "carrying_fragile must be true or false."
        }

    if type(current_health) is not int or current_health < 0:
        return {
            "success": False,
            "error": "current_health must be a nonnegative integer."
        }

    try:
        rules = load_rules()
        problem = make_problem(rules=rules)
        fragile = problem.fragile_rules

        if fragile is None:
            return {
                "success": False,
                "error": "Fragile-parcel rules are disabled."
            }

        if current_health > fragile.initial_health:
            return {
                "success": False,
                "error": "Current health exceeds the configured initial health."
            }

        if not carrying_fragile:
            return {
                "success": True,
                "recommendation": "normal",
                "reason": "The fragile parcel is not being carried."
            }

        if current_health == 0:
            return {
                "success": True,
                "recommendation": "no_movement",
                "reason": "The parcel is already broken."
            }

        is_rough = terrain_code in fragile.rough_terrain_codes

        if is_rough:
            normal_health = max(
                0,
                current_health - fragile.damage_per_entry
            )

            return {
                "success": True,
                "recommendation": "careful",
                "terrain_code": terrain_code,
                "normal_health_after_move": normal_health,
                "careful_health_after_move": current_health,
                "careful_extra_cost": fragile.careful_extra_cost,
                "reason": "Normal entry damages the fragile parcel."
            }

        return {
            "success": True,
            "recommendation": "normal",
            "terrain_code": terrain_code,
            "health_after_move": current_health,
            "reason": "This terrain does not damage the fragile parcel."
        }

    except (ValueError, TypeError) as exc:
        return {"success": False, "error": str(exc)}


# Function definitions exposed to the Ollama model.

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "plan_route_tool",
            "description": (
                "Plan a delivery route using an existing search algorithm. "
                "The planner uses the current fog-safe observation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "algorithm": {
                        "type": "string",
                        "enum": list(ALGORITHMS),
                        "description": "Search algorithm to use."
                    },
                    "heuristic": {
                        "type": "string",
                        "description": "Heuristic name. Default is custom."
                    }
                },
                "required": ["algorithm"],
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "simulate_tool",
            "description": (
                "Execute a complete delivery episode using the existing "
                "simulator, including uncertainty and replanning."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "algorithm": {
                        "type": "string",
                        "enum": list(ALGORITHMS)
                    },
                    "heuristic": {
                        "type": "string"
                    },
                    "seed": {
                        "type": "integer",
                        "description": "Optional nonnegative random seed."
                    },
                    "max_steps": {
                        "type": "integer",
                        "description": "Optional limit from 1 to 500."
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "fragile_parcel_tool",
            "description": (
                "Check fragile parcel safety before entering a terrain cell. "
                "Use this to decide between normal and careful movement."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "terrain_code": {
                        "type": "integer",
                        "description": "Terrain code from 0 to 3."
                    },
                    "carrying_fragile": {
                        "type": "boolean"
                    },
                    "current_health": {
                        "type": "integer",
                        "description": "Current fragile parcel health."
                    }
                },
                "required": [
                    "terrain_code",
                    "carrying_fragile",
                    "current_health"
                ]
            }
        }
    }
]
