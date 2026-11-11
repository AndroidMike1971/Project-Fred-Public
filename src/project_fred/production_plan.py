"""Dry-run production planning for Project Fred."""

from dataclasses import dataclass, field
from decimal import Decimal

from project_fred.batch_validation import validate_batch
from project_fred.filenames import FilenameError, build_report_filenames
from project_fred.models import Location
from project_fred.routing import RoutingError, route_location
from project_fred.validation import validate_assembly_for_form


@dataclass(frozen=True)
class ProductionItem:
    """One report that Project Fred intends to generate."""

    location_number: int
    assembly_number: int
    route_code: str
    route_name: str
    result: str
    filename: str
    buffer: Decimal | None = None
    rpza_branch_state: str | None = None
    rpza_branch_reason: str | None = None


@dataclass
class ProductionPlan:
    """Complete dry-run plan for one submitted inspection template."""

    items: list[ProductionItem] = field(default_factory=list)


class ProductionPlanError(ValueError):
    """Raised when a safe production plan cannot be created."""

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("\n".join(issues))


def build_production_plan(locations: list[Location]) -> ProductionPlan:
    """Build a report-production plan without creating any files."""

    batch = validate_batch(locations)

    if not batch.ready:
        raise ProductionPlanError(
            [str(issue) for issue in batch.issues]
        )

    plan = ProductionPlan()

    for location_number, location in enumerate(locations, start=1):
        try:
            route = route_location(location)
            filenames = build_report_filenames(location)
        except (RoutingError, FilenameError) as exc:
            raise ProductionPlanError(
                [f"Location {location_number}: {exc}"]
            ) from exc

        for assembly_number, (assembly, filename) in enumerate(
            zip(location.assemblies, filenames),
            start=1,
        ):
            validation = validate_assembly_for_form(
                assembly,
                location.form,
            )

            if not validation.ready:
                raise ProductionPlanError(
                    [
                        f"Location {location_number}, "
                        f"Assembly #{assembly_number}: "
                        + "; ".join(validation.blockers)
                    ]
                )

            plan.items.append(
                ProductionItem(
                    location_number=location_number,
                    assembly_number=assembly_number,
                    route_code=route.code,
                    route_name=route.name,
                    result=validation.result,
                    filename=filename,
                    buffer=validation.buffer,
                    rpza_branch_state=validation.rpza_branch_state,
                    rpza_branch_reason=validation.rpza_branch_reason,
                )
            )

    return plan
