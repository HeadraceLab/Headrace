"""
Headrace usage example
"""

from pathlib import Path

from headrace import Headrace

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main():
    # 1. Create a Headrace instance
    guard = Headrace(str(PROJECT_ROOT))
    print("=== Headrace example ===\n")
    _scan(guard)
    _check_new_code(guard)
    _suggest(guard)
    _check_file(guard)


def _scan(guard):
    # 2. Scan the project
    print("1. Scan the project structure")
    project_map = guard.scan_project()
    print(f"   Files: {len(project_map.get('files', []))}")
    print(f"   Functions: {len(project_map.get('functions', {}))}")
    print(f"   Classes: {len(project_map.get('classes', {}))}")
    print()


def _check_new_code(guard):
    # 3. Check new code
    print("2. Check new code (naming conventions)")
    bad_code = """
def getUserData(userId):
    return db.query(User).filter_by(id=userId).first()
"""
    result = guard.check_new_code("src/services/user.py", bad_code)
    print(f"   Result: {result.summary}")
    for v in result.violations:
        print(f"   - [{v.severity}] {v.message}")
    print()
    
    # 4. Check well-written code
    print("3. Check new code (follows the conventions)")
    good_code = """
def get_user_data(user_id: int) -> dict:
    \"\"\"Fetch user data\"\"\"
    return db.query(User).filter_by(id=user_id).first()
"""
    result = guard.check_new_code("src/services/user.py", good_code)
    print(f"   Result: {result.summary}")
    print()


def _suggest(guard):
    # 5. Suggest refactoring
    print("4. Suggested refactoring targets")
    suggestions = guard.suggest_refactoring()
    if suggestions:
        for s in suggestions[:3]:
            print(f"   - {s['type']}: {s['suggestion']}")
    else:
        print("   No issues that need refactoring")
    print()


def _check_file(guard):
    # 6. Analyze the architecture
    print("5. Architecture analysis")
    arch = guard.check_file("src/headrace/guard.py")
    print(f"   Risk score: {arch.risk_score}/100")
    print(f"   Result: {arch.summary}")


if __name__ == "__main__":
    main()
