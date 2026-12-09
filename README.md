# LLM Chatbot Evaluation Harness

An evaluation harness for LLM chatbot APIs. It runs a fixed regression set grouped into stateful multi-turn conversations, scores every answer against the expected one, and saves the context payload the bot answered from, so a reviewer can check it used the right data.

**About this project**

> Built during my internship at Enlighty AI (April–July 2026) to replace manual spot checks of the company's chatbot: the same 120-question set was rerun after each change and reviewed from a single output file. Company endpoints and data are not included; the sample data is synthetic.

**How scoring works:** deterministic. An answer passes if it contains the expected answer (case-insensitive). There is no LLM-as-judge; the context column is for human review of cases that need judgment.

---

## Features

- **Regression Set** — Reads the test cases from a CSV file (120 questions in the internship runs) and runs them all automatically
- **Stateful Conversation Sessions** — Each conversation column runs in one persistent chat session, so context carries across turns. This is what makes it possible to test multi-turn behavior such as **entity switching** and **topic switching** (e.g. "show me brand A", then "now do the same for brand B")
- **Context Capture** — Records the API's underlying `context` payload (the actual data the bot used) alongside each answer, so you can manually verify the bot retrieved the *right data*, not just the right text
- **Three-Way Comparison** — Classifies results as `yes` (match), `no` (mismatch), or `no data` (expected-empty)
- **Fault Tolerance** — Handles server errors (5xx), timeouts, and network failures gracefully
- **Auto Delimiter Detection** — Supports both comma (`,`) and semicolon (`;`) delimited CSV files
- **HTML Sanitization** — Strips HTML tags from API responses before comparison
- **Evaluation Report** — Prints a summary with match/mismatch counts and accuracy: the share of `yes` among `yes` + `no`
- **Excel-Ready Output** — Exports results with UTF-8 BOM encoding for seamless Excel compatibility

---

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│  CSV Input   │────▶│ Eval Harness │────▶│  Chatbot API    │
│  (questions) │     │  (Python)    │◀────│  (REST endpoint)│
└─────────────┘     └──────┬───────┘     └─────────────────┘
                           │
                    ┌──────▼───────┐
                    │  CSV Output   │
                    │  (results)    │
                    └──────────────┘
```

**Flow:**
1. Authenticate with the API → receive JWT token
2. Read test cases from CSV
3. For each conversation column → open one persistent session → send its questions in order (context carries across turns)
4. For every question: record the answer, capture the API's `context` payload, and compare against the expected answer
5. Write results (`yes` / `no` / `no data`) back into the CSV
6. Export results and print accuracy report

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/bugraguclu/llm-chatbot-eval-harness.git
cd llm-chatbot-eval-harness
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` with your actual API credentials:

| Variable | Description |
|---|---|
| `API_AUTH_URL` | Authentication endpoint |
| `API_CHATBOT_URL` | Chatbot question endpoint |
| `API_EMAIL` | Login email |
| `API_PASSWORD` | Login password |
| `INPUT_CSV` | Path to test cases CSV (default: `test_cases.csv`) |
| `OUTPUT_CSV` | Path to results CSV (default: `test_results.csv`) |

---

## Usage

### 1. Prepare your test CSV

Place your test cases file in the project root. See [`sample_data/test_cases_example.csv`](sample_data/test_cases_example.csv) for the expected format.

### 2. Run the evaluation

```bash
python chatbot_qa.py
```

### 3. Check the results

The output file (`test_results.csv` by default) will contain:
- The original questions and expected answers
- The chatbot's actual responses
- A `Same?` column for each conversation with the comparison result

### Custom file paths

Override default file names via environment variables:

```bash
# macOS / Linux
export INPUT_CSV=my_custom_tests.csv
export OUTPUT_CSV=my_results.csv
python chatbot_qa.py
```

```powershell
# Windows (PowerShell)
$env:INPUT_CSV = "my_custom_tests.csv"
$env:OUTPUT_CSV = "my_results.csv"
python chatbot_qa.py
```

---

## Testing

The project ships with a unit test suite. Network calls are fully mocked, so the
tests run offline and never contact a real API.

```bash
pip install -r requirements-dev.txt
pytest
```

Expected output:

```
.........................                                                [100%]
25 passed
```

---

## Output Example

After running, you'll see a summary report in this format:

```
==================================================
  EVALUATION REPORT
==================================================
  Total questions tested : <n>
  Matches (yes)          : <n>
  Mismatches (no)        : <n>
  No data                : <n>
  Errors (skipped)       : <n>
  Accuracy               : <yes / (yes + no)>
==================================================
  Results saved to: test_results.csv
```

---

## CSV Format

**Input** — column 0 is the row number, followed by a repeating **3-column block** per conversation:

| Column | Content |
|--------|---------|
| 0 | Row number |
| 1 | Question (Conv 1) |
| 2 | Expected Answer (Conv 1) |
| 3 | Answer (Conv 1) — *left blank; filled by the script* |
| 4 | Question (Conv 2) |
| ... | ... (repeats per conversation) |

**Output** — the script inserts two columns into each block, so every conversation becomes a **5-column block**:

| Column | Content |
|--------|---------|
| Question | The test question |
| Expected Answer | What the bot should say |
| Expected Context | *filled by script* — the API's raw `context` payload (JSON): the data the bot actually answered from, kept for review |
| Answer | *filled by script* — the bot's actual answer (HTML stripped) |
| Same? | *filled by script* — `yes` / `no` / `no data` |

> See [`sample_data/test_cases_example.csv`](sample_data/test_cases_example.csv) for a ready-to-use template.

---

## Requirements

- Python 3.8+
- `requests` — HTTP client for API calls
- `pandas` — CSV reading, manipulation, and export
- `python-dotenv` *(optional)* — Auto-loads `.env` file
- `pytest` *(dev only)* — Runs the test suite

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
