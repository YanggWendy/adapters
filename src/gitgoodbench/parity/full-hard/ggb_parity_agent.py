"""Harbor agent of the GitGoodBench parity run on hard Full tasks.

``ParityMiniSweAgent`` is Harbor's mini-swe-agent agent with two changes,
both of which the reference harness on the original side makes as well:

* every distribution of the agent's toolchain is pinned to
  ``agent-toolchain.requirements.txt`` and checked after the installation
  (Harbor installs litellm without a version);
* the task is given to mini-swe-agent in a config file (``run.task``) instead
  of ``--task=<text>``. One command line argument holds at most 128 KB on
  Linux and two prompts of the sample are longer.

With ``capture=True`` no model is called: mini-swe-agent runs with its
deterministic test model, whose first command runs the two collectors next to
this file and whose second one submits. The collectors see what a command of
the agent sees, and the trajectory shows the prompt the agent received.

Use it with ``import_path: ggb_parity_agent:ParityMiniSweAgent`` and this
directory on ``PYTHONPATH``.
"""
import hashlib
import json
import re
import shlex
from pathlib import Path

import yaml
from harbor.agents.installed.mini_swe_agent import MiniSweAgent, MiniSweAgentOptions
from pydantic import Field

_HERE = Path(__file__).resolve().parent
_TOOL_PYTHON = "3.12.16"
_REQUIREMENTS_SHA256 = "1f855788eae47e20b4abe5e40ff6824b603eb92c9c66e603f00b7f1c774db43a"
_REQUIREMENT = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]*)==([A-Za-z0-9][A-Za-z0-9.!+_-]*)")
_TASK_PLACEHOLDER = "GGB_TASK_IS_IN_THE_CONFIG_FILE"
_REMOTE_DIR = "/tmp/ggb-parity"
_SUBMIT_COMMAND = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
_COLLECTORS = ("collect_task_state.py", "collect_environment.py")


def task_config_yaml(task: str) -> str:
    """A mini-swe-agent config file that holds the task (same function as on the original side)."""
    text = yaml.safe_dump({"run": {"task": task}}, allow_unicode=True)
    if yaml.safe_load(text)["run"]["task"] != task:
        raise ValueError("the task text does not survive the YAML file")
    return text


def deterministic_outputs(commands: list[str]) -> list[dict]:
    """Answers for mini-swe-agent's deterministic test model: one command per step, then submit."""
    return [
        {
            "role": "assistant",
            "content": f"Step {i}.",
            "extra": {"actions": [{"command": command}], "cost": 0.0, "timestamp": 0},
        }
        for i, command in enumerate([*commands, _SUBMIT_COMMAND], start=1)
    ]


def _toolchain() -> tuple[str, dict[str, str]]:
    content = (_HERE / "agent-toolchain.requirements.txt").read_bytes()
    if hashlib.sha256(content).hexdigest() != _REQUIREMENTS_SHA256:
        raise ValueError("agent-toolchain.requirements.txt is not the file of the parity run")
    expected = {}
    for line in content.decode().splitlines():
        match = _REQUIREMENT.fullmatch(line)
        if not match:
            raise ValueError(f"invalid toolchain requirement: {line!r}")
        expected[match.group(1).lower()] = match.group(2)
    return content.decode(), expected


def _verification_script(expected: dict[str, str]) -> str:
    return f"""import importlib.metadata as metadata
import sys
expected = {expected!r}
actual = {{d.metadata.get("Name").lower(): d.version for d in metadata.distributions() if d.metadata.get("Name")}}
if sys.version.split()[0] != {_TOOL_PYTHON!r} or actual != expected:
    missing = sorted(expected.keys() - actual.keys())
    extra = sorted(actual.keys() - expected.keys())
    changed = {{n: (expected[n], actual[n]) for n in expected.keys() & actual.keys() if expected[n] != actual[n]}}
    raise SystemExit(f"agent toolchain differs from the pins: python {{sys.version.split()[0]}}, "
                     f"missing {{missing}}, extra {{extra}}, changed {{changed}}")
print(f"verified Python {_TOOL_PYTHON} and {{len(actual)}} pinned distributions")
"""


class ParityOptions(MiniSweAgentOptions):
    capture: bool = Field(default=False, description="Run the collectors with the deterministic test model.")
    probe_hosts: list[str] = Field(default_factory=list, description="Hosts whose reachability is recorded.")


class ParityMiniSweAgent(MiniSweAgent):
    options_model = ParityOptions
    options: ParityOptions

    def __init__(self, *args, **kwargs):
        if kwargs.get("version") not in (None, "2.4.6"):
            raise ValueError("the parity run uses mini-swe-agent 2.4.6")
        kwargs["version"] = "2.4.6"
        super().__init__(*args, **kwargs)
        self._capture = self.options.capture
        self._probe_hosts = list(self.options.probe_hosts)

    async def install(self, environment):
        requirements, expected = _toolchain()
        # System packages as Harbor installs them; then Harbor's installation
        # commands with the constraints file added.
        await self.ensure_system_dependencies(environment, ("curl", "bash", "build_tools", "git"))
        await self.exec_as_agent(
            environment,
            command=(
                "set -euo pipefail; "
                "if ! command -v uv >/dev/null 2>&1; then curl -LsSf https://astral.sh/uv/install.sh | sh; fi; "
                'if ! grep -q \'export PATH="$HOME/.local/bin:$PATH"\' "$HOME/.bashrc" 2>/dev/null; then '
                'echo \'export PATH="$HOME/.local/bin:$PATH"\' >> "$HOME/.bashrc"; fi; '
                'if [ -f "$HOME/.local/bin/env" ]; then source "$HOME/.local/bin/env"; fi; '
                'export PATH="$HOME/.local/bin:$PATH"; '
                "constraints=$(mktemp /tmp/ggb-toolchain.XXXXXXXX); "
                "trap 'rm -f -- \"$constraints\"' EXIT; "
                f"printf '%s' {shlex.quote(requirements)} > \"$constraints\"; "
                f"uv python install {_TOOL_PYTHON}; "
                f'uv tool install --force --python {_TOOL_PYTHON} --constraints "$constraints" '
                "'mini-swe-agent==2.4.6' --with 'litellm[mcp]==1.111.0' --with orjson --with fastapi; "
                "mini-swe-agent --help >/dev/null; "
                '"$(uv tool dir)/mini-swe-agent/bin/python" -c ' + shlex.quote(_verification_script(expected))
            ),
        )

    def _capture_command(self) -> str:
        probes = "".join(f" --probe-host {shlex.quote(host)}" for host in self._probe_hosts)
        return (
            f"python3 {_REMOTE_DIR}/collect_task_state.py . --output /logs/agent/task-state.json"
            f" && python3 {_REMOTE_DIR}/collect_environment.py{probes}"
            " --output /logs/agent/environment.json && echo captured"
        )

    async def run(self, instruction, environment, context):
        await self.exec_as_agent(environment, command=f"mkdir -p {_REMOTE_DIR}")
        await self._upload_config_text(
            environment,
            content=task_config_yaml(instruction),
            remote_path=f"{_REMOTE_DIR}/task.yaml",
            filename="task.yaml",
        )
        if self._capture:
            for name in _COLLECTORS:
                await environment.upload_file(_HERE / name, f"{_REMOTE_DIR}/{name}")
        # Harbor builds the command; exec_as_agent below swaps the placeholder
        # for the config file.
        await super().run(_TASK_PLACEHOLDER, environment, context)

    async def exec_as_agent(self, environment, command, env=None, cwd=None, timeout_sec=None):
        task_flag = f"--task={_TASK_PLACEHOLDER} "
        if task_flag in command:
            if command.count(task_flag) != 1 or command.count("--exit-immediately ") != 1:
                raise ValueError("unexpected mini-swe-agent command")
            flags = f"-c {_REMOTE_DIR}/task.yaml "
            if self._capture:
                outputs = json.dumps(deterministic_outputs([self._capture_command()]))
                flags += (
                    "-c model.model_class=deterministic -c environment.timeout=900 "
                    f"-c {shlex.quote('model.outputs=' + outputs)} "
                )
            command = command.replace(task_flag, "").replace("--exit-immediately ", flags + "--exit-immediately ")
        return await super().exec_as_agent(environment, command, env=env, cwd=cwd, timeout_sec=timeout_sec)
