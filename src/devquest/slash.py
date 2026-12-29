"""Suggestions while typing a slash command, with what each one does."""

from prompt_toolkit.completion import Completer, Completion


class Slash(Completer):
    """`commands` maps each command to a short description; `values` lists its arguments."""

    def __init__(self, commands: dict[str, str], values: dict[str, tuple] | None = None):
        self.commands = commands
        self.values = values or {}

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor
        if not text.startswith("/"):  # ordinary writing is left alone
            return
        command, space, typed = text.partition(" ")
        if space:
            for value in self.values.get(command, ()):
                if value.startswith(typed):
                    yield Completion(value, start_position=-len(typed))
            return
        for name, about in self.commands.items():
            if name.startswith(command):
                yield Completion(name, start_position=-len(command), display_meta=about)
