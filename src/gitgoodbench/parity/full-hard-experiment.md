# Parity run on hard Full tasks

A second parity experiment, asked for in the review of the adapter PR: 120 tasks of GitGoodBench Full, all from samples the dataset labels `hard`, 3 runs per side. Agent, model, judge and limits are those of the [Lite experiment](README.md): mini-swe-agent 2.4.6 with litellm 1.111.0, `deepseek-v4.1-flash` for the agent and the judge, a 30 minute agent limit, Harbor 0.27.0 on Daytona. The tasks are part of `jetbrains/gitgoodbench`, the proposed Full dataset.

## Result

Solved tasks per run and mean solve rate (`results/mswea-deepseek-v4.1-flash-full-hard-summary.json`):

| Scenario | Tasks | Side | Run 1 | Run 2 | Run 3 | Mean ± sample SEM (%) |
|----------|-------|------|-------|-------|-------|-----------------------|
| Merge | 40 | Original | 7 | 6 | 6 | 15.83 ± 0.83 |
| | | Harbor | 7 | 7 | 8 | 18.33 ± 0.83 |
| Interactive rebase | 40 | Original | 27 | 25 | 25 | 64.17 ± 1.67 |
| | | Harbor | 25 | 25 | 23 | 60.83 ± 1.67 |
| Iterative committing | 40 | Original | 17 | 21 | 17 | 45.83 ± 3.33 |
| | | Harbor | 19 | 19 | 17 | 45.83 ± 1.67 |
| All | 120 | Original | 51 = 42.50% | 52 = 43.33% | 48 = 40.00% | **41.94 ± 1.00** |
| | | Harbor | 51 = 42.50% | 51 = 42.50% | 48 = 40.00% | **41.67 ± 0.83** |

The run ranges overlap overall (40.00–43.33 vs 40.00–42.50) and in iterative committing. In merge and in interactive rebase they share one value: 7 solved tasks (17.5%) and 25 solved tasks (62.5%). Over the three runs Harbor solved 22 merge runs and the original side 19; in interactive rebase it is 73 and 77.

Per task, 87 of the 120 have the same number of solved runs on both sides and 116 differ by at most one run. No task is solved in every run of one side and in none of the other. The four that differ by two runs or more are judge-scored, and all 24 of their runs were judged:

| Task | Original | Harbor |
|------|----------|--------|
| `netbox-community-netbox-file-commit-chain-0002-chunk` | 1 of 3 | 3 of 3 |
| `stackstorm-st2-file-commit-chain-0000-chunk` | 1 of 3 | 3 of 3 |
| `spongepowered-spongeapi-file-commit-chain-0000-chunk` | 3 of 3 | 1 of 3 |
| `pycord-development-pycord-file-commit-chain-0058-rebase` | 2 of 3 | 0 of 3 |

No run reached the time limit. The agent took 14.7 steps per run on average on both sides; the median agent time is 90 s on the original side and 89 s on Harbor. All 720 agent runs report `deepseek-v4-1-flash-261017`, and every judged run on both sides records the same id as the only one that served its judge requests.

The Harbor numbers include the verdicts of four runs that were graded again after a verifier fix, see [Verifier fix](#verifier-fix).

## Sample

120 tasks from `JetBrains/git_good_bench` at revision `09ea69b`: 40 merge samples and 40 `file_commit_chain` samples, each of which gives an interactive rebase and an iterative committing task. The ids are in [`full-hard/task-ids.txt`](full-hard/task-ids.txt), and [`full-hard/select_sample.py`](full-hard/select_sample.py) draws them. The reviewer approved the sample before any run.

* Pool: the 325 samples of Full labelled `hard`, without the 3 the adapter excludes and without 2 whose commits Lite covers (`kotlin_dokka_merge_0006` and `autonomousapps_dependency_analysis_gradle_plugin_file_commit_chain_0000`). That leaves 150 merge and 170 `file_commit_chain` samples.
* Draw: per sample type 13 Java, 14 Kotlin and 13 Python samples, one sample per repository. The sorted ids of a language are shuffled with `random.Random(20261130)` and taken in that order.
* Reserves: the next 3 ids of each language and sample type, for a task that cannot be set up. None was needed.

## Setup, compared with the Lite experiment

The Harbor side runs the adapter as it is in the PR. The original side was changed to give the agent the conditions of the Harbor task: same image base and tools, same limits, agent inside the container, repository on a Linux filesystem. The scenario setup of the original harness and its `Evaluator` are unchanged.

| | Lite experiment | This experiment |
|---|-----------------|-----------------|
| Tasks | 178 Lite tasks, generated at adapter `e3938d7` | 120 tasks of `--split full`, generated at adapter `fdf440d` |
| Reference harness | `6c6b90f`, then `7ea9315` | `7cc0a5e` with [`reference-harness-parity-environment.patch`](reference-harness-parity-environment.patch) |
| How the task reaches mini-swe-agent, both sides | `--task=<text>` | a config file (`run.task`). The two prompts of `apache-groovy-file-commit-chain-0000` are 207 KB and 480 KB, and one command line argument holds 128 KB on Linux |
| Agent toolchain | mini-swe-agent and litellm pinned on the original side; litellm not pinned on Harbor (the runs got 1.111.0) | every distribution pinned to [`full-hard/agent-toolchain.requirements.txt`](full-hard/agent-toolchain.requirements.txt) and checked after the installation, on both sides, with Python 3.12.16 |
| Harbor agent | Harbor's mini-swe-agent agent | [`full-hard/ggb_parity_agent.py`](full-hard/ggb_parity_agent.py), a subclass of it with the two changes above |
| Harbor jobs | one job with `n_attempts: 3` | one job per run |
| Original side: host | macOS on arm64 with Docker Desktop; the clone bind-mounted from a case-sensitive macOS volume | one Daytona sandbox per worker with Docker 28.3.3 on x86_64; the clone on the sandbox's Linux filesystem |
| Original side: scenario image | `ubuntu:24.04`: Git 2.43, no Python | `python:3.12-slim-bookworm`, the base of the Harbor task images, with the same packages and Git settings: Git 2.39.5, Python 3.12.16, no Git LFS |
| Original side: where the agent runs | on the host, every command through `docker exec` | inside the scenario container, installed with Harbor's installation commands |
| Original side: limits of the container | none | 2 CPUs, 4 GB memory, 16,384 processes |
| Original side: network while the agent works | container detached from its networks; model calls go through the host | TCP 443 to the model endpoint, `api.anthropic.com` and `api.openai.com` only, as the allowlist of the Harbor tasks |
| Original side: containers | one per process, reused | a fresh one for every run |
| Abbreviated ids on the original side | as Git chooses in a full clone, up to 10 characters | `core.abbrev=7` while the scenario is set up and the prompt is built |
| Judge model id | saved only for requests that failed | saved for every request |
| Order | 3 tasks as a check, then three runs started together | a check of all 120 tasks without a model, a pilot of 9 tasks, one full run on each side, then two more |

`--hide-ground-truth` is used as in the Lite experiment.

## What the agent starts from

Before any model call, mini-swe-agent was started on all 120 tasks on both sides with its deterministic test model. Its one command records the repository and the environment as an agent command sees them and then submits. Of the 240 runs:

* **Prompt.** The first user message of every trajectory holds the complete prompt. Between the sides it is byte for byte the same in 118 tasks apart from the repository path (`/usr/code/<repository>` on the original side, `/workspace/repo` on Harbor). In the other 2, `aws-aws-sdk-java-v2-file-commit-chain-0000-rebase` and `thingsboard-thingsboard-file-commit-chain-0001-rebase`, one abbreviated id has 8 characters on the original side.
* **Repository.** Checked-out commit, tree, branch, index, `git status`, staged and unstaged changes, refs, attributes and the commits reachable from the refs are the same in all 120. So are the rebase todo list of the 40 interactive rebase tasks and `file_changes.patch` of the 40 iterative committing tasks.
* **Files.** The working tree is the same in 117 tasks. In both tasks of `apache-groovy-file-commit-chain-0000` five `.bat` files have CRLF line endings on Harbor and LF on the original side; `git status` is clean on both. In `thingsboard-thingsboard-file-commit-chain-0001-chunk` one id in `all_changes.patch` has 8 characters on the original side.
* **Environment.** The same in all 120: the system packages, Python and Git versions, the Git configuration, every distribution of the agent's toolchain, the CPU and memory limit, the user and shell, and which hosts an agent command can reach (the model endpoint and `api.openai.com`, not `github.com` or `pypi.org`). Different: the kernel release of the host and the number of its CPUs the container sees, the size of the root filesystem (10 GB on Harbor), the `DAYTONA_*` variables of the Harbor sandbox, and the name of the working directory.

The two differences the Lite experiment reports under "Python in the container" and "Rebase on the bind mount" are gone: `python: not found` and `Your local changes to the following files would be overwritten by merge` appear in no run of either side.

What still differs between the sides is what the list above names, where the verifier runs and the scoring differences described for the [Lite experiment](README.md#differences-between-the-two-sides).

## Order of the runs

All on 2026-12-01, UTC: the check without a model (06:03), the pilot (06:16), run 1 on both sides (06:40), run 2 (08:18) and run 3 (08:57). The last trial ended at 10:15.

The pilot ran 9 tasks once per side: 3 merge tasks and 3 `file_commit_chain` samples, one of each language, with both tasks of `apache-groovy-file-commit-chain-0000`. All 18 agents received the complete prompt and submitted. 5 tasks were solved on the original side and 6 on Harbor, one of them after the verifier fix below. The Groovy iterative committing task got no answer from the judge on either side. The pilot runs are not part of the three runs.

## Verifier fix

`alteryx-featuretools-file-commit-chain-0000-rebase` was solved in every run of the original side and scored 0 in every Harbor run, with the reason `The history of current-scenario-branch cannot be shown`.

Git does not write an object that the repository can already read. The agent's repository reads the earlier history of the project from `/opt/scenario/history.git` through Git alternates, so a commit that brings back an earlier state of a file or directory refers to objects stored only there. The verifier gets the agent's `.git` and has the original commits of the scenario, fetched with their depth. The object was in neither, and `git show` failed. The original `Evaluator` runs in the agent's container, where the object can be read.

The verifier now checks that every object of the agent's commits can be read. If one is missing, it fetches the history of the repository from GitHub and reads the commits with it. If the fetch fails, the trial ends with an error and no reward. A history whose objects are all at hand is graded on the same path as before. The merge verifier is not affected: it reads only the commit objects the agent wrote and compares tree ids.

The new check was run, without a model, on the saved repository of every judge-scored Harbor trial: 246 of this experiment (pilot and three runs) and 354 of the Lite experiment. 5 trials of this experiment and 1 of Lite need the earlier history. The 6 were graded again with `harbor trials regrade` on Daytona, once each, and the verdict was taken as it came:

| Trial | Verdict of the run | Graded again |
|-------|--------------------|--------------|
| `alteryx-featuretools-file-commit-chain-0000-rebase`, pilot and runs 1, 2, 3 | 0, the history cannot be shown | 1, the judge preferred the agent's history both times |
| `aws-aws-sdk-java-v2-file-commit-chain-0000-rebase`, run 2 | 0, the history does not lead back to the commit the scenario started from | 0, same reason |
| Lite, `mlflow-mlflow-file-commit-chain-0013-rebase`, one run | 0, same reason | 0, same reason |

In the last two the agent amended the commit the scenario starts from, which is unsolved on both sides. The Lite results do not change. In this experiment the Harbor rate of interactive rebase is 60.83% with the regraded verdicts and was 58.33% before; overall it is 41.67% and was 40.83%. The result file carries both verdicts (`reward`, `reward_before_regrade`), and the trials as the run graded them are kept.

Cost of the fetch, measured in a sandbox with the verifier's resources (1 CPU, 2 GB memory, 10 GB disk) for `aws/aws-sdk-java-v2` and the six repositories of the `file_commit_chain` samples that are largest on GitHub: 1 to 71 seconds, at most 640 MB on disk and a memory peak of 1.1 GB.

## Runs that were repeated

The rules of the Lite experiment, the same on both sides, with a cap: a run is made at most 3 times.

| Reason | Original | Harbor |
|--------|----------|--------|
| The judge returned an empty answer in all 6 attempts | 7 | 11 |
| In flight while the machine that drove Harbor slept | 0 | 30 |

* No run was repeated for a slow time limit, a setup error or a failed sandbox.
* `apache-groovy-file-commit-chain-0000-chunk` got no answer from the judge in all three attempts of run 1 on the original side and of run 3 on Harbor. Both count as unsolved.
* The machine that ran `harbor run` slept from 06:46 to 07:22 UTC, six minutes into run 1, and Daytona removed sandboxes Harbor no longer polled. All 30 trials whose time span overlaps the sleep were set aside, whatever they reported: 15 ended with `DaytonaNotFoundError`, and of the other 15, 6 had reward 1 and 9 reward 0. `harbor jobs resume` made them again. The original side was not affected, because its harness runs inside the Daytona sandboxes.

## Reproduction

Harbor side, from the root of the adapters repository, with `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `JUDGE_MODEL=deepseek-v4.1-flash` set:

```bash
cd src/gitgoodbench
uv run gitgoodbench --split full --output-dir ../../datasets/gitgoodbench-full-hard \
    --task-ids $(cat parity/full-hard/task-ids.txt)
cd ../..

# One run; three runs are three jobs. Replace the host under extra_allowed_hosts with your endpoint's.
PYTHONPATH=src/gitgoodbench/parity/full-hard uvx --from 'harbor[daytona]==0.27.0' harbor run \
    -c src/gitgoodbench/parity/full-hard/run_gitgoodbench_full_hard_parity.yaml --job-name full-hard-run1
```

Original side, as root on a Linux x86_64 host with Docker, once per sample, scenario and run:

```bash
git clone https://github.com/YanggWendy/git-good-bench.git && cd git-good-bench
git checkout 7cc0a5e
git apply <adapters repository>/src/gitgoodbench/parity/reference-harness-parity-environment.patch
docker build -t ggb-parity:1 docker/parity
pip install docker pydantic pyyaml datasets

export GGB_ALLOWED_HOSTS="<host of your endpoint> api.anthropic.com api.openai.com"
python3 -m src.agent_client.run_cli_agent_benchmark --agent mini-swe-agent --agent-in-container \
    --model openai/deepseek-v4.1-flash --image ggb-parity:1 --dataset JetBrains/git_good_bench \
    --sample-ids <sample id> --scenario-types <merge|rebase|chunk> --runs 1 --run-index <1|2|3> \
    --run-name <name> --hide-ground-truth --no-git-lfs \
    --container-cpus 2 --container-memory 4g --container-pids-limit 16384 --setup-git-abbrev 7 \
    --agent-timeout 1800 --agent-phase-hook docker/parity/agent_phase_hook.sh
```

The runs made each of these calls in a Daytona sandbox (image `docker:28.3.3-dind`, 4 CPUs, 8 GB memory, 10 GB disk), 16 sandboxes at a time, driven by `tools/orig_orchestrator.py` of the artifacts. They read the rows of the sample from a local export of the dataset at `09ea69b` (`--dataset-path`, `sample/dataset-rows.jsonl` of the artifacts).

Check without a model: in the job file add `capture: true` under the agent's `kwargs` and disable the verifier; add `--capture --skip-evaluation` to the harness call. `tools/compare_capture.py` of the artifacts compares the two sides.

## Files

In this folder:

* `results/mswea-deepseek-v4.1-flash-full-hard-original-side.jsonl` and `results/mswea-deepseek-v4.1-flash-full-hard-harbor-daytona.jsonl`: one record per run
* `results/mswea-deepseek-v4.1-flash-full-hard-summary.json`: the table above, the regraded runs and the repeated runs
* `full-hard/`: the task ids and the script that draws them, the Harbor agent with its pinned toolchain and collectors, and the job file
* `reference-harness-parity-environment.patch`: the changes to the reference harness

In the artifact repository under [`full_hard_parity/`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/b46d689593dae35063c74f301e263a0ed1a62851/adapters/gitgoodbench/full_hard_parity) at revision `b46d689`: the trajectories of both sides, the final repository of every Harbor trial, the captures of the check without a model with their comparison, the repeated, interrupted and regraded trials, and the scripts that drove both sides and made the summary.
