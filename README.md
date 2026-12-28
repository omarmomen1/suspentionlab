# 🏎️ SuspensionLab PRO

An enterprise-grade, professional vehicle dynamics platform. This tool simulates ride comfort, handling, kinematics, and NVH (Noise, Vibration, and Harshness) metrics using both time-domain and frequency-domain numerical methods.

## Free tools

No account, no sign-in, everything runs in your browser:

- [Telemetry check](https://suspensionlab-telemetry.pages.dev) — read a MoTeC, AiM or VBOX CSV and see the traces
- [Ride frequency calculator](https://suspensionlab-ride-frequency.suspension-lab.workers.dev/)
- [Motion ratio calculator](https://suspensionlab-motion-ratio.suspension-lab.workers.dev/)
- [Roll centre height calculator](https://suspensionlab-roll-centre.suspension-lab.workers.dev/)
- [Anti-roll bar rate calculator](https://suspensionlab-anti-roll-bar.suspension-lab.workers.dev/)
- [Corner weights calculator](https://suspensionlab-corner-weights.suspension-lab.workers.dev/)
- [Damper force at the wheel](https://suspensionlab-damper-force.suspension-lab.workers.dev/)
- [Spring rate calculator](https://suspensionlab-spring-rate.suspension-lab.workers.dev/)

## Engineering Features

* **Physics Engine:** Core dynamic models including 2-DOF Quarter Car, 4-DOF Half Car, and 7-DOF Full Car utilizing SciPy's `solve_ivp` (RK45) for time-domain integration. Friction-model limits (fixed 10 mm/s smoothing width, Stribeck peak): [docs/friction_model_limits.md](docs/friction_model_limits.md).
* **Kinematics & Handling:** Pacejka Magic Formula tire models with real-time 3D React Three Fiber visualizations.
* **NVH Analytics:** Structural transmissibility, ISO 2631-1:1997 $W_k$ vertical whole-body vibration weighting, and impedance matrix solvers.
* **Modern Stack:** React/Next.js frontend with an ultra-fast FastAPI backend and Neon Postgres persistence.

## Repository Structure

* `frontend/` — Next.js 15 App Router frontend featuring Plotly graphs and 3D telemetry.
* `src/suspensionlab/backend/` — FastAPI REST server and SQLAlchemy database models.
* `src/suspensionlab/physics/` — Core mathematical models, state-space formulation, and ODE solvers.

## Installation & Usage (Docker)

The fastest way to run SuspensionLab PRO is via Docker Compose:

```bash
docker-compose up --build
```

- **Frontend UI:** `http://localhost:3000`
- **Backend API Docs:** `http://localhost:8000/docs`

## Manual Development

To run locally without Docker:

**Terminal 1 (Backend):**
```bash
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements-backend.txt
set PYTHONPATH=src
uvicorn suspensionlab.backend.api.main:app --port 8000 --reload
```

**Terminal 2 (Frontend):**
```bash
cd frontend
npm install
npm run dev
```
