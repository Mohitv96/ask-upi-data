# Ask UPI Data

Ask a question about PhonePe payments in India, in English or Hinglish. The app writes the SQL, checks it, runs it on PostgreSQL and explains the result with a chart.

![Top 10 states by registered merchants](images/bar_chart.png)

## Why I built it

Managers often wait for an analyst to answer a simple data question. An AI model can write the SQL in seconds, but a query can run without errors and still answer the wrong question. This project focuses on that second problem: defining metrics clearly and testing the answers.

## How it works

1. `app.py` takes the question.
2. `agent.py` sends it to Claude with `metrics.yaml`, which describes the tables, metrics and rules.
3. Claude writes one SQL query, or says that the data cannot answer the question.
4. `agent.py` allows only a single `SELECT` query. If a query fails, Claude gets one chance to fix it.
5. `db.py` runs the query with a PostgreSQL login that can only read.
6. Claude explains the result, and the app shows the answer, a chart and the SQL.

It is a text-to-SQL agent with fixed steps. It does not plan its own multi-step analysis.

## Test results

Every question that the data can answer has a known answer, calculated separately in SQL and in Python. The rest check that the agent refuses instead of guessing.

| Test | Model | Score |
|---|---|---|
| 25 main questions | Claude Haiku 5.5 | 25/25 |
| 25 main questions | Claude Sonnet 5.6 | 25/25 |
| 25 main questions, without the metric rules | Claude Haiku 5.5 | 24/25 |
| 9 harder questions (Hinglish, short forms, vague wording) | Claude Haiku 5.5 | 9/9 |

Haiku matched Sonnet at a much lower price, so the app uses Haiku. The harder test cost about $0.012 to run.

**The most useful result was the one failure.** Asked "Which state had the highest share of P2P transactions?", the agent without rules answered Maharashtra, which has the largest part of India's P2P payments. With the rules it answered Manipur, where P2P is the largest part of the state's own payments. Both queries ran correctly. Only the metric definition showed which one was meant.

![The agent says when the data has no answer](images/cannot_answer.png)

### Limits

- The questions were written by the same people who wrote the rules, so they are not an independent test.
- Each score comes from one run, and one question of difference is too small to prove that the rules improve accuracy.
- The data covers PhonePe only, not all UPI payments.
- Payment value is not available by category (P2P, Retail, Utility), only the number of payments.
- Some early merchant figures are missing. They are kept blank, not counted as zero.

## Data

[PhonePe Pulse](https://github.com/PhonePe/pulse), January 2018 to September 2026, under the CDLA-Permissive-2.0 licence. It covers 36 states and union territories and 790 districts.

`build_data.py` turns the source JSON files into a star schema with three dimension tables and three fact tables. It stops if the districts of any state do not add up to the state total.

**A trap in this data:** registered users is a running total. Adding every quarter gives 1,366 crore users. The correct figure is 72.9 crore.

![Payment value by quarter](images/line_chart.png)

## Run it yourself

You need Python 3.9 or later, PostgreSQL and a Claude API key.

1. Create a database named `upi_agent` and run `data/phonepe_pulse_load.sql` in it.
2. Choose a password in `create_reader.sql` and run it in the same database.
3. Create a file named `.env`:

```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=upi_agent
DB_USER=agent_reader
DB_PASSWORD=your_password
ANTHROPIC_API_KEY=your_key
```

4. Install and start:

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

To run the tests: `python run_tests.py`, with `--hard` for the harder questions or `--no-rules` to remove the metric rules. Each run uses API credit.

## Built with

PostgreSQL, Python, Claude API, Streamlit and Altair. I built this with Claude's help for the code and test design.

This is an independent project and is not connected to PhonePe.
