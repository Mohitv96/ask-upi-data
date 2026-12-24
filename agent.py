"""Ask Your Data agent: question in English -> SQL -> checked result -> answer."""
import re
import sys

import anthropic
from dotenv import load_dotenv

from db import run_query

load_dotenv()

MODEL = "claude-haiku-5-5"
client = anthropic.Anthropic()
tokens_used = {"input": 0, "output": 0}

with open("metrics.yaml", encoding="utf-8") as f:
    RULEBOOK = f.read()

SQL_INSTRUCTIONS = f"""You are a careful data analyst. You write PostgreSQL queries.
Follow this rulebook exactly:

{RULEBOOK}

Reply in one of these two ways, with nothing else:
1. If the data can answer the question, reply with one query inside ```sql and ```.
2. If it cannot, or the user asks to change data, reply with CANNOT: and a short reason."""

ANSWER_INSTRUCTIONS = f"""You explain query results to a business manager.
The query followed this rulebook, so use it to understand what the numbers mean:

{RULEBOOK}

Write one to three short sentences in simple English.
Use only the numbers in the result and copy them exactly. Mention the period covered.
For running totals such as registered users, say "by the end of" the period.
Do not comment on the SQL.
If the result is empty, say that no data was found."""

BLOCKED_WORDS = r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy)\b"


def ask_claude(instructions, messages):
    """Send messages to Claude and return its text reply."""
    reply = client.messages.create(
        model=MODEL, max_tokens=2000, system=instructions, messages=messages
    )
    tokens_used["input"] += reply.usage.input_tokens
    tokens_used["output"] += reply.usage.output_tokens
    return "".join(b.text for b in reply.content if b.type == "text").strip()


def check_sql(sql):
    """Return a problem message, or None if the query is safe to run."""
    if not re.match(r"(select|with)\b", sql, re.IGNORECASE):
        return "Only SELECT queries are allowed."
    if ";" in sql:
        return "Only one query is allowed."
    if re.search(BLOCKED_WORDS, sql, re.IGNORECASE):
        return "The query contains a blocked word."
    return None


def ask(question):
    """Answer one question. Returns the answer, the SQL and the result table."""
    messages = [{"role": "user", "content": question}]

    for attempt in range(2):  # a second try if the first query fails
        reply = ask_claude(SQL_INSTRUCTIONS, messages)
        found = re.search(r"```sql\s*(.*?)```", reply, re.DOTALL | re.IGNORECASE)
        if not found:
            reason = reply.replace("CANNOT:", "").strip()
            return {"answer": reason, "sql": None, "table": None}

        sql = found.group(1).strip().rstrip(";").strip()
        problem = check_sql(sql)
        if problem is None:
            try:
                table = run_query(sql)
                break
            except Exception as error:
                problem = str(error)

        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": f"That query failed: {problem} Please fix it."})
    else:
        return {"answer": f"I could not answer this. {problem}", "sql": sql, "table": None}

    details = f"Question: {question}\n\nSQL used:\n{sql}\n\nResult:\n{table.head(50).to_string(index=False)}"
    answer = ask_claude(ANSWER_INSTRUCTIONS, [{"role": "user", "content": details}])
    return {"answer": answer, "sql": sql, "table": table}


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or input("Ask a question: ")
    result = ask(question)
    print("\nANSWER:", result["answer"])
    if result["sql"]:
        print("\nSQL USED:\n" + result["sql"])
    if result["table"] is not None:
        print("\nRESULT:\n" + result["table"].head(20).to_string(index=False))
