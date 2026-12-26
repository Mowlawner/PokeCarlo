"""Print the policy tag table (usernames read `<team> <tag> <token>`): python benchmarks/policy_tags.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from teamfinder import battle, names  # noqa: E402

print("| tag | policy |\n| --- | --- |")
for k in battle.POLICIES:
    print(f"| `{names.policy_tag(k)}` | `{k}` |")
