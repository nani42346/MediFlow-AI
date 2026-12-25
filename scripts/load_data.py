"""Load the 14 CSV datasets and the policy register into SQLite.

    python scripts/load_data.py
"""
import _path  # noqa: F401
from app.services.data_service import load_all
from app.services.database import session_scope
from app.services.policy_service import sync_policies

if __name__ == "__main__":
    result = load_all()
    for table, count in result["counts"].items():
        print(f"  {table:24s}{count:>7,} rows")
    print("Data-quality findings:")
    for i in result["issues"]:
        print(f"  - {i['dataset']}: {i['issue']} ({i['count']}). {i['action']}.")
    with session_scope() as s:
        print(f"  {'policies':24s}{sync_policies(s):>7,} versions")
    print(f"Data clock: {result['as_of']}")
