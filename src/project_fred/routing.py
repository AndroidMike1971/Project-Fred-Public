"""Production routing for Project Fred Universal Production Template data."""

from dataclasses import dataclass

from project_fred.models import Location


@dataclass(frozen=True)
class ProductionRoute:
    """Resolved production destination for one UPT location."""

    code: str
    name: str


class RoutingError(ValueError):
    """Raised when a location cannot be safely routed."""


ROUTES = {
    "C": ProductionRoute(
        code="C",
        name="Central Arkansas Water",
    ),
    "CC": ProductionRoute(
        code="CC",
        name="Conway Corp",
    ),
    "G": ProductionRoute(
        code="G",
        name="Generic",
    ),
}


def route_location(location: Location) -> ProductionRoute:
    """Resolve one validated UPT location to its production route."""

    form = location.form.strip().upper()

    if form == "TWU":
        raise RoutingError(
            "TWU uses a separate production process and must not be routed through the UPT."
        )

    try:
        return ROUTES[form]
    except KeyError as exc:
        raise RoutingError(
            f"Unsupported or uncertain routing value: {location.form!r}."
        ) from exc
