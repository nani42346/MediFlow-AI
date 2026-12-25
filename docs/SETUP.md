# Setup and user guide

Run every command from the main project folder, not from `docs`. The project description and architecture are in the [README](../README.md).

A decision-support dashboard for hospital operations managers. AI agents investigate questions such as "Why are emergency patients waiting when beds are vacant?", show their evidence, and suggest actions. A person approves or rejects every action.

**All data is synthetic. All actions are simulated. The tool gives no diagnosis or treatment advice.**

## 1. What you need

- Python 3.11
- Node.js 22.12 or newer
- A Google Gemini API key (optional: without it, built-in rules answer the questions)

## 2. Set up (first time only)

Run these in the VS Code terminal (PowerShell), from this folder.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

python data/generate_data.py
python scripts/initialize_database.py
python scripts/load_data.py
python scripts/build_policy_index.py

cd frontend
npm install
cd ..
```

If PowerShell blocks `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first. It only affects that terminal.

The first index build downloads a small language model (about 90 MB), so it needs the internet once.

## 3. Add your Gemini API key

1. Create a key at https://aistudio.google.com/apikey
2. Open the file `.env` in this folder.
3. Change this line, with no quotes or spaces:

   ```
   GEMINI_API_KEY=your_gemini_api_key_here
   ```
4. Save the file and restart the backend.

Open the profile menu (top right) to check: it shows the model name when the key is found. Never put the key in the `frontend` folder or in Git. `.env` is already in `.gitignore`.

`GEMINI_MODEL` is `gemini-3.8-flash`, because Google shut down `gemini-2.5-flash` on 1 December 2026. Change the line in `.env` to use another model. If it is busy, the app switches to `GEMINI_FALLBACK_MODEL` (`gemini-3.5-flash-lite`) for five minutes.

### LangSmith tracing (optional)

The app does not need LangSmith. Turn it on only to inspect each agent step, prompt and reply on https://smith.langchain.com. In `.env`, set:

```
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_key
```

Restart the backend. The profile menu shows whether tracing is on. While it is on, questions, prompts and tool results are sent to LangSmith, so never use it with real patient data. If LangSmith is down or rejects the key, investigations still work.

## 4. Run

Use two terminals, both starting in this folder.

```powershell
# Terminal 1: backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --app-dir backend
```

```powershell
# Terminal 2: frontend
cd frontend
npm run dev
```

Open http://localhost:5173. The API documentation is at http://localhost:8000/docs. Press `Ctrl+C` in each terminal to stop.

## 5. Test

```powershell
pytest
```

The tests use a temporary database, so your data is safe. They never call Gemini.

## Pages

| Page | Address | What it shows |
|---|---|---|
| Landing page | `/` | A 3D hospital ward builds itself as you scroll, next to live bed figures |
| Sign in | `/login` | Choose a role from the list. Each role has its own dashboard and pages. No password |
| Ask the agents | `/agents` | Ask a question, follow the investigation plan and each agent live, then decide |
| Overview | `/overview` | Key figures, what needs attention with a **Fix this** button on each alert (the agents suggest, a manager approves), ring, line and column charts |
| Beds and flow | `/bed-flow` | Bed map coloured by status, where patients wait, late discharges, trends |
| Staffing | `/staffing` | Every staff member with duty timings, shortages, budget and overtime, roster |
| Policies | `/policies` | Versions, comparison, search and conflicts. A manager can confirm which version applies, and undo it |
| Department inbox | `/inbox` | Approved actions, by department: New, In progress, Done |
| Reports | `/reports` | Decisions, history, audit log, CSV and print |

## Three demonstrations

1. **Emergency overcrowding.** Ask "Why are emergency department patients waiting even though some beds are vacant?" The answer separates vacant beds from beds that are clean and ready. Approve the cleaning action and see the ready count rise.
2. **ICU nurse shortage.** Ask "Do we have enough qualified ICU nurses for the next shift?" One rostered nurse has an expired certificate and is not counted. Cover is costed within rest and working-hour limits.
3. **Surge policy.** Ask "Which surge management policy is currently approved?" Version 2.0 is used; the older and draft versions are not. Then ask about the transfer policy: two versions are approved, so the tool asks for human review. On the Policies page, choose **Confirm which version applies**, then ask again. **Undo** brings the conflict back.

Also try **"Will beds be available tomorrow?"** The agents estimate beds needed and beds available for each unit, then suggest cleaning, late discharges, repairs and a request for manager approval. "Tonight", "the day after tomorrow" and "next 3 days" work too, up to 72 hours.

Use the moon icon in the menu to switch to dark mode. Open the **Live** menu at the top to move the simulation forward. **Reset** there restores the original data and keeps your investigations.

## How it works

```mermaid
flowchart LR
  Q[Question] --> S[Supervisor]
  S --> B[Bed and Flow Agent]
  S --> C[Staffing and Cost Agent]
  S --> P[Policy and Scheduling Agent]
  B & C & P --> V[Validation engine: fixed rules]
  V --> R[Recommendations] --> H{Human decision}
  H -->|Approve| A[Simulated action] --> I[Department inbox: accept, then done]
  H -->|Reject| L[Audit log]
  H -->|Revise| Q
  A --> L
```

- The supervisor calls only the agents a question needs. They run in parallel (LangGraph).
- Tools do all the calculations in Python and SQL. Gemini plans, picks extra tools and writes the explanation.
- If Gemini's text has a number that is not in the evidence, the text is dropped and the rule-based answer is shown.
- Limits such as "85% occupancy" are read from the approved policy, not written in the code.
- Only policy versions that are approved and in date count as evidence.
- An approved action goes to its department's inbox. Marking nurse cover as done confirms the requested nurses on the sample roster, so the shortage can close.
- **Evidence completeness** = planned tool calls that succeeded ÷ planned tool calls. It is not a probability that the answer is right.

### Tools (`backend/app/tools`)

| Tool | Purpose |
|---|---|
| `bed_lookup_tool` | Beds by hospital, unit, type or status |
| `occupancy_analysis_tool` | Occupancy against policy limits |
| `bed_readiness_tool` | Which vacant beds are blocked, and why |
| `equipment_status_tool` | Equipment faults by unit |
| `discharge_delay_tool` | Late discharges, reasons, bed hours lost |
| `ed_boarding_analysis_tool` | Emergency waits and bottlenecks |
| `patient_movement_tool` | Admissions, discharges and transfers |
| `surge_projection_tool` | Beds needed against beds available, tomorrow or if admissions rise |
| `staff_roster_skill_tool` | Qualified staff against need, and safe cover |
| `staffing_cost_estimator_tool` | Cost of cover against budget |
| `policy_search_tool` | Policy search (RAG) with version checks |
| `theatre_schedule_tool` | Overlapping operations |
| `evidence_validation_escalation_tool` | Checks evidence and blocks unsafe actions |

### Folders

```
backend/app/     agents, api, rag, schemas, services, tools, workflow, models.py, main.py
backend/tests/   automated tests
frontend/src/    pages, components, hooks, layouts, services
data/            generate_data.py and 14 CSV files in raw/
policies/        11 policies, older and draft ones in versions/
scripts/         create the database, load data, build the policy index
docs/            project overview (Word, 3 pages) with the agent architecture
database/        hospital.db (created by the scripts)
```

## Problems and fixes

| What you see | What to do |
|---|---|
| "The backend is not responding" | Start terminal 1 and check for errors there |
| Port 8000 or 5173 is in use | Stop the other project that uses it |
| "The database is empty" message | Run the four `python` commands in step 2 |
| Gemini key rejected or usage limit reached | Check `.env`, or wait. The app falls back to built-in rules and says so |
| "Gemini service is busy" | Both models are overloaded at Google. Your key is fine; try again in a few minutes |
| Want to start again | Stop the backend, run `python scripts/initialize_database.py --reset`, then `python scripts/load_data.py`. This deletes saved investigations |

## Limits

- The sign-in page is a demo without passwords; anyone can choose any role. The API itself only checks the role on approvals. Add real sign-in before any shared use.
- The data clock is fixed at 24 December 2026, 18:00, unless you use the simulation.
- Forecasts use simple averages of recent admissions, not a trained model.
- For learning and demonstration only. Not for real hospital decisions.
