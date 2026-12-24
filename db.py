"""Connects Python to PostgreSQL and runs read-only queries."""
import os

import pandas as pd
import psycopg
from dotenv import load_dotenv

load_dotenv()  # reads the settings saved in the .env file


def run_query(sql):
    """Run one SQL query and return the result as a table."""
    with psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    ) as conn:
        cursor = conn.execute(sql)
        columns = [c.name for c in cursor.description]
        return pd.DataFrame(cursor.fetchall(), columns=columns)


if __name__ == "__main__":
    print(run_query("""
        SELECT SUM(registered_users) AS registered_users
        FROM pulse.fact_state_quarter
        WHERE quarter_id = 20224
    """))