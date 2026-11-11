"""Production execution for Project Fred report generation."""

from dataclasses import dataclass
from pathlib import Path
import shutil
import tempfile

from project_fred.caw_adapter import (
    CawAdapterError,
    CawReportOptions,
    CawTechnicianConfig,
    build_caw_report_data,
)
from project_fred.caw_pdf import (
    CawPdfError,
    select_caw_failure_case,
    render_caw_report,
)
from project_fred.conway_adapter import (
    ConwayAdapterError,
    ConwayReportOptions,
    ConwayTechnicianConfig,
    build_conway_report_data,
)
from project_fred.conway_pdf import (
    ConwayPdfError,
    select_conway_failure_case,
    render_conway_report,
)
from project_fred.generic_adapter import (
    GenericAdapterError,
    GenericReportOptions,
    TechnicianGaugeConfig,
    build_generic_report_data,
)
from project_fred.generic_pdf import (
    GenericPdfError,
    render_generic_report,
)
from project_fred.models import Location
from project_fred.production_plan import (
    ProductionPlanError,
    build_production_plan,
)
from project_fred.validation import (
    RPZA_BRANCH_NOT_APPLICABLE,
    RPZA_BRANCH_REASON_CV1_FAILED,
)


def _is_approved_caw_cv1_failure(item, assembly) -> bool:
    return (
        item.route_code == "C"
        and item.result == "FAIL"
        and (
            (
                item.rpza_branch_state == RPZA_BRANCH_NOT_APPLICABLE
                and item.rpza_branch_reason == RPZA_BRANCH_REASON_CV1_FAILED
            )
            or select_caw_failure_case(
                assembly.assembly_type, assembly.cv1, assembly.cv2, assembly.rv,
            ) is not None
        )
    )


def _is_approved_conway_failure(item, assembly) -> bool:
    return (
        item.route_code == "CC"
        and item.result == "FAIL"
        and select_conway_failure_case(
            assembly.assembly_type, assembly.cv1, assembly.cv2, assembly.rv,
            item.rpza_branch_state, item.rpza_branch_reason,
        ) is not None
    )


class ProductionExecutionError(ValueError):
    """Raised when a production batch cannot be completed safely."""

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("\n".join(issues))


@dataclass(frozen=True)
class ProductionResult:
    """One successfully generated production report."""

    location_number: int
    assembly_number: int
    filename: str
    output_path: Path


def execute_generic_production(
    locations: list[Location],
    blank_path: str | Path,
    output_dir: str | Path,
    config: TechnicianGaugeConfig,
    options: dict[
        tuple[int, int],
        GenericReportOptions,
    ] | None = None,
) -> list[ProductionResult]:
    """Generate a complete Generic production batch."""

    blank_path = Path(blank_path)
    output_dir = Path(output_dir)

    if options is None:
        options = {}

    try:
        plan = build_production_plan(locations)
    except ProductionPlanError as exc:
        raise ProductionExecutionError(exc.issues) from exc

    issues: list[str] = []
    prepared = []
    destination_paths: set[Path] = set()

    for item in plan.items:
        location = locations[item.location_number - 1]
        assembly = location.assemblies[item.assembly_number - 1]

        if item.route_code != "G":
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: "
                f"production route {item.route_code!r} is not "
                "supported by the Generic executor."
            )
            continue

        report_options = options.get(
            (
                item.location_number,
                item.assembly_number,
            ),
            GenericReportOptions(),
        )

        try:
            report_data = build_generic_report_data(
                location,
                assembly,
                config,
                report_options,
                result=item.result,
            )
        except GenericAdapterError as exc:
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: {exc}"
            )
            continue

        destination = output_dir / item.filename

        if destination in destination_paths:
            issues.append(
                f"Duplicate output filename in batch: "
                f"{item.filename}"
            )
            continue

        destination_paths.add(destination)

        if destination.exists():
            issues.append(
                f"Output file already exists and will not "
                f"be overwritten: {destination}"
            )
            continue

        prepared.append(
            (
                item,
                report_data,
                destination,
            )
        )

    if issues:
        raise ProductionExecutionError(issues)

    output_dir.mkdir(parents=True, exist_ok=True)

    results: list[ProductionResult] = []

    try:
        with tempfile.TemporaryDirectory(
            prefix="project_fred_"
        ) as temp_dir:

            staging_dir = Path(temp_dir)
            staged_files = []

            for item, report_data, destination in prepared:
                staged_path = staging_dir / item.filename

                try:
                    render_generic_report(
                        blank_path=blank_path,
                        output_path=staged_path,
                        data=report_data,
                    )
                except GenericPdfError as exc:
                    raise ProductionExecutionError(
                        [
                            f"Location {item.location_number}, "
                            f"Assembly #{item.assembly_number}: "
                            f"{exc}"
                        ]
                    ) from exc

                staged_files.append(
                    (
                        item,
                        staged_path,
                        destination,
                    )
                )

            for item, staged_path, destination in staged_files:
                shutil.move(
                    str(staged_path),
                    str(destination),
                )

                results.append(
                    ProductionResult(
                        location_number=item.location_number,
                        assembly_number=item.assembly_number,
                        filename=item.filename,
                        output_path=destination,
                    )
                )

    except ProductionExecutionError:
        raise

    except Exception as exc:
        raise ProductionExecutionError(
            [f"Production execution failed: {exc}"]
        ) from exc

    return results


def execute_caw_production(
    locations: list[Location],
    blank_path: str | Path,
    output_dir: str | Path,
    config: CawTechnicianConfig,
    options: dict[
        tuple[int, int],
        CawReportOptions,
    ] | None = None,
) -> list[ProductionResult]:
    """Generate a complete Central Arkansas Water production batch."""

    blank_path = Path(blank_path)
    output_dir = Path(output_dir)

    if options is None:
        options = {}

    try:
        plan = build_production_plan(locations)
    except ProductionPlanError as exc:
        raise ProductionExecutionError(exc.issues) from exc

    issues: list[str] = []
    prepared = []
    destination_paths: set[Path] = set()

    for item in plan.items:
        location = locations[item.location_number - 1]
        assembly = location.assemblies[item.assembly_number - 1]

        if item.route_code != "C":
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: "
                f"production route {item.route_code!r} is not "
                "supported by the CAW executor."
            )
            continue

        if item.result != "PASS" and not _is_approved_caw_cv1_failure(item, assembly):
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: "
                "CAW FAIL rendering is not yet mapped "
                "and approved."
            )
            continue

        report_options = options.get(
            (
                item.location_number,
                item.assembly_number,
            ),
            CawReportOptions(),
        )

        try:
            report_data = build_caw_report_data(
                location,
                assembly,
                config,
                report_options,
                result=item.result,
                rpza_branch_state=item.rpza_branch_state,
                rpza_branch_reason=item.rpza_branch_reason,
            )
        except CawAdapterError as exc:
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: {exc}"
            )
            continue

        destination = output_dir / item.filename

        if destination in destination_paths:
            issues.append(
                f"Duplicate output filename in batch: "
                f"{item.filename}"
            )
            continue

        destination_paths.add(destination)

        if destination.exists():
            issues.append(
                f"Output file already exists and will not "
                f"be overwritten: {destination}"
            )
            continue

        prepared.append(
            (
                item,
                report_data,
                destination,
            )
        )

    if issues:
        raise ProductionExecutionError(issues)

    output_dir.mkdir(parents=True, exist_ok=True)

    results: list[ProductionResult] = []

    try:
        with tempfile.TemporaryDirectory(
            prefix="project_fred_"
        ) as temp_dir:

            staging_dir = Path(temp_dir)
            staged_files = []

            for item, report_data, destination in prepared:
                staged_path = staging_dir / item.filename

                try:
                    render_caw_report(
                        blank_path=blank_path,
                        output_path=staged_path,
                        data=report_data,
                    )
                except CawPdfError as exc:
                    raise ProductionExecutionError(
                        [
                            f"Location {item.location_number}, "
                            f"Assembly #{item.assembly_number}: "
                            f"{exc}"
                        ]
                    ) from exc

                staged_files.append(
                    (
                        item,
                        staged_path,
                        destination,
                    )
                )

            for item, staged_path, destination in staged_files:
                shutil.move(
                    str(staged_path),
                    str(destination),
                )

                results.append(
                    ProductionResult(
                        location_number=item.location_number,
                        assembly_number=item.assembly_number,
                        filename=item.filename,
                        output_path=destination,
                    )
                )

    except ProductionExecutionError:
        raise

    except Exception as exc:
        raise ProductionExecutionError(
            [f"Production execution failed: {exc}"]
        ) from exc

    return results


def execute_conway_production(
    locations: list[Location],
    blank_path: str | Path,
    output_dir: str | Path,
    config: ConwayTechnicianConfig,
    options: dict[
        tuple[int, int],
        ConwayReportOptions,
    ] | None = None,
) -> list[ProductionResult]:
    """Generate a complete Conway Corp production batch."""

    blank_path = Path(blank_path)
    output_dir = Path(output_dir)

    if options is None:
        options = {}

    try:
        plan = build_production_plan(locations)
    except ProductionPlanError as exc:
        raise ProductionExecutionError(exc.issues) from exc

    issues: list[str] = []
    prepared = []
    destination_paths: set[Path] = set()

    for item in plan.items:
        location = locations[item.location_number - 1]
        assembly = location.assemblies[item.assembly_number - 1]

        if item.route_code != "CC":
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: "
                f"production route {item.route_code!r} is not "
                "supported by the Conway executor."
            )
            continue

        if item.result != "PASS" and not _is_approved_conway_failure(item, assembly):
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: "
                "Conway FAIL rendering is not yet mapped "
                "and approved."
            )
            continue

        report_options = options.get(
            (
                item.location_number,
                item.assembly_number,
            ),
            ConwayReportOptions(),
        )

        try:
            report_data = build_conway_report_data(
                location,
                assembly,
                config,
                report_options,
                result=item.result,
                rpza_branch_state=item.rpza_branch_state,
                rpza_branch_reason=item.rpza_branch_reason,
            )
        except ConwayAdapterError as exc:
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: {exc}"
            )
            continue

        destination = output_dir / item.filename

        if destination in destination_paths:
            issues.append(
                f"Duplicate output filename in batch: "
                f"{item.filename}"
            )
            continue

        destination_paths.add(destination)

        if destination.exists():
            issues.append(
                f"Output file already exists and will not "
                f"be overwritten: {destination}"
            )
            continue

        prepared.append(
            (
                item,
                report_data,
                destination,
            )
        )

    if issues:
        raise ProductionExecutionError(issues)

    output_dir.mkdir(parents=True, exist_ok=True)

    results: list[ProductionResult] = []

    try:
        with tempfile.TemporaryDirectory(
            prefix="project_fred_"
        ) as temp_dir:

            staging_dir = Path(temp_dir)
            staged_files = []

            for item, report_data, destination in prepared:
                staged_path = staging_dir / item.filename

                try:
                    render_conway_report(
                        blank_path=blank_path,
                        output_path=staged_path,
                        data=report_data,
                    )
                except ConwayPdfError as exc:
                    raise ProductionExecutionError(
                        [
                            f"Location {item.location_number}, "
                            f"Assembly #{item.assembly_number}: "
                            f"{exc}"
                        ]
                    ) from exc

                staged_files.append(
                    (
                        item,
                        staged_path,
                        destination,
                    )
                )

            for item, staged_path, destination in staged_files:
                shutil.move(
                    str(staged_path),
                    str(destination),
                )

                results.append(
                    ProductionResult(
                        location_number=item.location_number,
                        assembly_number=item.assembly_number,
                        filename=item.filename,
                        output_path=destination,
                    )
                )

    except ProductionExecutionError:
        raise

    except Exception as exc:
        raise ProductionExecutionError(
            [f"Production execution failed: {exc}"]
        ) from exc

    return results


def execute_production(
    locations: list[Location],
    output_dir: str | Path,
    *,
    generic_blank_path: str | Path | None = None,
    generic_config: TechnicianGaugeConfig | None = None,
    caw_blank_path: str | Path | None = None,
    caw_config: CawTechnicianConfig | None = None,
    conway_blank_path: str | Path | None = None,
    conway_config: ConwayTechnicianConfig | None = None,
    generic_options: dict[
        tuple[int, int],
        GenericReportOptions,
    ] | None = None,
    caw_options: dict[
        tuple[int, int],
        CawReportOptions,
    ] | None = None,
    conway_options: dict[
        tuple[int, int],
        ConwayReportOptions,
    ] | None = None,
) -> list[ProductionResult]:
    """
    Generate one mixed Project Fred production batch.

    Supported routes:
        G  -> Generic
        C  -> Central Arkansas Water
        CC -> Conway Corp

    The entire batch renders in temporary staging before any
    completed report is released to the output directory.
    """

    output_dir = Path(output_dir)

    if generic_options is None:
        generic_options = {}

    if caw_options is None:
        caw_options = {}

    if conway_options is None:
        conway_options = {}

    generic_blank = (
        Path(generic_blank_path)
        if generic_blank_path is not None
        else None
    )

    caw_blank = (
        Path(caw_blank_path)
        if caw_blank_path is not None
        else None
    )

    conway_blank = (
        Path(conway_blank_path)
        if conway_blank_path is not None
        else None
    )

    try:
        plan = build_production_plan(locations)
    except ProductionPlanError as exc:
        raise ProductionExecutionError(exc.issues) from exc

    issues: list[str] = []
    prepared = []
    destination_paths: set[Path] = set()

    # --------------------------------------------------
    # Whole-batch preflight
    # --------------------------------------------------

    for item in plan.items:
        location = locations[item.location_number - 1]
        assembly = location.assemblies[item.assembly_number - 1]

        if item.result != "PASS":
            fail_is_supported = (
                item.route_code == "G"
                or _is_approved_caw_cv1_failure(item, assembly)
                or _is_approved_conway_failure(item, assembly)
            )

            if not fail_is_supported:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: "
                    f"{item.route_name} FAIL rendering is not yet "
                    "mapped and approved."
                )
                continue

        if item.route_code == "G":

            if generic_blank is None:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: "
                    "Generic Blank Master was not supplied."
                )
                continue

            if generic_config is None:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: "
                    "Generic technician/gauge configuration "
                    "was not supplied."
                )
                continue

            report_options = generic_options.get(
                (
                    item.location_number,
                    item.assembly_number,
                ),
                GenericReportOptions(),
            )

            try:
                report_data = build_generic_report_data(
                    location,
                    assembly,
                    generic_config,
                    report_options,
                    result=item.result,
                )
            except GenericAdapterError as exc:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: {exc}"
                )
                continue

            route = "G"
            blank = generic_blank

        elif item.route_code == "C":

            if caw_blank is None:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: "
                    "CAW Blank Master was not supplied."
                )
                continue

            if caw_config is None:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: "
                    "CAW technician/gauge configuration "
                    "was not supplied."
                )
                continue

            report_options = caw_options.get(
                (
                    item.location_number,
                    item.assembly_number,
                ),
                CawReportOptions(),
            )

            try:
                report_data = build_caw_report_data(
                    location,
                    assembly,
                    caw_config,
                    report_options,
                    result=item.result,
                    rpza_branch_state=item.rpza_branch_state,
                    rpza_branch_reason=item.rpza_branch_reason,
                )
            except CawAdapterError as exc:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: {exc}"
                )
                continue

            route = "C"
            blank = caw_blank

        elif item.route_code == "CC":

            if conway_blank is None:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: "
                    "Conway Blank Master was not supplied."
                )
                continue

            if conway_config is None:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: "
                    "Conway technician/gauge configuration "
                    "was not supplied."
                )
                continue

            report_options = conway_options.get(
                (
                    item.location_number,
                    item.assembly_number,
                ),
                ConwayReportOptions(),
            )

            try:
                report_data = build_conway_report_data(
                    location,
                    assembly,
                    conway_config,
                    report_options,
                    result=item.result,
                    rpza_branch_state=item.rpza_branch_state,
                    rpza_branch_reason=item.rpza_branch_reason,
                )
            except ConwayAdapterError as exc:
                issues.append(
                    f"Location {item.location_number}, "
                    f"Assembly #{item.assembly_number}: {exc}"
                )
                continue

            route = "CC"
            blank = conway_blank

        else:
            issues.append(
                f"Location {item.location_number}, "
                f"Assembly #{item.assembly_number}: "
                f"unsupported production route "
                f"{item.route_code!r}."
            )
            continue

        destination = output_dir / item.filename

        if destination in destination_paths:
            issues.append(
                f"Duplicate output filename in batch: "
                f"{item.filename}"
            )
            continue

        destination_paths.add(destination)

        if destination.exists():
            issues.append(
                f"Output file already exists and will not "
                f"be overwritten: {destination}"
            )
            continue

        prepared.append(
            (
                item,
                route,
                blank,
                report_data,
                destination,
            )
        )

    if issues:
        raise ProductionExecutionError(issues)

    # --------------------------------------------------
    # Render every municipality into staging
    # --------------------------------------------------

    output_dir.mkdir(parents=True, exist_ok=True)

    results: list[ProductionResult] = []

    try:
        with tempfile.TemporaryDirectory(
            prefix="project_fred_"
        ) as temp_dir:

            staging_dir = Path(temp_dir)
            staged_files = []

            for (
                item,
                route,
                blank,
                report_data,
                destination,
            ) in prepared:

                staged_path = staging_dir / item.filename

                try:
                    if route == "G":
                        render_generic_report(
                            blank_path=blank,
                            output_path=staged_path,
                            data=report_data,
                        )

                    elif route == "C":
                        render_caw_report(
                            blank_path=blank,
                            output_path=staged_path,
                            data=report_data,
                        )

                    elif route == "CC":
                        render_conway_report(
                            blank_path=blank,
                            output_path=staged_path,
                            data=report_data,
                        )

                except (
                    GenericPdfError,
                    CawPdfError,
                    ConwayPdfError,
                ) as exc:
                    raise ProductionExecutionError(
                        [
                            f"Location {item.location_number}, "
                            f"Assembly #{item.assembly_number}: "
                            f"{exc}"
                        ]
                    ) from exc

                staged_files.append(
                    (
                        item,
                        staged_path,
                        destination,
                    )
                )

            # Nothing reaches final output until every
            # report in every municipality has rendered.
            for item, staged_path, destination in staged_files:
                shutil.move(
                    str(staged_path),
                    str(destination),
                )

                results.append(
                    ProductionResult(
                        location_number=item.location_number,
                        assembly_number=item.assembly_number,
                        filename=item.filename,
                        output_path=destination,
                    )
                )

    except ProductionExecutionError:
        raise

    except Exception as exc:
        raise ProductionExecutionError(
            [f"Production execution failed: {exc}"]
        ) from exc

    return results
