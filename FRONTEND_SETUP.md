# UniMind AI — Final frontend handoff (Tasks 1–5)

Extract into the existing project root, replacing frontend files only. Keep the working database.py, agent.py, sql_engine.py, requirements.txt, .env and data/university_intelligence.db. The database and secrets are deliberately not bundled.

PowerShell:

```powershell
python -m pip install -r frontend-requirements.txt
$env:UNIMIND_LOCAL_DB = "0"
python -m streamlit run app.py
```

Install existing backend dependencies and configure Gemini locally as previously tested. Backend mode uses database.get_dashboard_data(); if its return format is not compatible, use $env:UNIMIND_LOCAL_DB = "1" for the supplied read-only SQLite dashboard adapter. AI Workspace calls agent.process_question in both modes.

All five pages are wired: Overview, AI Workspace, Agent Activity, Query Explorer, History. History is session-only. Verify real answers, SQL, charts, CSV export and history after integration. SQL planning fixes remain the backend developer's responsibility. Do not publish the supplied database or secrets without authorization.
