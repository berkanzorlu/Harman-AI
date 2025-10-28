"""Command abstractions for the Harman AI desktop assistant."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Mapping, MutableMapping, Optional


CommandHandler = Callable[["CommandContext"], str]


@dataclass
class Command:
    """Represents a single executable command.

    Attributes
    ----------
    name:
        Unique identifier of the command. Case insensitive.
    description:
        Human readable description of the command.
    handler:
        Callable that receives the :class:`CommandContext` and returns a
        response string that can be relayed to the user.
    aliases:
        Optional alternative names pointing to the same command.
    """

    name: str
    description: str
    handler: CommandHandler
    aliases: tuple[str, ...] = field(default_factory=tuple)

    def matches(self, query: str) -> bool:
        """Return ``True`` if the query matches the command name or any alias."""

        lowered = query.strip().lower()
        return lowered == self.name.lower() or lowered in {alias.lower() for alias in self.aliases}


class CommandRegistry:
    """Stores command definitions and resolves lookups."""

    def __init__(self) -> None:
        self._commands: MutableMapping[str, Command] = {}

    def register(self, command: Command) -> None:
        key = command.name.lower()
        self._commands[key] = command
        for alias in command.aliases:
            self._commands[alias.lower()] = command

    def resolve(self, name: str) -> Optional[Command]:
        return self._commands.get(name.lower())

    def all(self) -> Iterable[Command]:
        # dict preserves insertion order in Python 3.7+
        seen: set[int] = set()
        for command in self._commands.values():
            if id(command) in seen:
                continue
            seen.add(id(command))
            yield command


class CommandContext:
    """Carries runtime information needed by command handlers."""

    def __init__(self, text: str, params: Optional[Mapping[str, str]] = None):
        self.text = text
        self.params = dict(params or {})
        self.data: dict[str, object] = {}

    def with_param(self, key: str, value: str) -> "CommandContext":
        self.params[key] = value
        return self

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        return self.params.get(key, default)

