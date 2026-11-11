"""Parser for the Project Fred TWU Official Template Source Data."""

from dataclasses import dataclass, field
import re


class TwuParseError(ValueError):
    """Raised when TWU Source Data cannot be parsed safely."""


@dataclass
class TwuAssemblySource:
    assembly_number: int = 0
    assembly_type: str = ""
    manufacturer: str = ""
    model_number: str = ""
    size: str = ""
    serial_number: str = ""
    assembly_location: str = ""
    assembly_serves: str = ""
    code_compliant: str = ""
    auxiliary_supply: str = ""
    initial_date: str = ""
    initial_time: str = ""
    first_check_reading: str = ""
    first_check_condition: str = ""
    second_check_reading: str = ""
    second_check_condition: str = ""
    relief_valve_reading: str = ""
    relief_valve_condition: str = ""
    air_inlet_reading: str = ""
    air_inlet_condition: str = ""
    check_valve_reading: str = ""
    check_valve_condition: str = ""
    repairs_made: str = ""
    after_repair_date: str = ""
    after_repair_time: str = ""
    after_repair_first_check: str = ""
    after_repair_second_check: str = ""
    after_repair_relief_valve: str = ""
    after_repair_air_inlet: str = ""
    after_repair_check_valve: str = ""
    remarks: str = ""
    test_result: str = ""

    def has_source_data(self) -> bool:
        values = vars(self).copy()
        values.pop("assembly_number", None)
        # The official template's no-repairs default is not assembly information.
        # Work on a copy so completed assemblies retain their supplied value.
        if self.repairs_made.strip().upper() == "NONE":
            values.pop("repairs_made", None)
        return any(str(value).strip() for value in values.values())


@dataclass
class TwuSourceData:
    municipality: str = ""
    customer_name: str = ""
    service_address_line1: str = ""
    service_address_line2: str = ""
    test_date: str = ""
    reason_for_test: str = ""
    gauge_use: str = ""
    gauge_make_model: str = ""
    gauge_serial_number: str = ""
    gauge_accuracy_date: str = ""
    assemblies: list[TwuAssemblySource] = field(default_factory=list)
    company_name: str = ""
    company_address_line1: str = ""
    company_address_line2: str = ""
    company_phone: str = ""
    licensed_tester: str = ""
    tester_license: str = ""


COMMON_FIELDS = {
    "customer / name of pws": "customer_name",
    "service address line 1": "service_address_line1",
    "service address line 2": "service_address_line2",
    "test date": "test_date",
    "reason for test": "reason_for_test",
    "gauge use": "gauge_use",
    "gauge make / model": "gauge_make_model",
    "gauge serial number": "gauge_serial_number",
    "gauge accuracy date": "gauge_accuracy_date",
}

ASSEMBLY_FIELDS = {
    "assembly type": "assembly_type",
    "manufacturer": "manufacturer",
    "model number": "model_number",
    "size": "size",
    "serial number": "serial_number",
    "assembly location": "assembly_location",
    "assembly serves": "assembly_serves",
    "installed according to manufacturer recommendations and local codes": "code_compliant",
    "installed on non-potable or auxiliary water supply": "auxiliary_supply",
    "test date": "initial_date",
    "test time": "initial_time",
    "first check reading": "first_check_reading",
    "first check condition": "first_check_condition",
    "second check reading": "second_check_reading",
    "second check condition": "second_check_condition",
    "relief valve reading": "relief_valve_reading",
    "relief valve condition": "relief_valve_condition",
    "air inlet reading": "air_inlet_reading",
    "air inlet condition": "air_inlet_condition",
    "check valve reading": "check_valve_reading",
    "check valve condition": "check_valve_condition",
    "repairs made and materials used": "repairs_made",
    "after-repair date": "after_repair_date",
    "after-repair time": "after_repair_time",
    "after-repair first check": "after_repair_first_check",
    "after-repair second check": "after_repair_second_check",
    "after-repair relief valve": "after_repair_relief_valve",
    "after-repair air inlet": "after_repair_air_inlet",
    "after-repair check valve": "after_repair_check_valve",
    "remarks": "remarks",
    "test result": "test_result",
}

TESTER_FIELDS = {
    "company name": "company_name",
    "company address line 1": "company_address_line1",
    "company address line 2": "company_address_line2",
    "company phone": "company_phone",
    "licensed tester": "licensed_tester",
    "tester license": "tester_license",
}

SECTION_HEADINGS = {
    "common information",
    "installation questions",
    "initial test",
    "repairs",
    "test after repair",
    "tester information",
}


def _clean_label(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _strip_choice_hint(value: str) -> str:
    value = value.strip()
    if " / " in value:
        return ""
    return value


def normalize_twu_outcome(value: str) -> str:
    """Normalize explicit outcome aliases without inferring a result."""
    outcome = value.strip().upper()
    return "UATT" if outcome in {"UATT", "UTT", "UNABLE TO TEST"} else outcome


def parse_twu(text: str) -> TwuSourceData:
    source = TwuSourceData()
    current_assembly: TwuAssemblySource | None = None
    in_tester_section = False
    supplied_remarks: dict[int, str] = {}
    assembly_values: dict[str, str] = {}

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if set(line) <= {"=", "-"}:
            continue

        normalized = _clean_label(line)

        if normalized == "texarkana backflow report data":
            continue

        if normalized in SECTION_HEADINGS:
            in_tester_section = normalized == "tester information"
            continue

        assembly_match = re.fullmatch(
            r"assembly\s+(\d+)",
            line,
            flags=re.IGNORECASE,
        )
        if assembly_match:
            current_assembly = TwuAssemblySource(
                assembly_number=int(assembly_match.group(1))
            )
            source.assemblies.append(current_assembly)
            assembly_values = {}
            in_tester_section = False
            continue

        if ":" not in line:
            continue

        label, value = line.split(":", 1)
        label = _clean_label(label)
        value = value.strip()

        if label == "municipality":
            source.municipality = value.upper()
            continue

        if in_tester_section and label in TESTER_FIELDS:
            setattr(source, TESTER_FIELDS[label], value)
            continue

        if current_assembly is not None and label in ASSEMBLY_FIELDS:
            attribute = ASSEMBLY_FIELDS[label]
            if attribute in {
                "assembly_type",
                "code_compliant",
                "auxiliary_supply",
                "first_check_condition",
                "second_check_condition",
                "relief_valve_condition",
                "air_inlet_condition",
                "check_valve_condition",
                "test_result",
            }:
                value = _strip_choice_hint(value)
            if attribute == "test_result":
                value = normalize_twu_outcome(value)
                previous = assembly_values.get(attribute, "")
                if previous and value and previous != value:
                    raise TwuParseError("TWU assembly contains conflicting Test Result values.")
                if value:
                    assembly_values[attribute] = value
            elif attribute == "remarks":
                # One space after ':' is template syntax; retain the supplied content.
                supplied = raw_line.split(":", 1)[1].removeprefix(" ")
                supplied_remarks[id(current_assembly)] = supplied
            if attribute != "test_result":
                # Compare source text, not numeric interpretations. Do not select
                # either value when repeated fields disagree, even with a blank.
                comparison = supplied if attribute == "remarks" else value
                if attribute in assembly_values and assembly_values[attribute] != comparison:
                    raise TwuParseError(
                        f"TWU Assembly {current_assembly.assembly_number} contains "
                        f"conflicting {label} values: "
                        f"{assembly_values[attribute]!r} and {comparison!r}."
                    )
                assembly_values[attribute] = comparison
            setattr(current_assembly, attribute, value)
            continue

        if current_assembly is not None and value and re.match(
            r"^(?:after[- ]repair|retest|bypass|first check|second check|relief valve|air inlet|check valve)\b",
            label,
        ):
            # Reject before empty-block filtering can discard the only supplied data.
            raise TwuParseError(
                f"TWU Assembly {current_assembly.assembly_number} contains "
                f"unsupported hydraulic or retest field: {label}."
            )

        if label in COMMON_FIELDS:
            attribute = COMMON_FIELDS[label]
            if attribute in {"reason_for_test", "gauge_use"}:
                value = _strip_choice_hint(value)
            setattr(source, attribute, value)
            continue

    source.assemblies = [
        assembly for assembly in source.assemblies
        if assembly.has_source_data()
    ]

    for assembly in source.assemblies:
        if assembly.test_result in {"FAIL", "UATT"}:
            assembly.remarks = supplied_remarks.get(id(assembly), assembly.remarks)

    if source.municipality != "TWU":
        raise TwuParseError(
            "TWU Source Data must contain the fixed routing field "
            "`Municipality: TWU`."
        )

    return source
