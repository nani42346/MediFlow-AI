# MediFlow AI: Multi-Agent Hospital Capacity and Patient Flow Planner

MediFlow AI helps hospital managers find out why beds, patients or staff are stuck, and what to do about it.

A hospital can have empty beds while emergency patients still wait, because the beds are uncleaned, under repair or short of nurses. A manager asks a question in plain English. A team of AI agents checks the hospital data, shows its evidence and suggests actions. **A person approves or rejects every action.**

- **Beds and patient flow:** full wards, blocked beds, emergency waits, late discharges, and bed forecasts up to 72 hours ahead
- **Staffing:** nurse shortages, qualifications, safe cover and its cost
- **Policies and theatres:** which policy version applies, and clashes in the surgery schedule
- **Follow-up:** urgent alerts with a **Fix this** button, and a department inbox that tracks each approved action until it is done

> All data is synthetic and all actions are simulated. The tool gives no diagnosis or treatment advice and is not for real hospital decisions.

## Screenshots

**Overview:** key figures, and alerts with a "Fix this" button

![Overview page with key figures and alerts](docs/screenshots/overview.jpg)

**Ask the agents:** the supervisor's plan and the agents' work

![Ask the agents page showing the plan and two agents](docs/screenshots/ask-the-agents.jpg)

**Suggested actions:** a manager approves, revises or rejects each one

![Suggested actions with approve, revise and reject buttons](docs/screenshots/suggested-actions.jpg)

**Beds and flow:** every bed, coloured by status

![Bed map coloured by status](docs/screenshots/beds-and-flow.jpg)

**Department inbox:** approved actions, tracked until done

![Department inbox with one new task](docs/screenshots/department-inbox.jpg)

**Sign in:** three roles, each with its own pages

![Sign in page with a 3D hospital ward](docs/screenshots/login.jpg)

## Architecture

```mermaid
flowchart TD
  Q[Manager asks a question] --> S["<b>Supervisor</b><br/>Finds the topic and picks the agents"]
  S --> B & C & P
  subgraph A["Specialist agents: only those needed, running at the same time"]
    B["<b>Bed and Flow</b><br/>Beds, emergency waits, discharges, forecast"]
    C["<b>Staffing and Cost</b><br/>Qualified nurses, safe cover, budget"]
    P["<b>Policy and Scheduling</b><br/>Approved policies, theatre clashes"]
  end
  B & C & P --> T[("Python and SQL tools<br/>Hospital database and policy library")]
  T --> V["<b>Validation Engine</b><br/>Fixed rules re-check evidence and actions, no AI"]
  V --> R["<b>Answer and suggested actions</b><br/>Supervisor explains the result with evidence"]
  R --> H{"<b>Manager decides</b><br/>The workflow pauses"}
  H -->|Approve| I[Simulated action, then department inbox]
  H -->|Reject| L[Audit log]
  H -->|Revise| Q
```

- **LangGraph** connects the steps, runs the agents in parallel and pauses for the manager's decision.
- **Gemini** understands the question, can choose extra tools and writes the explanation. If it is unavailable, built-in rules take over.
- **Tools do every calculation** in Python and SQL. If Gemini writes a number that is not in the evidence, its text is dropped.
- **Only approved, in-date policies count.** If two versions are both in force, the agents ask a manager to choose.

| Layer | Built with |
|---|---|
| Frontend | React, Vite, Tailwind CSS, three.js |
| Backend | Python, FastAPI, SQLAlchemy, SQLite |
| Agents | LangGraph, LangChain, Google Gemini |
| Policy search (RAG) | ChromaDB, sentence-transformers |

## Team

| Team member | Role |
|---|---|
| Vandana | Data Engineering |
| Shanmuka | Agentic AI Development (Backend) |
| Koteswara Rao | Testing and UI/UX Development |

To run the project, see the [setup guide](docs/SETUP.md).
