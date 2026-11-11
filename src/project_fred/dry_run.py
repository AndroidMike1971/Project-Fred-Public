"""Human-readable dry-run output for Project Fred production planning."""

from project_fred.parser import parse_upt
from project_fred.production_plan import (
    ProductionPlanError,
    build_production_plan,
)


def run_dry_run(text: str) -> str:
    """Parse Source Data and return a human-readable production plan."""

    locations = parse_upt(text)

    try:
        plan = build_production_plan(locations)
    except ProductionPlanError as exc:
        lines = [
            "PROJECT FRED DRY RUN",
            "",
            "STATUS: STOP",
            "",
            "Production blockers:",
        ]

        for issue in exc.issues:
            lines.append(f"- {issue}")

        return "\n".join(lines)

    lines = [
        "PROJECT FRED DRY RUN",
        "",
    ]

    current_location = None

    for item in plan.items:
        if item.location_number != current_location:
            current_location = item.location_number
            location = locations[current_location - 1]

            if len(lines) > 2:
                lines.append("")

            lines.extend(
                [
                    f"Location {current_location}: {location.customer}",
                    f"Route: {item.route_name}",
                    "",
                ]
            )

        lines.append(f"Assembly #{item.assembly_number}")
        lines.append(f"Result: {item.result}")

        if item.buffer is not None:
            lines.append(f"Buffer: {item.buffer} psi")

        lines.append(f"Output: {item.filename}")
        lines.append("")

    lines.append("STATUS: READY FOR PRODUCTION")

    return "\n".join(lines)
