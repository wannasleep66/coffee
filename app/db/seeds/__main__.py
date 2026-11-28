import argparse
import asyncio
import sys

from app.db.seeds import SEEDS, apply_seed


def main() -> None:
    parser = argparse.ArgumentParser(description="Сиды базы coffee")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true", help="показать список сидов")
    action.add_argument("name", nargs="?", choices=sorted(SEEDS), help="имя сида")
    args = parser.parse_args()
    if args.list:
        for name, seed in sorted(SEEDS.items()):
            sys.stdout.write(f"{name} — {seed.description}\n")
        return
    applied = asyncio.run(apply_seed(SEEDS[args.name]))
    status = "применён" if applied else "пропущен"
    sys.stdout.write(f"{args.name}: {status}\n")


if __name__ == "__main__":
    main()
