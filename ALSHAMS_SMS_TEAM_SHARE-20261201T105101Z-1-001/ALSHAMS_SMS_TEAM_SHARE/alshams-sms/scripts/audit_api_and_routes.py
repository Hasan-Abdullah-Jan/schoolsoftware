import re
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.main import app

def run_api_audit():
    fastapi_routes = []
    for route in app.routes:
        methods = getattr(route, "methods", None)
        path = getattr(route, "path", None)
        if path and methods:
            fastapi_routes.append((list(methods), path))

    print(f"Total FastAPI routes registered: {len(fastapi_routes)}")

    with open("app/static/app.js", "r", encoding="utf-8") as f:
        js_content = f.read()

    api_calls = re.findall(r'api\(\s*[`"\']([^`"\'?]+)', js_content)
    unique_calls = sorted(list(set(api_calls)))
    print(f"Total unique frontend API paths called: {len(unique_calls)}")

    unmatched = []
    matched_count = 0
    for call in unique_calls:
        norm_call = re.sub(r'\$\{[^}]+\}', '{param}', call)
        matched = False
        for methods, fpath in fastapi_routes:
            norm_fpath = re.sub(r'\{[^}]+\}', '{param}', fpath)
            if norm_call == norm_fpath:
                matched = True
                break
            
            call_regex = re.escape(norm_call).replace(r'\{param\}', r'[^/]+')
            fpath_regex = re.escape(norm_fpath).replace(r'\{param\}', r'[^/]+')
            if re.match(f"^{fpath_regex}$", call) or re.match(f"^{call_regex}$", fpath):
                matched = True
                break

        if matched:
            matched_count += 1
        else:
            unmatched.append(call)

    print("\n--- Frontend-to-Backend API Coverage Audit ---")
    print(f"Matched Endpoints: {matched_count}/{len(unique_calls)}")
    if unmatched:
        print(f"POTENTIAL UNMATCHED ({len(unmatched)}):")
        for u in unmatched:
            print(f"  [UNMATCHED] {u}")
    else:
        print("PERFECT: 100% of frontend API calls correspond to active backend endpoints!")

    # Check for database health
    print("\n--- Database Table Health Audit ---")
    from app.core.database import SessionLocal, engine
    from sqlalchemy import inspect
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    print(f"Total Database Tables Found: {len(tables)}")
    for t in sorted(tables):
        col_count = len(inspector.get_columns(t))
        print(f"  Table: {t:<25} ({col_count} columns)")

if __name__ == "__main__":
    run_api_audit()
