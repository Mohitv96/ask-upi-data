"""Turns the PhonePe Pulse JSON files into one SQL file that builds the database.

Before running:  git clone https://github.com/PhonePe/pulse.git
Then run:        python build_data.py
"""
import json
import re
from pathlib import Path

SOURCE = Path("pulse/data")
OUTPUT = Path("data/phonepe_pulse_load.sql")
LAST_QUARTER = (2026, 3)
MONTHS = ["Jan-Mar", "Apr-Jun", "Jul-Sep", "Oct-Dec"]

QUARTERS = [(y, q) for y in range(2018, LAST_QUARTER[0] + 1) for q in range(1, 5)
            if (y, q) <= LAST_QUARTER]

TABLES = {
    "dim_state": "state_id INT PRIMARY KEY, state_name TEXT NOT NULL UNIQUE",
    "dim_quarter": "quarter_id INT PRIMARY KEY, year INT NOT NULL, quarter INT NOT NULL, quarter_label TEXT NOT NULL, months TEXT NOT NULL, quarter_start DATE NOT NULL, financial_year TEXT NOT NULL",
    "dim_district": "district_id INT PRIMARY KEY, state_id INT NOT NULL REFERENCES dim_state, district_name TEXT NOT NULL, source_name TEXT NOT NULL",
    "fact_state_quarter": "state_id INT REFERENCES dim_state, quarter_id INT REFERENCES dim_quarter, txn_count BIGINT, txn_amount NUMERIC(20,2), registered_users BIGINT, registered_merchants BIGINT, PRIMARY KEY (state_id, quarter_id)",
    "fact_state_category": "state_id INT REFERENCES dim_state, quarter_id INT REFERENCES dim_quarter, category TEXT, txn_count BIGINT, PRIMARY KEY (state_id, quarter_id, category)",
    "fact_district_quarter": "district_id INT REFERENCES dim_district, quarter_id INT REFERENCES dim_quarter, txn_count BIGINT, txn_amount NUMERIC(20,2), registered_users BIGINT, registered_merchants BIGINT, PRIMARY KEY (district_id, quarter_id)",
}


# ---------- Small helpers ----------

def read(path):
    """Read one JSON file. Early merchant files do not exist, so return {} for those."""
    file = SOURCE / path
    return json.loads(file.read_text(encoding="utf-8"))["data"] if file.exists() else {}


def quarter_id(year, quarter):
    return year * 10 + quarter  # 2026 Q3 becomes 20263


def financial_year(year, quarter):
    start = year if quarter > 1 else year - 1  # Jan-Mar belongs to the previous April's year
    return f"FY{start}-{(start + 1) % 100:02d}"


def title(text):
    """andaman-&-nicobar-islands becomes Andaman and Nicobar Islands."""
    words = text.replace("-", " ").split()
    return " ".join("and" if w == "&" else w.capitalize() for w in words)


def clean_district(name):
    """bengaluru urban district becomes Bengaluru Urban."""
    name = re.sub(r"\s*district$", "", name).strip()
    ending = re.match(r"^(.{3,}?)\s*(northwest|northeast|southwest|southeast|urban|rural"
                      r"|north|south|east|west|central)$", name)
    if ending:
        name = f"{ending[1]} {ending[2]}"
    return title(name).replace("Sub Urban", "Suburban")


def sql_value(value):
    if value is None:
        return "NULL"
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return str(value)


# ---------- Read the source files ----------

def read_state_totals():
    """Transaction count and amount for every state and quarter."""
    totals = {}
    for year, quarter in QUARTERS:
        data = read(f"map/transaction/hover/country/india/{year}/{quarter}.json")
        for row in data["hoverDataList"]:
            metric = row["metric"][0]
            totals[row["name"].replace(" ", "-"), year, quarter] = (metric["count"], metric["amount"])
    return totals


def read_districts(place):
    """Returns {district: [count, amount, users, merchants]} for one state and quarter."""
    districts = {}
    for row in read(f"map/transaction/hover/{place}").get("hoverDataList") or []:
        metric = row["metric"][0]
        districts.setdefault(row["name"], [None] * 4)[:2] = [metric["count"], round(metric["amount"], 2)]
    for position, kind in ((2, "user"), (3, "merchant")):
        for name, values in (read(f"map/{kind}/hover/{place}").get("hoverData") or {}).items():
            districts.setdefault(name, [None] * 4)[position] = values.get("registeredCount")
    return districts


def check_totals(place, districts, state_row):
    """Stop if the districts do not add up to their state."""
    for position, expected in enumerate(state_row):
        total = sum(d[position] or 0 for d in districts.values())
        allowed = 1 if position == 1 else 0  # one rupee of rounding on the amount
        if abs(total - (expected or 0)) > allowed:
            raise ValueError(f"{place}: districts add to {total}, state says {expected}")


def build_rows():
    folder = SOURCE / "aggregated/transaction/country/india/state"
    states = sorted(p.name for p in folder.iterdir() if p.is_dir())
    state_ids = {name: number for number, name in enumerate(states, 1)}
    totals = read_state_totals()
    rows = {name: [] for name in TABLES}
    history = {}  # (state, district) -> {quarter_id: values}

    rows["dim_state"] = [(state_ids[s], title(s)) for s in states]
    rows["dim_quarter"] = [
        (quarter_id(y, q), y, q, f"{y} Q{q}", MONTHS[q - 1], f"{y}-{q * 3 - 2:02d}-01", financial_year(y, q))
        for y, q in QUARTERS
    ]

    for state in states:
        for year, quarter in QUARTERS:
            place = f"country/india/state/{state}/{year}/{quarter}.json"
            key = (state_ids[state], quarter_id(year, quarter))
            count, amount = totals[state, year, quarter]
            users = (read(f"aggregated/user/{place}").get("aggregated") or {}).get("registeredCount")
            merchants = (read(f"aggregated/merchant/{place}").get("aggregated") or {}).get("registeredCount")
            rows["fact_state_quarter"].append((*key, count, round(amount, 2), users, merchants))

            for category in read(f"aggregated/transaction/{place}")["transactionData"]:
                rows["fact_state_category"].append(
                    (*key, category["name"], category["paymentInstruments"][0]["count"]))

            districts = read_districts(place)
            check_totals(place, districts, (count, amount, users, merchants))
            for name, values in districts.items():
                history.setdefault((state, name), {})[key[1]] = values

    for number, (state, name) in enumerate(sorted(history), 1):
        rows["dim_district"].append((number, state_ids[state], clean_district(name), name))
        for quarter, values in sorted(history[state, name].items()):
            rows["fact_district_quarter"].append((number, quarter, *values))
    return rows


# ---------- Write the SQL file ----------

def write_sql(rows):
    OUTPUT.parent.mkdir(exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write("-- PhonePe Pulse, Q1 2018 to Q3 2026. Source: github.com/PhonePe/pulse (CDLA-Permissive-2.0)\n"
                '-- Creates schema "pulse" with 6 tables. Re-running it rebuilds only that schema.\n'
                "BEGIN;\nDROP SCHEMA IF EXISTS pulse CASCADE;\nCREATE SCHEMA pulse;\nSET LOCAL search_path TO pulse;\n")
        for table, columns in TABLES.items():
            f.write(f"\nCREATE TABLE {table} ({columns});\n")
            for start in range(0, len(rows[table]), 1000):
                batch = rows[table][start:start + 1000]
                values = ",\n".join("(" + ",".join(map(sql_value, row)) + ")" for row in batch)
                f.write(f"INSERT INTO {table} VALUES\n{values};\n")
        f.write("\n")
        for table in ("fact_state_quarter", "fact_district_quarter"):
            for column in ("registered_users", "registered_merchants"):
                f.write(f"COMMENT ON COLUMN {table}.{column} IS 'Running total to date. Never SUM across quarters.';\n")
        f.write("COMMIT;\n")


if __name__ == "__main__":
    all_rows = build_rows()
    write_sql(all_rows)
    for table, table_rows in all_rows.items():
        print(f"{table}: {len(table_rows):,} rows")
