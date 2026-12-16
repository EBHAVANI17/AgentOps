
from dataclasses import dataclass
from threading import RLock
from typing import Callable

from pydantic import BaseModel

from app.tools.contracts import ToolContract


ToolHandler = Callable[[BaseModel], object]


@dataclass(frozen=True, slots=True)
class RegisteredTool:
    """
    A trusted association between a tool contract and its implementation.
    """

    contract: ToolContract
    handler: ToolHandler


class ToolAlreadyRegisteredError(Exception):
    pass


class ToolNotFoundError(Exception):
    pass


class ToolRegistry:
    """
    Central catalogue of approved executable capabilities.

    Registration is controlled by application code.
    LLM-generated tool requests cannot modify this registry.
    """

    def __init__(self) -> None:
        self._tools: dict[tuple[str, str], RegisteredTool] = {}
        self._lock = RLock()

    def register(
        self,
        contract: ToolContract,
        handler: ToolHandler,
    ) -> None:
        if not isinstance(contract, ToolContract):
            raise TypeError("A valid ToolContract is required.")

        if not callable(handler):
            raise TypeError("Tool handler must be callable.")

        key = (contract.name, contract.version)

        with self._lock:
            if key in self._tools:
                raise ToolAlreadyRegisteredError(
                    f"Tool {contract.name}@{contract.version} "
                    "is already registered."
                )

            self._tools[key] = RegisteredTool(
                contract=contract,
                handler=handler,
            )

    def resolve(
        self,
        name: str,
        version: str,
    ) -> RegisteredTool:
        """
        Resolve an exact tool name and version.

        Exact version resolution avoids silently changing the
        implementation used by an existing agent.
        """

        key = (name, version)

        with self._lock:
            registered_tool = self._tools.get(key)

        if registered_tool is None:
            raise ToolNotFoundError(
                f"Tool {name}@{version} is not registered."
            )

        return registered_tool

    def list_contracts(self) -> tuple[ToolContract, ...]:
        """
        Return a stable snapshot of registered contracts.
        """

        with self._lock:
            tools = tuple(self._tools.values())

        return tuple(
            sorted(
                (tool.contract for tool in tools),
                key=lambda contract: (
                    contract.name,
                    contract.version,
                ),
            )
        )

    def contains(
        self,
        name: str,
        version: str,
    ) -> bool:
        with self._lock:
            return (name, version) in self._tools

    def __len__(self) -> int:
        with self._lock:
            return len(self._tools)
