"""20 natural-language evaluation cases for the local LLM dispatcher."""

EVALUATION_CASES = [
    # Level 1: Basic tool identification
    {
        "id": 1,
        "difficulty": "basic",
        "prompt": "Plan a delivery route using A-star and the custom heuristic.",
        "expected_tool": "plan_route_tool",
    },
    {
        "id": 2,
        "difficulty": "basic",
        "prompt": "Check whether normal movement is safe on terrain code 2 when carrying a fragile parcel with health 3.",
        "expected_tool": "fragile_parcel_tool",
    },
    {
        "id": 3,
        "difficulty": "basic",
        "prompt": "Run a delivery simulation using A-star with seed 42 and a maximum of 180 steps.",
        "expected_tool": "simulate_tool",
    },
    {
        "id": 4,
        "difficulty": "basic",
        "prompt": "Use BFS to plan a delivery route.",
        "expected_tool": "plan_route_tool",
    },
    {
        "id": 5,
        "difficulty": "basic",
        "prompt": "I am carrying a fragile parcel with health 3. Terrain code 1 is ahead. Should I move carefully?",
        "expected_tool": "fragile_parcel_tool",
    },

    # Level 2: Explicit parameters and constraints
    {
        "id": 6,
        "difficulty": "intermediate",
        "prompt": "Plan my delivery route using UCS.",
        "expected_tool": "plan_route_tool",
    },
    {
        "id": 7,
        "difficulty": "intermediate",
        "prompt": "Run a simulation with IDS using seed 7 and a limit of 100 steps.",
        "expected_tool": "simulate_tool",
    },
    {
        "id": 8,
        "difficulty": "intermediate",
        "prompt": "Check terrain code 3 for a fragile parcel. I am carrying it and its health is 2.",
        "expected_tool": "fragile_parcel_tool",
    },
    {
        "id": 9,
        "difficulty": "intermediate",
        "prompt": "Find a delivery route using Greedy search and the custom heuristic.",
        "expected_tool": "plan_route_tool",
    },
    {
        "id": 10,
        "difficulty": "intermediate",
        "prompt": "Simulate a delivery episode using A-star, seed 15, and 120 maximum steps.",
        "expected_tool": "simulate_tool",
    },

    # Level 3: More specific requests
    {
        "id": 11,
        "difficulty": "advanced",
        "prompt": "Use weighted A-star to plan the delivery route with a weight of 1.7.",
        "expected_tool": "plan_route_tool",
    },
    {
        "id": 12,
        "difficulty": "advanced",
        "prompt": "The fragile parcel has health 1 and I am carrying it onto terrain code 2. Check the movement safety.",
        "expected_tool": "fragile_parcel_tool",
    },
    {
        "id": 13,
        "difficulty": "advanced",
        "prompt": "Run a delivery simulation with UCS, seed 21, and maximum 150 steps.",
        "expected_tool": "simulate_tool",
    },
    {
        "id": 14,
        "difficulty": "advanced",
        "prompt": "Plan the route using A-star with the custom heuristic.",
        "expected_tool": "plan_route_tool",
    },
    {
        "id": 15,
        "difficulty": "advanced",
        "prompt": "I have a fragile parcel with health 2. Check whether careful movement is necessary on terrain code 0.",
        "expected_tool": "fragile_parcel_tool",
    },

    # Level 4: Complex natural-language requests
    {
        "id": 16,
        "difficulty": "complex",
        "prompt": "Execute a complete delivery simulation using A-star, seed 42, and a maximum of 180 steps. Report the outcome.",
        "expected_tool": "simulate_tool",
    },
    {
        "id": 17,
        "difficulty": "complex",
        "prompt": "Determine the route using IDS and report whether the planner found a valid solution.",
        "expected_tool": "plan_route_tool",
    },
    {
        "id": 18,
        "difficulty": "complex",
        "prompt": "I am carrying the fragile parcel and have health 3. The next terrain is code 3. Determine the recommended movement mode and its additional cost.",
        "expected_tool": "fragile_parcel_tool",
    },
    {
        "id": 19,
        "difficulty": "complex",
        "prompt": "Run the delivery simulator using Greedy search, seed 30, and a maximum of 200 steps. Summarize the result and movement cost.",
        "expected_tool": "simulate_tool",
    },
    {
        "id": 20,
        "difficulty": "complex",
        "prompt": "Plan a complete delivery route using A-star and the custom heuristic. Report planning success and total route cost.",
        "expected_tool": "plan_route_tool",
    },
]
