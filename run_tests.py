"""Asks the agent the test questions and measures its accuracy."""
import csv
import sys
from collections import defaultdict

import yaml

import agent

# US dollars per million tokens: (input, output). Checked December 2026.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-6": (2.00, 10.00)}


def same(value, expected):
    """Compare one cell with the expected answer, allowing for rounding."""
    try:
        tolerance = 0.06 if "." in expected else 0.51
        return abs(float(value) - float(expected)) <= tolerance
    except (TypeError, ValueError):
        return str(value).strip().lower() == expected.strip().lower()


def matches(table, expected):
    """One column must hold the expected values, in order, from the top row down."""
    if len(table) < len(expected):
        return False
    return any(
        all(same(table[col].iloc[i], e) for i, e in enumerate(expected))
        for col in table.columns
    )


def is_correct(row, result):
    """Data questions need the right result. Trick questions need a refusal."""
    if row["type"] == "must refuse":
        return result["sql"] is None
    table = result["table"]
    if table is None:
        return False
    # " | " separates answers that are equally acceptable.
    return any(matches(table, option.split("; ")) for option in row["expected_answer"].split(" | "))


# How to run:
#   python run_tests.py                      full agent
#   python run_tests.py claude-sonnet-5-6    another model
#   python run_tests.py --no-rules           without the metric rules
#   python run_tests.py --hard               the 10 harder questions
options = sys.argv[1:]
no_rules = "--no-rules" in options
hard = "--hard" in options
models = [o for o in options if not o.startswith("--")]
if models:
    agent.MODEL = models[0]

if no_rules:
    # Claude still sees every table and column, but no metrics, warnings or rules.
    book = yaml.safe_load(agent.RULEBOOK)
    tables_only = yaml.safe_dump(
        {"dataset": book["dataset"], "tables": book["tables"]}, sort_keys=False, width=1000
    )
    agent.SQL_INSTRUCTIONS = agent.SQL_INSTRUCTIONS.replace(agent.RULEBOOK, tables_only)

run_name = agent.MODEL + ("_no_rules" if no_rules else "") + ("_hard" if hard else "")

with open("hard_questions.csv" if hard else "test_questions.csv", encoding="utf-8-sig") as f:
    questions = list(csv.DictReader(f))

report = []
score = defaultdict(lambda: [0, 0])  # type -> [correct, total]

for row in questions:
    try:
        result = agent.ask(row["question"])
        correct = is_correct(row, result)
    except Exception as error:
        result = {"answer": f"ERROR: {error}", "sql": None, "table": None}
        correct = False
    if row["type"] == "read yourself":  # needs a human, so it is not scored
        status = "READ"
    else:
        status = "PASS" if correct else "FAIL"
        score[row["type"]][0] += correct
        score[row["type"]][1] += 1
    print(status, row["id"].rjust(2), row["question"])
    if hard:
        print("       Agent:   ", result["answer"])
        print("       Expected:", row["expected_answer"])
    report.append([row["id"], row["type"], row["question"], row["expected_answer"],
                   status, result["answer"], result["sql"] or ""])

with open(f"results_{run_name}.csv", "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f)
    writer.writerow(["id", "type", "question", "expected", "status", "agent_answer", "agent_sql"])
    writer.writerows(report)

print("\nRUN:", run_name)
for kind, (right, total) in score.items():
    print(f"  {kind}: {right}/{total}")
right = sum(s[0] for s in score.values())
total = sum(s[1] for s in score.values())
print(f"ACCURACY: {right}/{total} = {right / total:.0%}")

if agent.MODEL in PRICES:
    price_in, price_out = PRICES[agent.MODEL]
    cost = (agent.tokens_used["input"] * price_in + agent.tokens_used["output"] * price_out) / 1_000_000
    print(f"COST: ${cost:.4f}")
