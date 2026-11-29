import argparse
import asyncio
import sys

from app.db.seeds import SEEDS, apply_seeds


def main() -> None:
    parser = argparse.ArgumentParser(description="Сиды базы coffee")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--list", action="store_true", help="показать список сидов")
    action.add_argument("name", nargs="?", choices=sorted(SEEDS), help="имя сида")
    args = parser.parse_args()
    if args.list:
        for name, seed in sorted(SEEDS.items()):
            sys.stdout.write(f"{name} — {seed.description}\n")
        return
    names = [args.name] if args.name else list(SEEDS)
    results = asyncio.run(apply_seeds(*(SEEDS[name] for name in names)))
    for name, applied in zip(names, results, strict=True):
        status = "применён" if applied else "пропущен"
        sys.stdout.write(f"{name}: {status}\n")


if __name__ == "__main__":
    main()
