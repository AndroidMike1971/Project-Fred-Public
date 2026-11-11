# Project Fred

This repository is the public source-code edition of Project Fred: Python software for parsing backflow inspection source data, validating supplied measurements, planning report batches, and producing PDF reports.

## Architecture and capabilities

The `src/project_fred` package separates data models and parsers, address handling, routing, validation, filename and production planning, municipality adapters, PDF renderers, and batch execution. `fred_dry_run.py` provides command-line planning without generating inspection reports.

Supported code paths include Generic, Central Arkansas Water (CAW), Conway Corp, and a separate Texarkana Water Utilities (TWU) workflow. Tests exercise supported pass, fail, and TWU unable-to-test cases, differential-pressure zero flooring, reading boundaries, source preservation, PDF flattening, and batch release protections. Support is limited to the cases implemented and tested; unsupported combinations should stop processing.

## Install

Use Python 3.10 or newer. This edition was verified using Python 3.14.6; other Python versions have not been verified.

From this directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The pinned direct dependencies are pypdf and ReportLab. The test runner is Python's standard-library unittest. Installation requires access to the packages and their transitive dependencies.

## Run tests

```powershell
$env:PYTHONPATH = "src"
python -B -m unittest discover -s tests -v
```

The tests use fictional identities and identifiers. Renderer tests create temporary blank PDFs rather than distributing municipal forms. `tests/fixtures/twu_unused_assembly.txt` is newly authored synthetic text covering unused assembly blocks, choice prompts, and the no-repairs default. It replaces a private test's external official-PDF dependency. These tests do not verify extraction from, or alignment with, an actual official form.

## Synthetic sample data

Every populated customer, technician, contact, and equipment identifier in the test fixtures is fictional. `examples/synthetic_input.txt` is a fictional input for the dry-run launcher:

```powershell
python -B fred_dry_run.py examples/synthetic_input.txt
```

Do not use the example as a real inspection record. Keep actual customer data, credentials, technician configuration, and generated reports outside distributed source.

## Known limitations and operational use

No official municipal PDF templates are included. Real rendering requires a compatible, separately authorized blank template supplied by the caller. Unit tests on generated blank pages cannot establish acceptance by a municipality or visual accuracy against a particular official form revision.

The software processes supplied observations and measurements. It does not make autonomous inspector judgments, perform a physical inspection, or authorize a report. Software test success is distinct from real-world inspection approval, professional judgment, and acceptance of a submitted report. A qualified person must review inputs, supported behavior, rendered output, and operational suitability.

There is no packaging configuration or installed console command yet; use the source path and launcher shown above. The 312-test suite passed using Python 3.14.6 and the pinned dependencies, with no skipped tests. This does not establish compatibility with other Python versions or real municipal forms.

## Copyright and usage

Copyright (c) 2026 Mike. All rights reserved in original Project Fred material owned by Mike.

This source is intended to be publicly viewable. It is not offered under an open-source license, and no general permission to reuse, copy, modify, redistribute, sublicense, or commercially exploit Project Fred material is granted. Obtain Mike's written permission for uses beyond rights provided by applicable law or the hosting platform's terms. Setup and test instructions describe the owner's verification workflow; they do not grant a general reuse license.

If hosted publicly on GitHub, viewing and forking through GitHub remain subject to [GitHub's Terms of Service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service#5-license-grant-to-other-users). This notice does not restrict those platform rights. See also [GitHub's licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository).

This notice does not claim ownership of third-party materials or establish permission to redistribute form-derived material. Third-party rights and dependency licenses remain separate. No municipal endorsement or approval is claimed.

## Edition scope

This source-code edition contains Python modules, regression tests, and synthetic examples. Original municipal PDF forms, customer records, private configuration, and internal review evidence are not included. This repository does not claim production deployment, municipal endorsement, or approval of any real-world inspection or submitted report.
