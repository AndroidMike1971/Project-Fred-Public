"""Standalone TWU production execution for Project Fred."""

from pathlib import Path, PureWindowsPath
import os
import shutil
import tempfile

from project_fred.filenames import (
    FilenameError,
    build_report_filenames,
)
from project_fred.models import Assembly, Location
from project_fred.twu_adapter import (
    TwuAdapterError,
    adapt_twu,
)
from project_fred.twu_parser import (
    TwuParseError,
    parse_twu,
)
from project_fred.twu_pdf import (
    TwuPdfError,
    get_twu_outcome,
    render_twu_report,
    validate_twu_performance,
)


class TwuProductionExecutionError(ValueError):
    """Raised when a TWU production job cannot be completed safely."""

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("\n".join(issues))


class TwuProductionResult:
    """One successfully generated TWU report."""

    def __init__(
        self,
        assembly_number: int,
        filename: str,
        output_path: Path,
    ):
        self.assembly_number = assembly_number
        self.filename = filename
        self.output_path = output_path


def _service_type_from_serves(value: str) -> str:
    """
    Translate explicit TWU Assembly Serves text into the adopted
    DOM/FIRE/IRR filename service category.

    This is intentionally conservative. Unknown/free-form values STOP.
    """

    normalized = value.strip().upper()

    mapping = {
        "DOMESTIC": "D",
        "FIRE": "F",
        "IRRIGATION": "I",
    }

    try:
        return mapping[normalized]
    except KeyError as exc:
        raise TwuProductionExecutionError(
            [
                "TWU Assembly Serves must be exactly DOMESTIC, FIRE, "
                f"or IRRIGATION for filename generation; received {value!r}."
            ]
        ) from exc


def _build_twu_filenames(source) -> list[str]:
    """
    Reuse the adopted Project Fred filename generator without creating
    a second filename standard for TWU.
    """

    if not source.test_date.strip():
        raise TwuProductionExecutionError(
            [
                "TWU common Test Date is required for completed-report "
                "filename generation."
            ]
        )

    _validate_twu_filename_component(source.customer_name.strip())
    filename_location = Location()
    filename_location.customer = source.customer_name.strip()
    filename_location.date = source.test_date.strip()

    for source_assembly in source.assemblies:
        assembly = Assembly()
        assembly.service_type = _service_type_from_serves(
            source_assembly.assembly_serves
        )
        filename_location.assemblies.append(assembly)

    try:
        return build_report_filenames(filename_location)
    except FilenameError as exc:
        raise TwuProductionExecutionError([str(exc)]) from exc


def _validate_twu_filename_component(value: str) -> None:
    """Reject path syntax locally to TWU; never sanitize customer data."""
    if (not value or value in {".", ".."}
            or PureWindowsPath(value).drive
            or any(c in '<>:"/\\|?*' or ord(c) < 32 for c in value)):
        raise TwuProductionExecutionError([
            f"Unsafe TWU report filename component: {value!r}"
        ])


def _contained_path(directory: Path, filename: str) -> Path:
    _validate_twu_filename_component(filename)
    path = directory / filename
    if path.resolve().parent != directory.resolve():
        raise TwuProductionExecutionError([
            f"TWU report path escapes authorized directory: {path}"
        ])
    return path


def execute_twu_production(
    source_text: str,
    blank_path: str | Path,
    output_dir: str | Path,
) -> list[TwuProductionResult]:
    """
    Execute one complete standalone TWU Source Data job.

    Pipeline:
        Official Template text
        -> parse_twu()
        -> adapt_twu()
        -> filename/preflight
        -> temporary staging
        -> render_twu_report()
        -> final release

    TWU remains separate from the UPT G/C/CC dispatcher.
    """

    blank_path = Path(blank_path)
    output_dir = Path(output_dir)

    issues: list[str] = []

    # --------------------------------------------------
    # Parse and adapt before touching final output
    # --------------------------------------------------

    try:
        source = parse_twu(source_text)
    except TwuParseError as exc:
        raise TwuProductionExecutionError([str(exc)]) from exc

    try:
        reports = adapt_twu(source)
    except TwuAdapterError as exc:
        raise TwuProductionExecutionError([str(exc)]) from exc

    if len(reports) != len(source.assemblies):
        raise TwuProductionExecutionError(
            [
                "TWU internal consistency error: parsed assembly count "
                "does not match adapted report count."
            ]
        )

    # --------------------------------------------------
    # Whole-job preflight
    # --------------------------------------------------

    if not blank_path.exists():
        issues.append(
            f"TWU Blank Master was not found: {blank_path}"
        )

    try:
        filenames = _build_twu_filenames(source)
    except TwuProductionExecutionError as exc:
        issues.extend(exc.issues)
        filenames = []

    if filenames and len(filenames) != len(reports):
        issues.append(
            "TWU filename count does not match report count."
        )

    destination_paths: set[Path] = set()
    prepared = []

    if filenames:
        for index, (report, filename) in enumerate(
            zip(reports, filenames),
            start=1,
        ):
            try:
                outcome = get_twu_outcome(report)
                if outcome == "UATT":
                    validate_twu_performance(report)
            except TwuPdfError as exc:
                issues.append(f"TWU Assembly #{index}: {exc}")
                continue
            if outcome == "FAIL":
                try:
                    failure_case = validate_twu_performance(report)
                except TwuPdfError as exc:
                    issues.append(f"TWU Assembly #{index}: {exc}")
                    continue
                if failure_case not in {
                    "RPBA_PRESSURE_DIFFERENCE_FAIL",
                    "RPBA_CV1_CV2_FAIL", "DCVA_CV1_CV2_FAIL", "DCVA_CV1_FAIL", "DCVA_CV2_FAIL", "RPBA_CV2_FAIL", "RPBA_CV1_TERMINATION_FAIL",
                    "RPBA_DNO_CV2_PASS", "RPBA_DNO_CV2_FAIL", "RPBA_NUMERIC_RV_FAIL", "RPBA_NUMERIC_RV_CV2_FAIL",
                }:
                    issues.append(
                        f"TWU Assembly #{index}: unsupported FAIL case."
                    )
                    continue

            destination = _contained_path(output_dir, filename)

            if destination in destination_paths:
                issues.append(
                    f"Duplicate output filename in TWU job: {filename}"
                )
                continue

            destination_paths.add(destination)

            if destination.exists():
                issues.append(
                    "Output file already exists and will not be overwritten: "
                    f"{destination}"
                )
                continue

            prepared.append(
                (
                    index,
                    report,
                    filename,
                    destination,
                )
            )

    if issues:
        raise TwuProductionExecutionError(issues)

    # --------------------------------------------------
    # Render all reports into staging first
    # --------------------------------------------------

    output_dir.mkdir(parents=True, exist_ok=True)

    results: list[TwuProductionResult] = []
    published = []

    try:
        with tempfile.TemporaryDirectory(
            prefix="project_fred_twu_"
        ) as temp_dir:

            staging_dir = Path(temp_dir)
            staged_files = []

            for (
                assembly_number,
                report,
                filename,
                destination,
            ) in prepared:

                staged_path = _contained_path(staging_dir, filename)
                _contained_path(output_dir, filename)

                try:
                    render_twu_report(
                        blank_path=blank_path,
                        output_path=staged_path,
                        data=report,
                    )
                except TwuPdfError as exc:
                    raise TwuProductionExecutionError(
                        [
                            f"TWU Assembly #{assembly_number}: {exc}"
                        ]
                    ) from exc

                staged_files.append(
                    (
                        assembly_number,
                        filename,
                        staged_path,
                        destination,
                    )
                )

            # No final report is released unless every TWU report rendered.
            for (
                assembly_number,
                filename,
                staged_path,
                destination,
            ) in staged_files:
                _contained_path(output_dir, filename)
                # Exclusive creation protects even against post-preflight collisions.
                # Record ownership before copying so partial copies also roll back.
                with staged_path.open("rb") as src, destination.open("xb") as dst:
                    identity = os.fstat(dst.fileno())
                    published.append((destination, identity))
                    shutil.copyfileobj(src, dst)

                results.append(
                    TwuProductionResult(
                        assembly_number=assembly_number,
                        filename=filename,
                        output_path=destination,
                    )
                )

    except Exception as exc:
        failures = (list(exc.issues) if isinstance(exc, TwuProductionExecutionError)
                    else [f"TWU production execution failed: {exc}"])
        for path, identity in reversed(published):
            try:
                current = path.lstat()
                if not os.path.samestat(current, identity):
                    raise OSError("file identity changed; retained to protect customer data")
                path.unlink()
            except FileNotFoundError:
                pass
            except Exception as rollback_exc:
                failures.append(f"TWU rollback failed; remaining file: {path}: {rollback_exc}")
        raise TwuProductionExecutionError(failures) from exc

    return results
