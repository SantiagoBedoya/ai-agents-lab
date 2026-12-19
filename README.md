# AI Agents Lab

A hands-on monorepo for learning AI agent frameworks by building **one real-world project per framework**.

Each project solves a concrete, realistic problem, ships with its own tests and a small evaluation set, and ends with a short write-up of what the framework is good (and bad) at. The goal is not to produce 13 demos, but to build real intuition about *when to use what*.

## Why this repo exists

Every framework promises to make agents easy. Few tell you what they cost in flexibility, debuggability, or lock-in. By solving problems of increasing difficulty with each one, I want to end up with an honest, experience-based comparison.

## Projects

Projects are ordered from simplest to most complex. Build them in order: each level reuses ideas from the previous one.

### Level 1 — Fundamentals

| # | Framework | Project | Real-world problem |
|---|-----------|---------|--------------------|
| 01 | Direct LLM calls | [PR Reviewer](./01-direct-pr-reviewer) | Pull requests wait days for a first review |
| 02 | LangChain | Invoice Processor | Accounting retypes PDF invoices by hand |
| 03 | LangChain `create_agent` | Natural-Language Data Analyst | Sales depends on a developer for every SQL query |
| 04 | Pydantic AI | Resume Screener | HR receives hundreds of CVs per opening |

### Level 2 — Product agents

| # | Framework | Project | Real-world problem |
|---|-----------|---------|--------------------|
| 05 | OpenAI Agents SDK | E-commerce Support | Orders, returns and payments tickets get mixed up |
| 06 | Agno | Internal Policy Assistant | Employees keep asking HR the same questions |
| 07 | Mastra (TypeScript) | Lead Qualifier | Sales wastes time on low-quality leads |
| 08 | Strands Agents | FinOps Assistant | The cloud bill jumped 40% and nobody knows why |

### Level 3 — Orchestration & multi-agent

| # | Framework | Project | Real-world problem |
|---|-----------|---------|--------------------|
| 09 | LangGraph | Loan Approval Workflow | A loan goes through validation, risk scoring and a human |
| 10 | CrewAI | Competitive Intelligence | Marketing needs a weekly competitor report |
| 11 | Google ADK | Corporate Travel Planner | Coordinating flights, hotels and budget |

### Level 4 — Autonomous agents

| # | Framework | Project | Real-world problem |
|---|-----------|---------|--------------------|
| 12 | LangChain Deep Agents | Company Due Diligence | Researching a company takes weeks |
| 13 | Claude Agent SDK | On-call SRE | Production goes down at 3 a.m. |

## Repository layout

```
ai-agents-lab/
├── README.md
├── .gitignore
├── .env.example
├── shared/                  # shared datasets, mocks, docker-compose files
├── 01-direct-pr-reviewer/
│   ├── README.md            # problem, requirements, architecture, success criteria
│   ├── LEARNINGS.md         # written at the end of the project
│   ├── src/
│   ├── tests/
│   └── evals/               # small labeled dataset + scoring script
├── 02-langchain-invoices/
└── ...
```

## Ground rules

1. **One isolated environment per project.** Framework dependencies conflict often. Use `uv` for Python projects and `pnpm` for TypeScript ones. Never share a virtualenv between projects.
2. **Define "done" before writing code.** Every project README has measurable success criteria (e.g. "extracts correctly at least 18 of 20 invoices").
3. **Evaluate, don't eyeball.** Each project includes a small eval set (10–20 cases) and a script that scores the agent. Re-run it after every significant change.
4. **Write `LEARNINGS.md` at the end.** What worked, what got in the way, what I would use this framework for, and what I would avoid.
5. **Keep costs under control.** Develop with cheap or local models (e.g. Ollama or a small hosted model) and only run the full evals with a stronger one.
6. **Never commit secrets.** Copy `.env.example` to `.env` and fill in your own keys.

## Getting started

```bash
git clone <your-repo-url> ai-agents-lab
cd ai-agents-lab
cp .env.example .env        # add your API keys

# Pick a project and follow its README
cd 01-direct-pr-reviewer
```

### Prerequisites

- Python 3.11+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js 20+ and `pnpm` (only for the Mastra project)
- Docker (for projects that need Postgres, vector stores, etc.)
- API keys for the providers you want to use (Anthropic, OpenAI, Google, ...)

## Final deliverable

When all projects are done, `COMPARISON.md` at the repo root will summarize the learnings across frameworks: abstraction level, debuggability, observability, multi-agent support, production readiness, and the situations where each one is the right (or wrong) choice.

## Status

| # | Project | Status |
|---|---------|--------|
| 01 | PR Reviewer | Not started |
| 02–13 | Remaining projects | Not started |

## License

MIT
