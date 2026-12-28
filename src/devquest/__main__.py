"""Entry point."""


def main() -> None:
    import sys

    if sys.argv[1:] == ["statusline"]:
        from devquest.statusline import main as statusline

        statusline()
        return
    from devquest.cli import run

    run()


if __name__ == "__main__":
    main()
