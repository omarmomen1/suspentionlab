# SuspensionLab PRO API Reference

## Overview

Welcome to the SuspensionLab PRO API. Our API allows motorsport engineers and developers to programmatically interface with our quarter-car kinematics and dynamics solver. 

- **Base URL:** `https://api.suspensionlab.pro`
- **Authentication:** Provide your API key via the `X-API-Key` HTTP header. Example: `X-API-Key: sl_live_xxxxxxxx`
- **Error Format:** All API errors are returned as JSON in the following standard format:
  ```json
  {
    "error": "error_code",
    "message": "Human-readable description.",
    "request_id": "req_123456789"
  }
  ```

---

## Rate Limits
Rate limits are strictly enforced dynamically per route using sliding windows.
- **POST `/optimize`**: 10 requests / minute
- **POST `/simulate`**: 30 requests / minute

Hitting a rate limit will immediately result in an HTTP 429 response. 

## Monthly simulation quota (HTTP 402)

Every endpoint that runs a solver spends one run from the account's monthly simulation allowance.
The cap is per calendar month (UTC) and per plan:

| Plan | Runs per month |
| --- | --- |
| Free | 50 |
| Pro | 500 |
| Enterprise / Team Pass | 5000 |

When the allowance is spent the call is refused with **HTTP 402** before the request body is read,
and nothing is charged for the refusal. The body names the count, the cap, the plan and the month:

```json
{
  "detail": "Monthly simulation quota reached (500/500 on the PRO plan for 2026-12). Upgrade your plan or buy simulation credits to continue."
}
```

**A 402 is not retryable.** It is a permanent answer for the rest of the month: the same request will
be refused identically until the plan is upgraded, simulation credits are bought, or the month rolls
over at 00:00 UTC on the first. Retrying it cannot succeed and will only spend your rate limit, so a
client should surface the message to its operator and stop rather than back off and try again.

A **429** is the opposite: it is transient. It means either the per-route rate limit or the account's
inline concurrency cap (another run from the same account is still in flight). It is safe to retry
once that run finishes. A 402 and a 429 both name what happened in the body, and the two must not be
handled by the same branch - one is terminal for the month, the other is a wait.

Endpoints that run a solver and therefore spend a run: `POST /simulate`, `POST /simulate/half-car`,
`POST /simulate/full-car`, `POST /lap-sim/simulate`, `POST /lapsim/run`, `POST /simulate/active`,
`POST /api/v2/apexsim/simulate`, `POST /api/v2/apexsim/compare` and
`POST /api/v2/apexsim/sensitivity`. Parsing and alignment endpoints
(`POST /api/v2/apexsim/tire/parse`, `POST /api/v2/apexsim/telemetry/diagnose`) run no solver and
spend nothing.

## Endpoints

### Health Check
`GET /health`
Returns the operational status of the backend API.
- **Auth Required:** No
- **Response Format:** `{"status": "alive", "timestamp": 1720000000.0}`
- **Example cURL:**
  ```bash
  curl -X GET https://api.suspensionlab.pro/health
  ```

### Current User
`GET /me`
Returns details and subscription tier for the authenticated API key. Tiers dictate concurrency limits: FREE (1 job), PRO (4 jobs), MAX (16 jobs).
- **Auth Required:** Yes
- **Response Format:** `{"user_id": "usr_...", "tier": "PRO"}`
- **Example cURL:**
  ```bash
  curl -X GET https://api.suspensionlab.pro/me \
    -H "X-API-Key: YOUR_API_KEY"
  ```

### Complete Onboarding
`PATCH /users/me/onboarding`
Marks the current user's onboarding tutorial flow as complete.
- **Auth Required:** Yes
- **Response Format:** HTTP 200 OK
- **Example cURL:**
  ```bash
  curl -X PATCH https://api.suspensionlab.pro/users/me/onboarding \
    -H "X-API-Key: YOUR_API_KEY"
  ```

### Run Simulation
`POST /simulate`
Executes an immediate RK45 solver run over a specific bump profile.
- **Auth Required:** Yes
- **Request Body:** JSON matching `SimulateRequest` parameters.
- **Response Format:** `QuarterCarResultSchema` object containing telemetrics and RMS values.
- **Example cURL:**
  ```bash
  curl -X POST https://api.suspensionlab.pro/simulate \
    -H "X-API-Key: YOUR_API_KEY" \
    -H "Content-Type: application/json" \
    -d '{"m_s": 450, "m_u": 45, "k_s": 35000, "c_s": 2500}'
  ```

### Start Optimizer
`POST /optimize`
Submits a constrained numerical optimization job (SciPy COBYLA / L-BFGS-B) to find the optimal spring and damper parameters for the provided mass and road constraints. Subject to tier concurrency limits.
- **Auth Required:** Yes (Rate limited)
- **Request Body:** JSON matching `OptimizeRequest` constraints.
- **Response Format:** `{"job_id": "job_123..."}`
- **Example cURL:**
  ```bash
  curl -X POST https://api.suspensionlab.pro/optimize \
    -H "X-API-Key: YOUR_API_KEY" \
    -H "Content-Type: application/json" \
    -d '{"target": "comfort"}'
  ```

### Get Active Job
`GET /optimize/active`
Returns the user's currently running optimization job.
- **Auth Required:** Yes
- **Response Format:** Job schema or HTTP 404 if no job is actively running.
- **Example cURL:**
  ```bash
  curl -X GET https://api.suspensionlab.pro/optimize/active \
    -H "X-API-Key: YOUR_API_KEY"
  ```

### Get Job Status
`GET /optimize/{id}/status`
Polls the Redis cache for the current state and progression of a specific optimization job.
- **Auth Required:** Yes
- **Response Format:** `{"status": "RUNNING", "progress": 45.5}`
- **Example cURL:**
  ```bash
  curl -X GET https://api.suspensionlab.pro/optimize/job_1234/status \
    -H "X-API-Key: YOUR_API_KEY"
  ```

### Get Job History
`GET /optimize/history`
Returns a list of all historical optimization jobs run by the user.
- **Auth Required:** Yes
- **Response Format:** Array of completed optimization Job schemas.
- **Example cURL:**
  ```bash
  curl -X GET https://api.suspensionlab.pro/optimize/history \
    -H "X-API-Key: YOUR_API_KEY"
  ```

### Initiate Checkout
`POST /billing/checkout`
Initiates a Stripe Checkout session to upgrade the user's tier.
- **Auth Required:** Yes
- **Request Body:** `{"plan": "PRO"}` or `{"plan": "MAX"}`
- **Response Format:** `{"checkout_url": "https://checkout.stripe.com/..."}`
- **Example cURL:**
  ```bash
  curl -X POST https://api.suspensionlab.pro/billing/checkout \
    -H "X-API-Key: YOUR_API_KEY" \
    -H "Content-Type: application/json" \
    -d '{"plan": "PRO"}'
  ```

### Billing Webhook
`POST /billing/webhook`
Receives asynchronous updates from Stripe regarding subscription lifecycle events.
- **Auth Required:** No (Uses `Stripe-Signature` validation instead).
- **Example cURL:** (Usually invoked directly by Stripe)
  ```bash
  curl -X POST https://api.suspensionlab.pro/billing/webhook \
    -H "Stripe-Signature: t=123,v1=abc" \
    -H "Content-Type: application/json" \
    -d '{"id": "evt_..."}'
  ```

---

## Error Codes

The API utilizes standard HTTP status codes combined with descriptive JSON payloads:

- **400 Bad Request:** The request was malformed or missing required parameters.
- **401 Unauthorized:** Invalid, missing, or revoked API key.
- **403 Forbidden:** The authenticated user lacks permission to access this resource or perform this action.
- **404 Not Found:** The requested resource (e.g., job ID) does not exist.
- **422 Unprocessable Entity:** Validation error (e.g., invalid JSON schema or type mismatch).
- **429 Too Many Requests:** You have exceeded the route's rate limit.
- **503 Service Unavailable:** The API or its underlying datastores are temporarily offline.
