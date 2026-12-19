from dotenv import load_dotenv

from .cli import cli


def main() -> None:
    load_dotenv()
    cli()


__all__ = ["cli", "main"]
