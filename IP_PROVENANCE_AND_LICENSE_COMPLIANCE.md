# SuspensionLab PRO — Intellectual Property Provenance & Open-Source License Compliance Statement

**Document Classification:** Enterprise Legal & Technical Due Diligence Artifact  
**Repository:** `omarmomen1/quarter-car-dashboard` / SuspensionLab PRO  
**Audit Scope:** Full Application Stack (Backend, Native C++ Solvers, Frontend, Telemetry Engine, Container Infrastructure)  
**Effective Date:** September 17, 2026  
**Status:** **CLEAN — NO COPYLEFT OR RESTRICTIVE LICENSING CONTAMINATION**

---

## 1. Executive Summary & Legal Representations

SuspensionLab PRO has undergone an automated and manual intellectual property (IP) cleanliness audit to ensure full commercial usability, protect enterprise customers, and satisfy institutional M&A / venture investment technical due diligence.

### Key Audit Findings:
1. **Zero GPL/AGPL Contamination:** Neither the runtime backend nor the production frontend contains copyleft licenses (GPLv2, GPLv3, AGPLv3, or SSPL) that would trigger reciprocal source code disclosure obligations.
2. **Native C++ & Linear Algebra Commercial Eligibility:** The high-performance multibody kinematics engine ([`src/kinematics_cpp`](file:///d:/project/src/kinematics_cpp)) links against **Eigen 3.4.0** under the **Mozilla Public License 2.0 (MPL-2.0)** and **pybind11** under the **BSD-3-Clause** license. Both explicitly permit static and dynamic compilation into proprietary commercial software without disclosing proprietary source code.
3. **Frontend Stack 100% Permissive:** Next.js 14, React 18, Tailwind CSS, Three.js, Plotly.js, and Lucide are 100% licensed under permissive licenses (MIT, Apache-2.0, BSD-3, ISC).
4. **Cleanroom Mathematical Authorship:** All computational physics engines (2-DOF quarter car, 7-DOF full car state-space, spatial kinematic constraint solvers, and Pacejka '89/'93 tire models) were formulated and implemented from first principles and open academic literature, with zero proprietary third-party code ingestion.

---

## 2. Dependency License Audit & Software Bill of Materials (SBOM)

An exhaustive CycloneDX Software Bill of Materials scan (`cyclonedx_sbom.json`) was evaluated across all 158 declared Python dependencies and transitive sub-packages.

### 2.1 License Category Distribution (Backend & Tooling)

| License Category | Component Count | Permissibility for Commercial SaaS / On-Prem | Notable Packages |
|---|:---:|:---:|---|
| **MIT** | 61 | **Unrestricted Commercial Use** | `fastapi`, `uvicorn`, `pydantic`, `jose`, `sqlalchemy`, `scikit-learn` |
| **Apache-2.0** | 44 | **Unrestricted Commercial Use** | `cryptography`, `defusedxml`, `numpy`, `opentelemetry-*`, `scipy` |
| **BSD (2-Clause & 3-Clause)** | 44 | **Unrestricted Commercial Use** | `click`, `redis`, `jinja2`, `pandas`, `pybind11`, `alembic` |
| **Mozilla Public License (MPL-2.0)** | 4 | **Weak Copyleft (File-Level Only — Permitted)** | `certifi`, `urllib3` |
| **Python Software Foundation (PSF-2.0)** | 1 | **Unrestricted Commercial Use** | `typing_extensions` |
| **ISC / Unlicense / Other Permissive** | 4 | **Unrestricted Commercial Use** | Various low-level utility wrappers |
| **Strong Copyleft (GPL / AGPL)** | **0** | **None present in codebase** | *None* |

### 2.2 Transitive Dependency Clarification (`chardet`)
* The SBOM catalog reflects a single declared `LGPLv2+` entry for `chardet 5.2.0`.
* **Provenance Verification:** `chardet` was introduced into the virtual environment exclusively as a transitive dependency of the developer audit utility `cyclonedx-bom` (`pip show chardet` $\rightarrow$ `Required-by: cyclonedx-bom`).
* **Runtime Isolation:** `chardet` is **not** present in production requirements ([`requirements.txt`](file:///d:/project/requirements.txt), [`requirements-backend.txt`](file:///d:/project/requirements-backend.txt)) and is not imported by any service or worker in `src/suspensionlab`.
* Runtime HTTP charset normalization uses `charset-normalizer` (MIT licensed).

---

## 3. C++ Multibody Engine & Eigen 3.4.0 Commercial Compliance

The native kinematics extension [`kinematics_core`](file:///d:/project/src/kinematics_cpp) uses the header-only **Eigen 3.4.0** linear algebra library for Matrix QR decomposition, Newton-Raphson Jacobian inversions, and rigid link kinematics.

### 3.1 Mozilla Public License 2.0 (MPL-2.0) Compatibility Analysis
Since version 3.1.1, the Eigen library is officially licensed under **MPL-2.0**.

* **Section 3.3 ("Larger Works"):** MPL-2.0 explicitly permits combining MPL-licensed files with proprietary, closed-source files into a single executable or shared binary (`kinematics_core.pyd` / `.so`).
* **File-Level Copyleft Scope:** The copyleft requirement of MPL-2.0 applies **only** to the modified source files of Eigen itself. Because SuspensionLab PRO includes unmodified Eigen headers and implements its own kinematic topologies in proprietary `.cpp` files ([`solver.cpp`](file:///d:/project/src/kinematics_cpp/src/solver.cpp), [`topologies_double_wishbone.cpp`](file:///d:/project/src/kinematics_cpp/src/topologies_double_wishbone.cpp), [`topologies_macpherson.cpp`](file:///d:/project/src/kinematics_cpp/src/topologies_macpherson.cpp)), the proprietary source code remains 100% proprietary.
* **Official Eigen Licensing Position:**
  > *"Can I use Eigen in proprietary/closed-source software? Yes. Eigen is licensed under the MPL2. The MPL2 allows you to use Eigen in proprietary software, both as source code and in binary form, without having to make your own source code open source."* — Eigen Project Licensing FAQ.
* **Exclusion of Non-Free Eigen Modules:** SuspensionLab PRO includes exclusively the core dense linear algebra modules (`<Eigen/Dense>`, `<Eigen/QR>`). It does **not** enable or link any LGPL/GPL optional third-party solvers (e.g. non-free Cholesky, SuperLU, or FFTW wrappers).

### 3.2 pybind11 Licensing
The C++/Python binding bridge ([`pybind_module.cpp`](file:///d:/project/src/kinematics_cpp/bindings/pybind_module.cpp)) uses **pybind11**, licensed under the **BSD-3-Clause** license. This is a permissive license allowing unrestricted binary and source commercial distribution.

---

## 4. Frontend Ecosystem Audit

The web application user interface ([`frontend/package.json`](file:///d:/project/frontend/package.json)) was audited for license compatibility across production and build tooling dependencies:

| Package | Version | Declared License | Commercial SaaS Permissibility |
|---|:---:|:---:|:---:|
| `next` | 14.2.5 | MIT | Permitted |
| `react` / `react-dom` | 18.3.1 | MIT | Permitted |
| `three` | 0.184.0 | MIT | Permitted |
| `@react-three/fiber` / `drei` | 8.16.0 / 9.105.0 | MIT | Permitted |
| `plotly.js` / `react-plotly.js` | 3.6.0 / 2.6.0 | MIT | Permitted |
| `lucide-react` | 1.17.0 | ISC | Permitted |
| `framer-motion` | 12.40.0 | MIT | Permitted |
| `cmdk` | 1.1.1 | MIT | Permitted |
| `html2canvas` / `jspdf` | 1.4.1 / 4.2.1 | MIT | Permitted |
| `jose` | 6.2.3 | MIT | Permitted |
| `@vercel/og` | 0.11.1 | Apache-2.0 | Permitted |
| `tailwindcss` | 4.x | MIT | Permitted |
| `typescript` / `vitest` | 5.x / 4.x | Apache-2.0 / MIT | Permitted (Dev Only) |

**Result:** 100% of frontend runtime dependencies utilize permissive MIT, Apache-2.0, or ISC licenses.

---

## 5. Cleanroom Development & Original Authorship Certification

SuspensionLab PRO certifies that its core intellectual property was developed in-house without the incorporation of proprietary trade secrets or source code derived from commercial suspension modeling competitors:

1. **Independent Analytical Formulations:**
   * **Quarter-Car 2-DOF ODE Solver:** Derived from standard vehicle dynamics formulations (Gillespie, *Fundamentals of Vehicle Dynamics*; Milliken & Milliken, *Race Car Vehicle Dynamics*).
   * **Full-Car 7-DOF State-Space Formulation:** Formulated as coupled linear differential equations (heave, pitch, roll, and four corner unsprung displacements) using first-principles Newtonian mechanics.
   * **Multibody Kinematics Solver:** Implements a pure geometric spatial vector constraint solver using Newton-Raphson continuation algorithms developed independently.
   * **Pacejka Magic Formula:** Formulated using the published 1989/1993 PAC89/PAC93 academic formulations ($y(x) = D \sin(C \arctan(B x - E(B x - \arctan(B x)))))$.
2. **No Proprietary Exporters or Binaries Ingested:**
   * Exporters to MSC Adams (`export_adams`) and MATLAB/Simulink (`export_simulink`) generate plain text initialization scripts based on documented public file formats, with no MSC or MathWorks proprietary headers or DLLs included.
3. **No Restrictive Open-Source Ingestion:**
   * No code from GPL/AGPL vehicle simulators (such as OpenDS, TORCS, or GPL-licensed CarMaker extensions) was used, referenced, or ported.

---

## 6. M&A Due Diligence & Warranty Alignment

This document serves as technical and legal representation for enterprise procurement teams, corporate counsel, and acquisition diligence auditors:

* **Title and Ownership:** The author and operating entity hold unencumbered title and ownership of all custom software, algorithms, documentation, test suites, and database models in the SuspensionLab PRO repository.
* **No Open-Source Contamination of Core IP:** No open-source license used in the project requires the disclosure, publication, or royalty-free licensing of the proprietary application source code.
* **Clean Release Pipeline:** Build and deployment packaging scripts ([`create_audit_zip.py`](file:///d:/project/create_audit_zip.py)) maintain strict exclusions for proprietary runtime credentials, database files, and internal developer tooling.

---

---

## 7. Third-Party Measured Datasets and Share-Alike Obligations

**Added:** December 7, 2026.

One third-party dataset is used to check the physics against a real car. Its licence is compatible with a paid product, and the data itself is never redistributed with the product. This section records the dataset, the licence, and the obligations this repository keeps.

### 7.1 The dataset

| Field | Value |
|---|---|
| Dataset | "Vehicle Dynamics Dataset for Highly Dynamic Automated Driving" |
| Authors | Mori, Aggarwal, Broadbent, Kobayashi, Gerdes (Stanford University, Dynamic Design Lab) |
| Vehicle and venue | Autonomous VW Golf VII GTI, Thunderhill Raceway Park West (Willows, CA, USA) |
| DOI / PURL | 10.25740/hh613qz0317, https://purl.stanford.edu/hh613qz0317 |
| Licence | Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0), https://creativecommons.org/licenses/by-sa/4.0/ |
| Local path (git-ignored) | `data/external/stanford_vw_golf_thunderhill_2023_11.csv`; the fetch script's default directory is `data/validation/stanford_thunderhill/` |
| Fetch procedure | `scripts/validation/fetch_stanford_thunderhill.py` (prints the licence, refuses to run without `--accept-cc-by-sa`, records SHA-256 on first download) |
| Attribution strings | `scripts/validation/labels.py`: `SCOPE_LABEL`, `SOURCE_LABEL`, `SHARE_ALIKE_NOTE` |
| Dataset notes | `docs/phase3_dataset_manifest.md` |

### 7.2 What it is used for

- The validation harness under `scripts/validation/` and the measured-data checks in `tests/`.
- The setup-engineering workflow (`src/suspensionlab/backend/services/phase3l_setup_engineering_service.py`), which runs its benchmark case on this dataset; the API refuses to run while the file is not installed on the server.
- Its scope is method validation on a road car. It does not validate the GT3 preset, and it is not evidence for tyres, aero, kinematics or dampers.

### 7.3 Licence obligations, and how they are met

1. **Attribution.** Every surface that shows numbers computed from the data credits the dataset and its authors. The setup-engineering results page (`/setup-engineering`, Pro-gated) renders the scope and source labels verbatim, from `frontend/components/studio/DatasetAttribution.tsx`, whose constants `tests/test_dataset_attribution_parity.py` checks against `scripts/validation/labels.py`. The CLI harness prints the same strings.
2. **Share-alike.** Verbatim: "CC BY-SA 4.0 share-alike: anything derived from this data and shared must carry the same licence and credit the authors. Do not copy the data, or files derived from it, into this repository."
3. **No redistribution.** `data/` is git-ignored, so the CSV and anything derived from it stay out of the repository, out of release artifacts, and out of what is served to customers. The fetch script refuses a destination inside tracked code and refuses non-HTTPS URLs.
4. **No relicensing.** Nothing derived from the data is presented as proprietary; the application's own code stays under its own licence.

### 7.4 Limits of the claim

The licence covers the data, not a validation result. Numbers computed from it are described with the scope label the harness prints: method validation on a road car, not GT3 validation, and not validation of every model in the application. Where no measured data exists, the surface says simulation rather than validated.

## 8. Vendored Measured Tyre Data (KIT, CC BY-NC-SA 4.0)

**Added:** December 10, 2026.

A second third-party dataset is vendored into the repository itself. Unlike the dataset
in section 7, this one is redistributed here, which its licence permits as long as the
terms travel with it. It is non-commercial, so it is kept out of everything shipped.

### 8.1 The dataset

| Field | Value |
|---|---|
| Dataset | "Tire's force transmission characteristic on dry asphalt measured at the inner drum test bench of KIT" |
| Authors | Philipp Bühler, Meng Zhang; project lead Martin Gießler (Karlsruhe Institute of Technology, Institute of Vehicle System Technology, Chair of Vehicle Science) |
| Publication date | 2025-04-15 |
| DOI / record | 10.35097/p0rr2jc5wmf0drf8, https://www.radar-service.eu/radar/en/dataset/p0rr2jc5wmf0drf8 |
| Licence | Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0), https://creativecommons.org/licenses/by-nc-sa/4.0/ |
| Contents | 60 TYDEX 1.3 ASCII files (28 in the H axis system, 32 in W) plus the bench deck; 1,763,253 bytes as published |
| Local path (tracked) | `datasets/kit_inner_drum_2025/`, with `LICENCE`, `ATTRIBUTION`, `README.md`, `checksums.sha256` |
| Reader | `scripts/validation/tydex.py`, covered by `tests/test_kit_tydex_dataset.py` |
| Tyre | an anonymised 205/55 R17 91H summer tyre, 641 mm overall diameter, rolling radius 0.3117 m |

The archive ships no licence file. `datasets/kit_inner_drum_2025/LICENCE` was written
from the RADAR record and the canonical Creative Commons legal code, and says so.

### 8.2 What it is used for

Checking a tyre model's force and moment output against measured characteristic curves:
lateral force against slip angle, longitudinal force against slip ratio, and aligning
moment, at three loads and three camber settings. It is the first measured tyre data
this repository may keep, and it is the only dataset here that measures the tyre
contact patch directly.

It is not a vehicle dataset. Nothing in it checks a lap time, a suspension, or a
full-car model.

### 8.3 Licence obligations, and how they are met

1. **Attribution.** `ATTRIBUTION` carries the credit line, the DOI and the exact
   description the anonymisation allows. `README.md` repeats it. No make or model is
   named anywhere, because the data does not name one.
2. **Non-commercial.** The data is not product data. `pyproject.toml` packages only
   `suspensionlab*` from `src/`, and the Dockerfiles copy `pyproject.toml`,
   `requirements-lock.txt`, `src/`, `alembic/` and named scripts, so no build step
   picks up `datasets/`. No runtime code path reads it.
3. **Share-alike.** Any table, fit or coefficient set derived from this data and
   published elsewhere must carry CC BY-NC-SA 4.0 and the credit line. `README.md`
   states this next to the tolerance the data supports, so it is read before a
   derivative is made.
4. **Byte fidelity.** `checksums.sha256` records every vendored file, and
   `tests/test_kit_tydex_dataset.py` recomputes them. `datasets/kit_inner_drum_2025/.gitattributes`
   marks the tree `-text` so git does not rewrite the files' CRLF line endings, which
   would silently change the bytes we claim to have copied.

### 8.4 Limits of the claim

The data is processed characteristic curves. It carries no raw time series and no tyre
temperature channel, so it says nothing about transients, thermal behaviour or
relaxation length. Its own repeat runs differ by up to 4.3 percent of peak lateral force
and 17.4 Nm of aligning moment, so a check tighter than that measures the dataset's
noise. A model fitted to these curves and then compared against the same curves proves
nothing; a useful check has to hold out a load or a camber setting.

*Verified by SuspensionLab Technical Architecture & Governance Team.*  
*SHA-256 Verified Artifact Repository.*
