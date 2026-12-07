from dataclasses import dataclass
from typing import Protocol


@dataclass
class Result:
    allowed: bool
    status: int | None
    body: str


class Adapter(Protocol):
    def read(self, tenant: str, resource_id: str) -> Result: ...
    def write(self, tenant: str, resource_id: str, data: dict) -> Result: ...
    def delete(self, tenant: str, resource_id: str) -> Result: ...