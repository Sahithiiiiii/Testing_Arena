# Database architecture

The primary data store is PostgreSQL. SQLAlchemy 2 maps eight tables and uses
asyncpg with `AsyncSession`. Database changes are applied only through Alembic
migrations.

## Tables

- `tasks`: original request and the complete TaskAnalysis result.
- `test_suites`: versioned generated suites; one task can own many suites.
- `test_cases`: individual normal, edge, and injection cases with human approval state.
- `model_registry`: provider/model registrations and non-secret configuration.
- `benchmark_runs`: benchmark lifecycle and suite reference.
- `benchmark_run_models`: many-to-many run/model associations.
- `model_executions`: one provider result for a run, model, and approved test case.
- `evaluations`: at most one evaluation for an execution.

## Relationships

```text
tasks 1 ---> * test_suites 1 ---> * test_cases
                  |
                  +--> * benchmark_runs *<--* model_registry
                                      \ via benchmark_run_models
benchmark_runs 1 ---> * model_executions * ---> 1 test_case
model_registry 1 ---> * model_executions
model_executions 1 ---> 0..1 evaluations
```

Historical suites, runs, executions, and evaluations use restrictive cascades
where a delete could destroy benchmark history. Test suites cascade to their
test cases; test executions and evaluations use explicit foreign keys and
uniqueness constraints.

## PowerShell setup

```powershell
cd C:\Users\sahit\OneDrive\Desktop\testingArena
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DATABASE_URL="postgresql+asyncpg://postgres:your-password@localhost:5432/testing_arena"
Copy-Item .env.example .env
```

Create the PostgreSQL database with `createdb testing_arena` or pgAdmin. Never
commit `.env`; it is ignored by Git.

## Migrations

Run from `backend`:

```powershell
cd C:\Users\sahit\OneDrive\Desktop\testingArena\backend
$env:DATABASE_URL="postgresql+asyncpg://postgres:your-password@localhost:5432/testing_arena"
python -m alembic upgrade head
python -m alembic downgrade base
python -m alembic current
python -m alembic revision -m "describe change" --autogenerate
```

The initial migration can be inspected without a database connection:

```powershell
python -m alembic upgrade head --sql
```

## Approval workflow

1. Generate a suite; generated cases start as `pending`.
2. Edit expected output only while a case is pending.
3. Approve or reject each case.
4. Approve the suite only when every case is approved.
5. Benchmark creation and execution persistence reject unapproved suites/cases.

There is currently no authentication or authorization layer. These endpoints
must not be exposed publicly until access control is implemented.

## Benchmark persistence

Model registry entries contain provider/model metadata and non-secret JSON
configuration only. API keys remain in environment variables. Execution
records are inserted only through the persistence API; no successful provider
execution is fabricated. Provider execution integration remains an explicit
follow-up implementation.
