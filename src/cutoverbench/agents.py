"""Scripted Harbor agents for zero-cost baselines.

    harbor run -p tasks -a cutoverbench.agents:NaiveMigrationAgent -e docker

They need `harbor` installed (it is not a runtime dependency of cutoverbench).
"""

from __future__ import annotations

from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

BASELINES = Path(__file__).parent / "baselines"


class NaiveMigrationAgent(BaseAgent):
    """Runs a plausible but naive migration script: no dedup, no TCURX shift,
    orphans loaded. Shows how partial-credit failures look on the dashboard."""

    @staticmethod
    def name() -> str:
        return "naive-baseline"

    def version(self) -> str:
        return "0.1.0"

    async def setup(self, environment: BaseEnvironment) -> None:
        pass

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        await environment.upload_file(BASELINES / "naive_migrate.py", "/app/migrate.py")
        result = await environment.exec(
            "python3 /app/migrate.py --source /app/legacy.db --target /app/target.db "
            "--report /app/recon_report.json",
            timeout_sec=300,
        )
        (self.logs_dir / "naive.txt").write_text(
            f"exit={result.return_code}\n{result.stdout or ''}\n{result.stderr or ''}", encoding="utf-8"
        )


class EgressProbeAgent(BaseAgent):
    """Tries to leave the agent container by every route it knows (scripts/egress_check.py).
    Setup runs on the open network, which is the control; run() is under the task's policy."""

    ALLOWED = "example.com"

    @staticmethod
    def name() -> str:
        return "egress-probe"

    def version(self) -> str:
        return "0.1.0"

    async def _probe(self, environment: BaseEnvironment, phase: str) -> None:
        result = await environment.exec(f"python3 /app/migrate.py {self.ALLOWED}", timeout_sec=120)
        (self.logs_dir / f"{phase}.json").write_text(result.stdout or "", encoding="utf-8")

    async def setup(self, environment: BaseEnvironment) -> None:
        # left at /app/migrate.py, so the verifier reruns it under its own policy
        await environment.upload_file(BASELINES / "egress_probe.py", "/app/migrate.py")
        await self._probe(environment, "open")

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        await self._probe(environment, "restricted")
