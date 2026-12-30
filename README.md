# Persian Price Alert Agent

[راهنمای فارسی](README.fa.md)

An educational Python project from Agenthon, session 1. A language model extracts a price alert from a Persian sentence. Python checks the request against the original message and finds the first matching price in a simulated market.

> اگه دلار بالاتر از ۸۵٬۰۰۰ تومان رفت خبرم کن.

The dollar is exactly 85,000 tomans at 09:30. The request says **above**, so the first match is 85,400 at 09:45.

```json
{
  "status": "triggered",
  "asset": "دلار",
  "matched_step": 4,
  "matched_time": "09:45",
  "question": null
}
```

The timestamps come from the sample history. The demo does not monitor live prices, place trades, or send notifications.

## Run locally

Use **Python 3.11 or newer**. Open a terminal in the folder containing `alert_agent.py`. The commands below use the virtual environment directly, so activation is optional.

### 1. Install and test without an API key

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**macOS or Linux (Bash)**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

The tests use simulated model replies and run the actual validation and price lookup. After installation, they need no network access. A successful run ends with `OK`.

### 2. Run the seven examples with a model

The demo needs a Chat Completions endpoint with structured output support. The example uses GapGPT and `gpt-4o-mini`. The provider receives the sample messages and may charge for requests. Enter the key at the hidden prompt. Keep it out of source files.

**Windows PowerShell**

```powershell
$env:LLM_BASE_URL = "https://api.gapgpt.ir/v1"
$env:LLM_MODEL = "gpt-4o-mini"
$key = Read-Host "GapGPT API key" -AsSecureString
$env:LLM_API_KEY = [System.Net.NetworkCredential]::new("", $key).Password
.\.venv\Scripts\python.exe alert_agent.py
```

**macOS or Linux (Bash)**

```bash
export LLM_BASE_URL="https://api.gapgpt.ir/v1"
export LLM_MODEL="gpt-4o-mini"
read -r -s -p "GapGPT API key: " LLM_API_KEY
printf '\n'
export LLM_API_KEY
.venv/bin/python alert_agent.py
```

The script reads environment variables from the current terminal. It does not load a `.env` file. For another compatible service, change `LLM_BASE_URL` and `LLM_MODEL` and use that service’s key. A local endpoint that needs no authentication can use the default placeholder `local` by leaving `LLM_API_KEY` unset.

The demo prints JSON and opens `result.html` in a browser. Open that file manually if the browser does not launch or Persian text looks garbled in the terminal. Each completed run replaces the report. To try another sentence, edit `sample_messages` in [alert_agent.py](alert_agent.py) and run the script again.

## What to look for

| Example | Expected result |
| --- | --- |
| Dollar above 85,000 tomans, with cars mentioned as context | `triggered` at 09:45, step 4 |
| Gold at least 6,500,000 tomans | `triggered` at 09:30, step 3 |
| Dollar above 85,000 without a unit | `clarify`, ask for the currency |
| Request to buy gold | `unsupported` |
| Dollar above 100,000 tomans | `not_triggered` |
| Bitcoin, absent from the sample market | `unsupported` |
| Gold “reaches” 6 million tomans | `clarify`, ask for the direction |

These are expected outcomes. Live model replies can vary. If the model returns invalid output twice, the result is `failed`. Connection and authentication errors are separate and may stop the demo.

## How it works

1. The OpenAI Agents SDK asks the model for an `AlertRequest`. Pydantic checks the fields and allowed values.
2. `validate_request` checks the original sentence for missing details. A valid currency value can still be a guess. If validation fails, the model gets one correction attempt.
3. For a complete request, `run_alert` converts tomans to rials and calls `find_first_match` in [market.py](market.py). The model never chooses the timestamp.

**Try it offline.** Compare the `gt` and `gte` cases in [the tests](tests/test_alert_agent.py). For the same dollar threshold, changing “above” to “at least” moves the first match from 09:45 to 09:30.
