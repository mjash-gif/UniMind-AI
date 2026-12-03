# UniMind AI 🎓

### Autonomous University Intelligence System

UniMind AI is an Agentic AI-powered university intelligence system that allows users to interact with university data using natural language. It converts questions into SQL queries, investigates the database, and presents meaningful results through an interactive dashboard.

Built for the **YANTRIX 2026 Agentic AI Challenge** at Alliance University.

---

## 🚀 Key Features

- **Natural Language Querying:** Ask questions about university data using simple English.
- **AI-Powered SQL Generation:** Dynamically generates SQL queries based on user questions.
- **Multi-Step Investigation:** Handles multiple questions in a single request.
- **University Dashboard:** Explore key university statistics and insights.
- **Agent Activity:** Track the agent's investigation and execution steps.
- **SQL Query Explorer:** Inspect generated SQL queries and their results.
- **Conversation History:** Review previous questions and responses.
- **Read-Only Database Access:** Protects the original university database from modification.

## 🛠️ Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| Frontend | Streamlit |
| AI Model | Google Gemini |
| Database | SQLite |
| Data Visualization | Plotly |
| Environment Management | Python dotenv |

## 🏗️ System Architecture

1. User submits a natural-language question.
2. The AI agent understands the request.
3. The agent identifies relevant database tables and columns.
4. Gemini generates the required SQL query.
5. The query is validated and executed against the read-only SQLite database.
6. Results are processed and explained in natural language.
7. The frontend displays the answer, SQL, results and agent activity.

## 📂 Project Structure

```text
UniMind-AI/
│
├── .streamlit/
│   └── config.toml
│
├── data/
│   └── university_intelligence.db
│
├── app.py
├── agent.py
├── database.py
├── sql_engine.py
├── dashboard.py
├── dashboard_data.py
├── workspace.py
├── activity.py
├── explorer.py
├── history.py
├── components.py
│
├── requirements.txt
├── frontend-requirements.txt
├── FRONTEND_SETUP.md
└── .gitignore
```

*Note: The database is supplied separately and is not included in the public GitHub repository.*

## ⚙️ Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/mjash-gif/UniMind-AI.git
cd UniMind-AI
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
pip install -r frontend-requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

Never upload your API key to GitHub.

### 5. Add the university database

Place the authorized database file at:

```text
data/university_intelligence.db
```

### 6. Run the application

```powershell
$env:UNIMIND_LOCAL_DB = "1"
python -m streamlit run app.py
```

The application will open in your browser.

## 🔐 Security

UniMind AI uses read-only SQLite database access to prevent unauthorized database modifications.

Security measures include:

- Read-only database connection
- SQLite query-only mode
- SQL execution restrictions
- Query validation
- Execution timeout
- Result row limits
- Environment variables for API credentials
- Git ignore rules for sensitive files

## 🎯 Project Objective

The objective of UniMind AI is to make university data more accessible and understandable by allowing users to interact with complex databases through natural language.

Instead of manually writing SQL queries, users can ask questions and receive meaningful, data-driven insights.

## 🔮 Future Scope

- More advanced autonomous investigation
- Improved data visualization
- Role-based access for university staff and students
- Expanded analytics and reporting
- Integration with additional university information systems

## 👨‍💻 Developers

**JASH M**
**AGNEY S**
BCA – Artificial Intelligence & Machine Learning  
Alliance University, Bengaluru

GitHub: [@mjash-gif](https://github.com/mjash-gif)

---

**UniMind AI — Turning University Data into Intelligence.** 🚀
