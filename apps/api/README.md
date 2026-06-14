# Fleet API

FastAPI backend for the Fleet POC. Domain-modular layout under `src/app`.

```
src/app/
  main.py          app factory + CORS
  settings.py      pydantic-settings
  deps.py          shared deps (db session)
  router.py        aggregates module routers under /api
  database/        engine, session, declarative base
  modules/         one self-contained package per domain entity
    health/
    vehicles/
```

See the repo root `README.md` for run instructions.
