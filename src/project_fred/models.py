"""Core data models for Project Fred production data."""

from dataclasses import dataclass, field


@dataclass
class Assembly:
    """One backflow assembly from technician Source Data."""

    service_type: str = ""
    assembly_type: str = ""
    make: str = ""
    model: str = ""
    size: str = ""
    serial_number: str = ""
    location: str = ""
    height: str = ""
    freeze_protection: str = ""

    cv1: str = ""
    rv: str = ""
    cv2: str = ""
    remarks: str = ""


@dataclass
class Location:
    """One inspection location containing one or more assemblies."""

    customer: str = ""
    address: str = ""
    business_type: str = ""
    form: str = ""
    date: str = ""
    time: str = ""

    assemblies: list[Assembly] = field(default_factory=list)
