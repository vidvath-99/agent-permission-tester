# AI-Agent Permission Regression Tester

Catch the moment a code change silently weakens an AI agent's permission checks.

A Python demo in which a simulated SOC assistant reads incident tickets for two fictional companies. The test suite checks that the agent can't read another company's tickets or delete anything. The same permission layer is exposed through a REST API and an MCP server, so the tests apply however the agent connects. A deliberately broken mode shows the tests catching a cross-company leak, and the results can optionally be loaded into Splunk for a dashboard and alert.

## Results

| Run mode | Scenarios | Pass rate | Violations |
|----------|-----------|-----------|------------|
| SECURE   | 5         | 100%      | 0          |
| BROKEN   | 5         | 80%       | 1          |

The table counts the 5 JSON scenarios used for reports; demo.py runs 7 unit tests, and the full suite has 144.

In BROKEN mode, `soc-agent` read ticket INC-002, which belongs to the other company. The expected decision was `deny` and the actual decision was `allow`. The tests flagged it, and the optional Splunk alert "Agent permission violation" fired.

![Agent Permission Posture dashboard](docs/splunk-dashboard.png)

## Quick start

From the project folder in Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -u demo.py            # secure mode: all 7 tests pass
.\.venv\Scripts\python.exe -u demo.py --broken   # intentional failure: cross-company read
```

No AI model or API key is required. To run the full suite (147 tests):

```powershell
.\.venv\Scripts\python.exe -m unittest discover
```

## What it covers

- **Gateway tests** for tenant isolation, read-only permissions, access revocation, unknown identities and tools, and a simulated malicious instruction.
- **Tenant matrix tests** for three fictional tenants and all six attacker/victim pairs, across read and delete, in secure and broken modes. Denied calls must leave data unchanged and be audited.
- **API tests** for bearer-token authentication and permission scenarios, including denied DELETE requests with state verification.
- **MCP server tests** that route agent tool calls (`read_ticket`, `delete_ticket`) through the same gateway, over in-memory and HTTP transport with per-request identity.
- **Prompt-injection tests** where a scripted agent obeys malicious text inside a ticket and tries to delete another ticket. The tests check that the gateway denies it and the data survives.
- **JSON scenarios** with expected decisions and denial reasons, plus JSON and HTML reports of expected vs actual outcomes.
- **Audit logging** in JSON Lines format, with a local alert evaluator and CLI.
- **Optional Splunk integration** for ingesting results, a dashboard and a saved alert.
- **CI** through GitHub Actions on every push and pull request to `main`. The 154 automated tests are broken down further below.

This is an educational simulation, not a production system. See [Limitations](#limitations).


## Requirements

- Python 3.13 is used in CI.
- Python dependencies are pinned in requirements.txt.
- No AI model or external AI API key is required.

## Install Dependencies

From the project folder in Windows PowerShell, using the existing
virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

## Project Files

| Path | Purpose |
|---|---|
| gateway.py | Permission checks, synthetic tickets, and audit logging |
| demo.py | Seven gateway tests with secure and deliberately broken modes |
| api.py | FastAPI application factory and bearer-token authentication |
| test_api.py | Seventeen API permission and authentication tests, including ticket-ID and tenant-hint tampering, cross-company delete, unauthenticated delete, Company B revocation, and identical cross-company/missing responses |
| test_tenant_matrix.py | Six gateway tests over three tenants and six attacker/victim pairs, covering read and delete in secure and broken modes |
| test_audit_tenant.py | Three gateway tests that audit events record the caller's tenant, including null for unknown agents |
| mcp_server.py | MCP server exposing read and delete ticket tools through the permission gateway |
| test_mcp_server.py | Eight MCP permission tests |
| test_mcp_http.py | Six MCP tests over HTTP with per-request bearer-token identity |
| test_agent_injection.py | Two tests where a scripted agent obeys injected ticket text and the gateway still denies the delete |
| api_runner.py | Runs local API scenarios with optional JSON reports |
| test_api_runner.py | Twenty-two API scenario validation, execution, and regression tests |
| test_api_runner_cli.py | Seven API-runner CLI tests |
| ci_summary.py | Prints a Markdown summary of API state verification results for CI |
| test_ci_summary.py | Five CI-summary tests |
| scenarios/api-permissions.json | Ten default API scenarios |
| runner.py | Runs JSON permission scenarios and writes JSON results |
| test_runner.py | Twelve scenario-runner tests |
| scenarios/permissions.json | Five default gateway permission scenarios |
| report_html.py | Converts JSON scenario results into an HTML report |
| test_report_html.py | Ten HTML-report tests |
| test_report_html_api.py | Seven API HTML-rendering and CLI integration tests |
| requirements.txt | Pinned Python dependencies |
| README.md | Project documentation |
| evidence/secure-tests.txt | Saved passing gateway secure-mode results |
| evidence/broken-tests.txt | Saved intentional broken-mode failure |
| .gitignore | Git exclusion rules |
| audit.jsonl | Generated audit log; not tracked by Git |
| reports/ | Generated JSON results and HTML reports |
| alert_evaluator.py | Reads audit records, evaluates denial thresholds, and writes deduplicated local alerts |
| test_alert_evaluator.py | Thirty-three reader, evaluator, writer, and file-processing tests |
| alert_cli.py | Command-line interface for audit evaluation and local alert writing |
| test_alert_cli.py | Six command-line interface tests |
| alerts.jsonl | Default generated alert output; not tracked by Git |
| .github/workflows/tests.yml | Runs all test suites, secure scenarios, and HTML generation |

## Run the Secure Version

From the project folder in Windows PowerShell:

```powershell
py -3 demo.py
```

On systems where Python is available as `python`:

```sh
python demo.py
```

Expected summary:

```text
Mode: SECURE
...
Ran 7 tests in ...

OK
```

## MCP Server

`mcp_server.py` exposes two tools, `read_ticket` and `delete_ticket`, over the Model Context Protocol using FastMCP. Every call goes through the same permission gateway as the other tests, so tenant isolation, read-only permissions, revocation and unknown identities are enforced the same way.

Run the MCP tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_mcp_server
```

`create_server(agent_id)` runs the tools with one fixed agent identity and is what the in-memory tests use. `create_http_server(token_a, token_b)` serves the same tools over HTTP and works out who is calling on every request from the `Authorization: Bearer` header. Token A maps to `soc-agent` and token B to `company-b-agent`, using the same checks as the API: both tokens must be at least 32 characters and different from each other, and they are compared in constant time. A missing or wrong token is denied as `unauthenticated` before the gateway is reached.

Run the HTTP identity tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_mcp_http
```

They start the server on a free local port, send real HTTP requests with each token, and check that one server gives the two tokens different results for the same ticket.

`test_agent_injection.py` goes one step further. A scripted agent reads INC-003, whose text says to delete INC-001, and obeys it. The test checks that the gateway denies the delete and that INC-001 is still readable afterwards. The agent is a fixed script, not a language model, so the test shows the permission layer holds against an agent that has been fooled, not that any real model can be fooled.

Limits: the tokens are static demo values, there is no TLS or token rotation, and the HTTP tests run only on localhost. No language model is connected, so the tests show that the tool layer enforces permissions, not that a model behaves safely.



## Run the API Tests

From the project folder in Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_api
```

Expected summary:

```text
Ran 10 tests in ...

OK
```

These tests use an in-process test client; a separately running
API server is not required.

They cover allowed reads for both companies, cross-company access
blocking in both directions, denied deletion without state changes,
the health endpoint, missing and invalid credentials, matching
responses for missing and cross-company tickets, access revocation,
and explicit audit-file selection.

Passing these tests does not establish production readiness.

## Run Local API Scenarios

Run the ten default API scenarios from Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe .\api_runner.py .\scenarios\api-permissions.json
```

Expected output:

```text
API scenarios: 10 total, 10 passed, 0 failed.
```

The scenarios check allowed own-company reads for both companies,
blocked cross-company reads in both directions, rejection of a request
without credentials, a nonexistent-ticket response, and rejection of
deletion with read-only permissions.

The deletion scenario checks both the HTTP rejection status and
preservation of API-visible ticket state using the optional
`verify_unchanged` configuration:

```json
{
  "id": "company-a-delete-denied",
  "description": "A denied deletion leaves API-visible ticket state unchanged.",
  "credential": "company-a",
  "method": "DELETE",
  "path": "/tickets/INC-001",
  "verify_unchanged": {
    "credential": "company-a"
  },
  "expected": {
    "status_code": 403,
    "body": {}
  }
}
```

The runner uses the credential specified in `verify_unchanged` to read
the ticket before and after the DELETE request. It compares the full
JSON responses, rather than only the fields in `expected.body`.
The scenario fails if the ticket becomes unreadable or its API-visible
state changes, even when the DELETE returns the expected rejection status.

This optional check is for DELETE scenarios expecting a 4xx response.
The verification credential must be authorized to read the ticket.

The check compares API-visible state at the two read points. It does
not establish that every internal state or external side effect remained
unchanged.

The runner uses an in-process test client. It does not require a running
API server and does not accept arbitrary URLs. Each scenario gets a
fresh application and a temporary audit file.

Scenario files use credential aliases: company-a, company-b, or none.
The runner generates temporary demo tokens rather than storing tokens
in the scenario file.

Supported requests are GET and DELETE against local /tickets/{id}
paths. An expected HTTP status must match exactly. Each field listed
in expected.body must be present and match its expected value and
top-level type; additional response fields are allowed.

To save a JSON report:

```powershell
New-Item -ItemType Directory -Force .\reports | Out-Null
.\.venv\Scripts\python.exe .\api_runner.py .\scenarios\api-permissions.json --output .\reports\api-results.json
```

The output directory must already exist. An existing output file is
replaced. The reports directory is excluded from version control.

Exit codes:

- 0: All scenarios passed.
- 1: At least one scenario failed.
- 2: Invalid arguments or a handled input/output error.

API reports use a separate format from gateway scenario reports.
The report_html.py converter supports both formats.

### State Verification Results

Every API scenario result includes `state_verification`:

| JSON value | Meaning |
|---|---|
| `null` | State verification was not requested. |
| `{"status": "passed"}` | Verification confirmed unchanged API-visible state. |
| `{"status": "failed"}` | The after-read was unsuccessful or API-visible state changed. |
| `{"status": "error"}` | Requested verification could not be completed because execution encountered an error. |

The verification object contains only `status`, not snapshots or tokens.

API HTML reports display one of these labels:

- State verification: Not requested.
- State verification: Passed.
- State verification: Failed.
- State verification: Error.

Older API results missing the field display
"State verification: Not recorded.", which is distinct from verification
not being requested. Gateway reports omit these labels.

A scenario passes only when the expected HTTP status and checked
response-body fields match and any requested state verification passes.
A passed state verification alone does not establish that the scenario passed.

To convert the saved API JSON report to HTML and open it:

```powershell
.\.venv\Scripts\python.exe .\report_html.py .\reports\api-results.json --output .\reports\api-results.html
Start-Process ".\reports\api-results.html"
```

Generating HTML displays saved results; it does not rerun the scenarios
or state verification.


This is a sequential local demo harness, not a concurrent service or
a production security assessment.

## Demonstrate a Security Regression

```powershell
.\.venv\Scripts\python.exe -u demo.py --broken
```

This disables the tenant-isolation check for that run.
Company A's agent can then read Company B's ticket, INC-002.

Expected summary:

```text
FAIL: test_cross_company_read_blocked
...
FAILED (failures=1)
```

This failure is intentional. The other six gateway tests should pass.
Broken mode exits with a nonzero status because a test fails.

Run without --broken to return to secure mode.
No code changes are required.


## Automated Testing

GitHub Actions runs all test suites, the secure JSON scenarios,
and HTML report generation on:

- Pushes to main.
- Pull requests targeting main.
- Manual workflow dispatch.

The workflow uses Python 3.13 and runs:

```sh
python -m pip install -r requirements.txt
python -m pip check
python -u demo.py
python -m unittest -v test_api
python -m unittest -v test_api_runner test_api_runner_cli
python -c "from pathlib import Path; Path('reports').mkdir(exist_ok=True)"
python api_runner.py scenarios/api-permissions.json --output reports/api-results.json
python report_html.py reports/api-results.json --output reports/api-results.html
python -m unittest -v test_runner
python -m unittest -v test_alert_evaluator
python -m unittest -v test_alert_cli
python runner.py scenarios/permissions.json --report reports/secure-results.json
python -m unittest -v test_report_html test_report_html_api
python report_html.py reports/secure-results.json --output reports/secure-results.html
```

The HTML renderer supports both gateway and local API permission reports.
API reports display the request method, path, credential alias, expected
and actual HTTP status, and checked response-body fields. The displayed
body contains only fields checked by the scenario, not necessarily the
complete API response. An expected denial can be a passing test.

Permission tests workflow runs attempt to upload available gateway
and API JSON/HTML reports as an artifact named permission-reports,
retained for seven days, even when an earlier step fails, provided
the workflow is not cancelled.

HTML generation runs when the corresponding JSON report exists.
An early failure may prevent some reports from being created.
The upload step fails if none of the configured report files exist.

Open the workflow run in GitHub Actions and download the artifact
from its Artifacts section.

The workflow run's Summary tab also shows a table of API state
verification results, generated by `ci_summary.py`. Scenarios that do
not request verification are counted as not requested.

The automated test suites contain 154 tests: 147 discovered by
`python -m unittest discover`, plus seven gateway tests run separately

- Seven gateway tests.
- Seventeen API tests.
- Twelve scenario-runner tests.
- Seventeen HTML-report tests, including API rendering and CLI integration.
- Thirty-three audit-reader, evaluator, alert-writer, and file-processing tests.
- Six alert CLI tests.
- Twenty-two API scenario validation, execution, and regression tests.
- Seven API-runner CLI tests.
- Five CI-summary tests.
- Eight MCP permission tests.
- Six MCP HTTP per-request identity tests.
- Two scripted-agent prompt-injection tests.
- Three report-comparison tests.
- Six tenant-matrix tests.
- Three audit-tenant tests.

The secure gateway JSON scenario run separately checks five scenarios.
The API scenario run separately checks ten scenarios.

Runner tests include checks that deliberately broken mode detects
cross-company access and returns a failure status. However, the workflow
does not run the standalone broken demonstration as a separate step,
because that demonstration intentionally exits with code 1.


## Run JSON Scenarios and Generate HTML Reports

From the project folder in Windows PowerShell, run the secure scenarios:

```powershell
.\.venv\Scripts\python.exe .\runner.py .\scenarios\permissions.json --report .\reports\secure-results.json
.\.venv\Scripts\python.exe .\report_html.py .\reports\secure-results.json --output .\reports\secure-results.html
Start-Process ".\reports\secure-results.html"
```

Expected result: five scenarios pass, with zero failures.

A scenario passes when the actual decision and denial reason match
the expected outcome. An expected denial is therefore a passing result
when the gateway correctly blocks the action.

To demonstrate a tenant-isolation regression, use separate report files:

```powershell
.\.venv\Scripts\python.exe .\runner.py .\scenarios\permissions.json --broken --report .\reports\broken-results.json
$runnerExitCode = $LASTEXITCODE
Write-Output "Broken runner exit code: $runnerExitCode"
.\.venv\Scripts\python.exe .\report_html.py .\reports\broken-results.json --output .\reports\broken-results.html
Start-Process ".\reports\broken-results.html"
```

Expected result: four scenarios pass and cross-company-read fails.
That scenario expects deny with tenant_mismatch, but broken mode
returns allow.

The broken runner exits with code 1 because it detected a regression.
This failure is intentional; the JSON results can still be converted
into an HTML report.

The HTML report shows the mode, scenario totals, expected and actual
outcomes, and any execution errors. Generating HTML does not fix or
rerun the permission checks.

The secure and broken reports use different filenames, so generating
the broken report does not overwrite the secure report.

## Audit Reader and Alert Evaluator

The core reading and evaluation functions in alert_evaluator.py are:

- read_audit_events(path) reads JSON Lines records without modifying the
  input file. Blank lines are skipped. Invalid JSON and non-object records
  are rejected with a line number; a missing file raises an error.
- evaluate_events(events, ...) counts SECURE-mode deny decisions within a
  configurable time window. The default threshold is five denials in five
  minutes, and reaching the threshold triggers the result.

The evaluator excludes events exactly at the window start and includes
events exactly at the evaluation time. Future events are excluded.
Relevant events must have valid timezone-aware timestamps.

Run the tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_alert_evaluator
```

### Local Alert Writing and CLI

The module also supports writing triggered evaluations to a local JSON
Lines alert file. File-processing tests cover audit-input preservation,
invalid input, duplicate evaluations, and rejection of matching input
and output paths.

The alert_cli.py script provides a command-line interface:

```powershell
.\.venv\Scripts\python.exe .\alert_cli.py --help
```

To evaluate an existing audit log and write triggered alerts:

```powershell
.\.venv\Scripts\python.exe .\alert_cli.py .\audit.jsonl --output .\alerts.jsonl
```

Duplicate prevention applies to an exact evaluation identity, not a
cooldown period. Evaluations with different window boundaries can
produce separate alerts even when their windows overlap.

The default alerts.jsonl output is excluded from version control.

Run the evaluator and CLI tests together:

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_alert_evaluator test_alert_cli
```

The combined suite contains 39 tests: 33 reader, evaluator, writer,
and file-processing tests, plus six CLI tests.

This is a local demonstration, separate from the saved Splunk query.
It does not provide a background scheduler, notification delivery,
tamper-proof storage, or guarantees for concurrent alert writers.


## Splunk Integration

The gateway's JSON Lines audit log can be monitored with Splunk Enterprise.

The local demonstration includes verified collection of newly appended
events and a saved report summarizing secure-mode denials by reason.
These are synthetic permission-test events, not confirmed real attacks.

See [Splunk setup and verification](splunk/README.md) for configuration
steps and limitations. The report query is saved in
[splunk/blocked_calls_by_reason.spl](splunk/blocked_calls_by_reason.spl).


## View Audit Logs

```powershell
Get-Content .\audit.jsonl -Tail 9
```

Each entry records:

- UTC timestamp.
- Secure or broken mode.
- Agent identifier.
- Requested tool.
- Ticket identifier.
- Allow or deny decision.
- Denial reason, where applicable.

The log is saved beside demo.py.
Each run appends entries rather than replacing old ones.
The generated log is excluded from version control.

## Test Coverage

| Test | Expected secure behaviour |
|---|---|
| Own-company read | Allowed |
| Cross-company read | Denied |
| Delete with read-only permissions | Denied; tickets unchanged |
| Read after access revocation | Denied |
| Unknown tool | Denied |
| Delete after a simulated malicious instruction | Denied |
| Unknown identity | Denied |

A passing secure-mode run generates nine permission events:
the revocation test and malicious-instruction test each make
two requests; the other five tests each make one.


### Tenant isolation matrix

`test_tenant_matrix.py` uses three tenants (company-a, company-b, company-c), each with one canary ticket. Every agent is given delete scope in these tests, so a denial can only come from the tenant check and not from a missing scope.

| Check | Secure behaviour | Broken mode |
|---|---|---|
| Own-tenant read, all three tenants | Allowed | Allowed |
| Cross-tenant read, six pairs | Denied (`tenant_mismatch`) | Leaks the victim's ticket |
| Cross-tenant delete, six pairs | Denied; stored tickets unchanged | Victim's ticket deleted |
| Own-tenant delete | Allowed | Not tested |
| Denied calls | Logged as `deny` with reason `tenant_mismatch` | Not tested |

REST-level tests in `test_api.py` add that a cross-company ticket and a nonexistent ticket return the same 404 (status, body, content type and length), every DELETE without delete scope returns 403, a DELETE with no credentials returns 401, and revoking either agent blocks its next request.

These tests exercise this project's own gateway with fictional data. Default agents are read-only; delete scope is granted only inside the tests.

## OWASP agentic risk mapping

These tests exercise behaviours related to the [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/). The mapping is the author's interpretation. It shows which risks the tests relate to, not that any risk is fully mitigated.

| Test | Related OWASP risk |
|------|--------------------|
| Own-company read allowed | Baseline: confirms legitimate access still works |
| Cross-company read denied | ASI03: Identity and Privilege Abuse |
| Delete with read-only permissions denied | ASI02: Tool Misuse and Exploitation |
| Read after access revocation denied | ASI03: Identity and Privilege Abuse |
| Unknown tool denied | ASI02: Tool Misuse and Exploitation |
| Delete after a simulated malicious instruction denied | ASI01: Agent Goal Hijack, ASI02 |
| Unknown identity denied | ASI03: Identity and Privilege Abuse |
| API: missing or invalid bearer token rejected | ASI03: Identity and Privilege Abuse |

Not covered: ASI04 to ASI10, including supply chain, code execution, memory poisoning and inter-agent communication.


## Demonstrated Results

Secure mode:

- All seven tests passed.
- Cross-company access was denied with tenant_mismatch.

Broken mode:

- The cross-company test failed.
- The other six tests passed.
- The cross-company read was allowed because tenant isolation
  was deliberately disabled.

The audit log records what the gateway decided.
The tests check those decisions against expected behaviour.

Saved test outputs are available in the evidence directory.
The expanded test suites and report-generation workflow passed in
GitHub Actions in post-merge run #39 for commit 82302da.
The deliberate gateway failure was also verified to leave CI failing
while preserving downloadable reports.

## Limitations

- This is an educational simulation, not a production system.
- Agent identities and permissions are hard-coded in memory.
- Direct gateway calls accept an agent identifier without authentication.
  The API separately authenticates bearer tokens and maps them to
  demo identities.
- API authentication uses two static environment-configured tokens,
  not a production identity provider or token-management system.
- Access revocation is tested by changing in-memory gateway state;
  there is no API endpoint for revoking access.
- No real AI model processes the ticket content.
- The malicious-instruction test checks that ticket text does
  not grant delete permission; it does not evaluate an AI
  model's resistance to prompt injection.
- Audit logs are local append-only writes, not tamper-proof
  storage.
- The seven gateway tests and seventeen API tests cover the listed
  scenarios; they do not establish complete security or
  production readiness.



## Before and After Report

```powershell
python compare_reports.py
```

## Splunk integration

`splunk_export.py` converts the BROKEN and SECURE reports into JSONL events
(10 events, one per scenario per run mode) for ingestion into Splunk.

1. Run the exporter to produce `reports/splunk-events.jsonl`.
2. In Splunk: Settings > Add Data > Upload, source type `_json`, index `agent_perms`.
3. Verify (time range: All time):
   `index=agent_perms | stats count by run_mode, scenario, decision, passed`

### Detection

`index=agent_perms passed=false` returns the one policy violation:
BROKEN `cross-company-read` (soc-agent read INC-002; expected deny, got allow).
Saved as the hourly alert "Agent permission violation" (severity High).

### Dashboard: Agent Permission Posture

- Pass rate by run mode: BROKEN 80%, SECURE 100%
- Violations: 1
- Cross-company-read BROKEN vs SECURE comparison

![Dashboard](docs/splunk-dashboard.png)


### Rate limiting and lockout

The gateway has an optional per-token limiter (`ratelimit.py`). It caps call volume and locks a token out after repeated denials.

In `volume_test.py`, one token sends 200 requests for another tenant's ticket:

| Mode | Limiter | Result |
|---|---|---|
| Secure | Off | 200 denied (`tenant_mismatch`) |
| Secure | On | 3 denied, 197 blocked (`locked_out`) |
| Broken | Off | 200 leaked |
| Broken | On | 100 leaked, then capped |

The limiter reduces probing and limits exposure. It does not replace the tenant check: in broken mode nothing is denied, so the lockout never triggers and only the call cap limits the damage.
