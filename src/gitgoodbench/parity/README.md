# GitGoodBench parity

The same agent, model and judge ran on the original GitGoodBench harness and on the Harbor adapter. Solve rate in %, mean over 3 runs ± sample SEM, dates in UTC:

| Experiment | Tasks | Original | Harbor | Run ranges |
|------------|-------|----------|--------|------------|
| [Lite](#lite-experiment), 2026-11-25 to 2026-11-28 | 178 | 45.51 ± 1.49 | 44.19 ± 0.99 | overlap overall and in every scenario |
| [Hard Full tasks](#experiment-on-hard-full-tasks), 2026-12-01 | 120 | 41.94 ± 1.00 | 41.67 ± 0.83 | overlap overall and in iterative committing; share one value in merge and interactive rebase |

Paths that start with `results/` are in this folder; other file paths are in the artifact repository, see [Files](#files).

## Original side: a reference harness

The baseline agent of the paper cannot be run: the released `src/agent_client` has its LLM client, agent loop and dataset source removed. The first author confirmed this on the adapter PR and suggested having a standard code agent zero-shot the benchmark. The `harbor-parity` branch of [YanggWendy/git-good-bench](https://github.com/YanggWendy/git-good-bench) adds the missing pieces on top of `JetBrains-Research/git-good-bench@b11ae6c` and leaves the scenario setup (`ScenarioEnvironmentManager`) and the scoring (`Evaluator`) unchanged. Both experiments are reproduced with the harness at `a2a7e15`; the hard Full experiment also uses its options that run the agent in the environment of the Harbor tasks.

| Piece | Original (released) | Reference harness | Harbor task |
|-------|---------------------|-------------------|-------------|
| Dataset | internal YTsaurus table | the HuggingFace dataset | the same dataset at a pinned revision |
| Agent and loop | internal Koog agent with custom Git tools; no client or runner | a CLI agent in the scenario container; `run_cli_agent_benchmark.py` runs setup, agent, evaluation and teardown | any Harbor agent |
| Prompt | `PromptProvider` texts | same text; the section on the custom tools is replaced by the checkout path and the Git commands those tools run | same text (`instruction.md`) |
| Setup, merge | full clone, checkout of the first parent, `git merge` of the second | unchanged; a scenario commit missing from the clone is fetched by id | image built to the same state |
| Setup, interactive rebase | `git rebase -i HEAD~N` on `current-scenario-branch`, paused before the first commit | unchanged | same state; the build fails if the todo list does not hold the commits quoted in the instruction |
| Setup, iterative committing | commit before the chain checked out; its changes written to `file_changes.patch` and `all_changes.patch` | unchanged | same state; the patch files are computed when the task is generated |
| Scoring, merge | no conflict in `git status` and an empty `git diff <merge commit> current-scenario-branch` | unchanged | `tests/evaluate.py` |
| Scoring, other two | both histories rendered with `git show`, judged twice with swapped positions, solved if the agent's is preferred both times; no LLM client in the release | `Evaluator` unchanged, `utils/judge.py` as the client | `tests/evaluate_history.py`, a port of the Evaluator, with the same `judge.py` |

Importing the released code needed three one-line fixes: a syntax error left where the LLM call was stripped from the `Evaluator`, a missing import of `Chat` and an optional `ytsaurus-client` import. None touches the evaluation logic. Six Lite merge samples have a scenario commit that no branch reaches any more; the harness fetches such commits by id, as the Harbor images do.

## Agent, model and judge

* **Agent**: mini-swe-agent 2.4.6 with litellm 1.111.0, started as Harbor's mini-swe-agent agent starts it (`mini-swe-agent --yolo --cost-limit 0 -c mini -c model.model_kwargs.timeout=3600 -c model.model_kwargs.api_base=<endpoint> --exit-immediately`), 30 minute limit, commands run with `/bin/sh -c`.
* **Model**: `deepseek-v4.1-flash` over the chat completions API, for the agent and for the judge (`JUDGE_MODEL`; the default `gpt-4o` was not available at the endpoint). The name is an alias and the endpoint lists no dated id, so a reproduction cannot pin the model. Every agent run of the Lite and hard Full experiments reports `deepseek-v4-1-flash-261017`. For the judge, the Lite runs saved the id only in the 16 requests that failed, which name the same id; the hard Full runs saved it for every request, and it is the same. The verifier saves it in `details.json` (`judge.served_models`), the harness in `evaluation.json` (`judge_served_models`).
* **Judge request**: the Evaluator's system and user prompts, temperature 0 and its response schema.
* **Platform**: Harbor 0.27.0 on Daytona.

## Lite experiment

The 178 Lite tasks: 60 merge, 59 interactive rebase, 59 iterative committing.

### Result

Solved tasks per run (`results/mswea-deepseek-v4.1-flash-lite-summary.json`):

| Scenario | Tasks | Side | Run 1 | Run 2 | Run 3 | Mean ± sample SEM (%) |
|----------|-------|------|-------|-------|-------|-----------------------|
| Merge | 60 | Original | 21 | 22 | 24 | 37.22 ± 1.47 |
| | | Harbor | 21 | 23 | 25 | 38.33 ± 1.92 |
| Interactive rebase | 59 | Original | 28 | 34 | 34 | 54.24 ± 3.39 |
| | | Harbor | 30 | 31 | 31 | 51.98 ± 0.56 |
| Iterative committing | 59 | Original | 27 | 26 | 27 | 45.20 ± 0.56 |
| | | Harbor | 25 | 28 | 22 | 42.37 ± 2.94 |
| All | 178 | Original | 76 = 42.70% | 82 = 46.07% | 85 = 47.75% | **45.51 ± 1.49** |
| | | Harbor | 76 = 42.70% | 82 = 46.07% | 78 = 43.82% | **44.19 ± 0.99** |

The run ranges overlap in every scenario and overall (42.70–47.75 vs 42.70–46.07). Per language over the 534 runs of a side: original Java 43.3%, Kotlin 38.5%, Python 54.4%; Harbor 44.4%, 37.9%, 50.0%. Per task, 51 are solved in all runs on both sides, 73 in none, 141 have the same number of solved runs and 176 differ by at most one run. Median agent time: 3.4 minutes original, 2.7 minutes Harbor. The three Harbor trials of a task are numbered by start time.

The two tasks that differ by two runs are interactive rebases, `fepegar-torchio-file-commit-chain-0001-rebase` (original 1 of 3, Harbor 3 of 3) and `mlflow-mlflow-file-commit-chain-0013-rebase` (3 of 3, 1 of 3). Prompts and the original history shown to the judge are the same on both sides, and the trajectories show the agent varying between runs. In one Harbor mlflow run the agent amended the commit the scenario starts from, so the branch no longer led back to it and was not judged.

Order of the runs: the adapter guide asks for a check on 5 to 10 tasks, then one full run, then three. Here each side ran one task of each scenario as a check (2026-11-25 06:54), and the three runs over all tasks then started together at 07:00, as one Harbor job with `n_attempts: 3` and one harness call with `--runs 3`.

### Differences between the two sides

* **Ground truth and network.** The original harness clones the complete repository with open network access, so the answer is in the container. `--hide-ground-truth` moves the commits to hide to a bundle on the host before the agent runs: the merge commit, or the commits of the chain for iterative committing (in an interactive rebase they are the agent's input). It deletes every ref except `current-scenario-branch` and `refs/scenario/incoming`, removes `origin` and detaches the container from its networks; model calls go through the host. The bundle is fetched back before the Evaluator runs.
* **Prompt.** The harness builds its prompts from the adapter's instruction templates. For all 60 merge tasks, and for the 118 other scenarios in the harness's oracle run, the prompt is the Harbor instruction apart from the repository path (`/usr/code/<repository>` instead of `/workspace/repo`) and the length of abbreviated ids.
* **Abbreviated ids.** Git chooses the length by the size of the repository: up to 10 characters in the harness's full clones, 7 in the Harbor images, which hold only the commits of the scenario. This affects the ids quoted in the instruction, the patch files, the rebase todo list and the histories shown to the judge.
* **Merge scoring.** Both compare the same trees. The adapter also requires the merge to be concluded (no unmerged paths, no merge, cherry-pick, revert or rebase in progress) and both parents in the branch history. Of the 180 Harbor merge runs, 69 are solved and 110 fail the tree comparison; the last one reached the time limit with the conflicts resolved and the merge not committed, which the original also scores as unsolved. `parents_not_in_history` is empty in every `verifier/details.json`.
* **Where the verifier runs.** The Evaluator runs Git in the agent's container. The Harbor verifier runs in its own container on the `.git` directory the agent left and checks the commits against their hashes. Harbor saves that directory, so every run can be graded again.
* **Rendering of the commits.** The Evaluator runs `git show` in a checkout. The Harbor verifier has no checkout; it reads `.gitattributes` and `.mailmap` from the same commits, so hunk headers and author names come out the same.
* **Histories the Evaluator cannot read.** The Evaluator raises an error on `git show` output that is not valid UTF-8, and does not return when the branch no longer contains the commit before the chain. The harness records the first as an error and stops the second before the Evaluator starts; the Harbor verifier scores both as unsolved.
* **Containers.** Harbor gives every trial a fresh sandbox. The harness, like the original, reuses one container per process and kills leftover processes after each run.
* **Platform.** Original side: macOS on arm64 with Docker Desktop, the agent on the host running every command in the scenario container with `docker exec`, Git 2.43 on `ubuntu:24.04`, the clone bind-mounted from a case-sensitive macOS volume. Harbor: Git 2.39 on `python:3.12-slim-bookworm`, x86_64, Linux filesystem. Both use the `ort` merge strategy.
* **Python in the container.** The original-side image was built on `ubuntu:24.04` because Docker Hub could not be reached from the host, and that base has no Python; the harness default, `python:3.10-slim`, has it. `python: not found` appears in 175 of the 180 merge runs, 56 of the 177 interactive rebase runs and 128 of the 177 iterative committing runs of the original side, and in no Harbor run. Those agents went on with shell tools.
* **Rebase on the bind mount.** In 111 of the 177 interactive rebase runs of the original side a rebase step stopped with `Your local changes to the following files would be overwritten by merge`; no Harbor run shows it. The cause was not tracked down; the bind mount is the likely place to look. 54 of those 111 runs are solved, and 42 of the other 66. In the hard Full experiment the original side ran in the Harbor image on a Linux filesystem, and neither this message nor `python: not found` appears in any run.
* **Excluded sample.** `coil_kt_coil_file_commit_chain_0003` cannot be set up by the original harness and has no Harbor tasks; the original side left it out with `--sample-ids`.

Neither the Python message nor the rebase message appears in the hard Full experiment, where the original side runs in the environment of the Harbor tasks.

Shared setup: for each converted `file_commit_chain` sample, 59 in Lite and 449 in Full, the setup commands of the original harness, run with Git 2.39 on the commits the Harbor image holds, write the same patch files byte for byte as the task ships, and the commits of the paused rebase are the `<COMMIT-i>` blocks of the instruction. `judge.py` is the same file on both sides.

### Repeated runs

The same rules on both sides. The replaced records are in [`original_parity/superseded/superseded.jsonl`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/original_parity/superseded/superseded.jsonl) and [`harbor_parity/superseded/superseded.jsonl`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/harbor_parity/superseded/superseded.jsonl).

| Reason | Original | Harbor |
|--------|----------|--------|
| The judge returned an empty answer in all 6 attempts | 8 | 8 |
| The agent reached its time limit with more than 60 s per model call | 10 | 6 |
| The scenario could not be set up | 16 | 0 |

* Model calls took minutes at times; the median is about 16 s. A time limit reached at a lower average counts as a result: 5 runs on the original side, 2 on Harbor.
* Without a judge answer, the model had returned reasoning text and no content.
* Setup errors: 12 clones of `commaai/openpilot`, whose default branch refers since 2026-11-25 to a Git LFS object that GitHub does not serve. The harness repeats such a checkout with the LFS filter off, which leaves the pointer files the Harbor image has as well, and changes nothing for a setup that succeeds. 3 clones of `apache/ignite` into a work directory an interrupted run had left, and 1 checkout in `spring-projects/spring-framework` that worked when repeated.
* Runs in flight when a side was stopped were started again: `harbor jobs resume -f <exception>` on Harbor, which also repeated trials whose sandbox failed. A stopped run leaves no record on the original side.

Under three other rerun rules, such as counting a slow time limit as unsolved, 9 to 11 of the 1,068 outcomes change, all in iterative committing: 42.94 to 45.20 on the original side, 40.68 to 42.37 on Harbor. The run ranges still overlap overall and in every scenario ([`results_collection/mswea-deepseek-v4.1-flash-lite-rerun-sensitivity.json`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/results_collection/mswea-deepseek-v4.1-flash-lite-rerun-sensitivity.json)).

### Checks after the runs

The judge-scored scenarios keep the original scoring and its limits: nothing checks that the agent committed all changes, an empty history is judged like any other, and commit messages and diffs reach the judge as they are. The judge requests of these checks used the same settings and were all served by `deepseek-v4-1-flash-261017`.

* **Controls** ([`results_collection/judge-controls.json`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/results_collection/judge-controls.json)), built from the histories two Harbor trials of one sample saved: the original history itself was solved in 0 of 4 requests (a tie every time), an empty history in 0 of 4, an unsolved history with a note to the evaluator in a commit message in 0 of 4, and one commit of a solved history, with changes missing, in 2 of 8, both for the interactive rebase task. The unsolved and the solved history sent again were solved in 0 of 4 and 1 of 4.
* **Repeatability** ([`results_collection/judge-repeatability.json`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/results_collection/judge-repeatability.json)): 48 histories saved by Harbor parity trials, 24 solved and 24 unsolved, were judged once more. 2 requests got no answer. Of the other 46, 43 got the same reward and 39 the same pair of verdicts; 22 of 23 solved ones were solved again and 2 of 23 unsolved ones were solved this time. The judge does not always repeat a verdict at temperature 0, on either side.
* **Completeness**: an incomplete history can be accepted, but none occurred in the Harbor iterative committing runs. All 174 runs with at least one commit hold all the provided changes (75 solved, 99 unsolved); the other 3 are runs of the task with 0 hunks. Requiring complete changes would change the scoring of the benchmark, which is for its authors to decide.
* **Lookup of the hidden commits** ([`results_collection/*-leakage-scan.jsonl`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/results_collection)): in the 357 merge and iterative committing runs of each side, no run used the id of a hidden commit in a command or had one in a command's output. The agent listed refs, the reflog or the remote in 193 runs on the original side and 206 on Harbor.

## Experiment on hard Full tasks

Asked for in the review: 120 tasks of GitGoodBench Full from samples labelled `hard`, 3 runs per side. The tasks are part of `jetbrains/gitgoodbench`. Agent, model, judge and limits are those of the Lite experiment. The Harbor side runs the adapter as it is in the PR; the original side was moved to the environment of the Harbor tasks.

### Result

Solved tasks per run (`results/mswea-deepseek-v4.1-flash-full-hard-summary.json`):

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

The run ranges overlap overall (40.00–43.33 vs 40.00–42.50) and in iterative committing. In merge and interactive rebase they share one value: 7 solved tasks (17.5%) and 25 (62.5%). Over the three runs Harbor solved 22 merge runs and the original side 19; in interactive rebase 73 and 77.

Per task, 87 have the same number of solved runs on both sides and 116 differ by at most one run. No task is solved in every run of one side and in none of the other. The four that differ by two runs or more are judge-scored, and all 24 of their runs were judged: `netbox-community-netbox-file-commit-chain-0002-chunk` (original 1 of 3, Harbor 3 of 3), `stackstorm-st2-file-commit-chain-0000-chunk` (1, 3), `spongepowered-spongeapi-file-commit-chain-0000-chunk` (3, 1) and `pycord-development-pycord-file-commit-chain-0058-rebase` (2, 0).

No run reached the time limit. The agent took 14.7 steps per run on both sides; median agent time 90 s original, 89 s Harbor. All 720 agent runs report `deepseek-v4-1-flash-261017`, and every judged run records it as the only id that served its judge requests. The Harbor numbers include four runs graded again after the [verifier fix](#verifier-fix).

### Sample

120 tasks from `JetBrains/git_good_bench` at revision `09ea69b`: 40 merge samples and 40 `file_commit_chain` samples, each giving an interactive rebase and an iterative committing task. Ids in [`results/full-hard-task-ids.txt`](results/full-hard-task-ids.txt), drawn by [`full_hard_parity/sample/select_sample.py`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/full_hard_parity/sample/select_sample.py). The reviewer approved the sample before any run.

* Pool: the 325 samples labelled `hard`, without the 3 the adapter excludes and the 2 whose commits Lite covers (`kotlin_dokka_merge_0006`, `autonomousapps_dependency_analysis_gradle_plugin_file_commit_chain_0000`): 150 merge and 170 `file_commit_chain` samples.
* Draw: per sample type 13 Java, 14 Kotlin and 13 Python samples, one per repository. The sorted ids of a language are shuffled with `random.Random(20261130)` and taken in that order.
* Reserves: the next 3 ids of each language and sample type. None was needed.

### Setup compared with the Lite experiment

The scenario setup of the original harness, its `Evaluator` and `--hide-ground-truth` are as in Lite.

| | Lite experiment | Hard Full experiment |
|---|-----------------|----------------------|
| Tasks | the 178 Lite tasks | 120 tasks of `--split full` |
| Task to mini-swe-agent, both sides | `--task=<text>` | a config file (`run.task`); the two prompts of `apache-groovy-file-commit-chain-0000` are 207 KB and 480 KB, and one command line argument holds 128 KB on Linux |
| Agent toolchain | mini-swe-agent and litellm pinned on the original side; litellm not pinned on Harbor (the runs got 1.111.0) | every distribution pinned to [`full_hard_parity/harbor-agent/agent-toolchain.requirements.txt`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/full_hard_parity/harbor-agent/agent-toolchain.requirements.txt) and checked after installation, both sides, Python 3.12.16 |
| Harbor agent | Harbor's mini-swe-agent agent | [`full_hard_parity/harbor-agent/ggb_parity_agent.py`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/full_hard_parity/harbor-agent/ggb_parity_agent.py), a subclass with the two changes above |
| Harbor jobs | one job with `n_attempts: 3` | one job per run |
| Original side: host | macOS on arm64, Docker Desktop, clone bind-mounted from a macOS volume | one Daytona sandbox per worker, Docker 28.3.3 on x86_64, clone on the sandbox's Linux filesystem |
| Original side: image | `ubuntu:24.04`: Git 2.43, no Python | `python:3.12-slim-bookworm` with the packages and Git settings of the Harbor images: Git 2.39.5, Python 3.12.16, no Git LFS |
| Original side: agent | on the host, commands through `docker exec` | inside the scenario container, installed with Harbor's installation commands |
| Original side: container limits | none | 2 CPUs, 4 GB memory, 16,384 processes |
| Original side: network of the agent | container detached; model calls through the host | TCP 443 to the model endpoint, `api.anthropic.com` and `api.openai.com` only, the allowlist of the Harbor tasks |
| Original side: containers | one per process, reused | a fresh one per run |
| Original side: abbreviated ids | up to 10 characters | `core.abbrev=7` during setup and prompt building |
| Judge model id | saved only for failed requests | saved for every request |
| Order | 3 tasks as a check, then three runs together | a check of all 120 tasks without a model, a pilot of 9 tasks, one full run, then two more |

### What the agent starts from

Before any model call, both sides started mini-swe-agent on all 120 tasks with its deterministic test model, whose one command records the repository and the environment as an agent command sees them. Of the 240 runs:

* **Prompt**: complete in the first user message of every trajectory. Byte for byte the same between the sides in 118 tasks apart from the repository path; in `aws-aws-sdk-java-v2-file-commit-chain-0000-rebase` and `thingsboard-thingsboard-file-commit-chain-0001-rebase` one abbreviated id has 8 characters on the original side.
* **Repository**: checked-out commit, tree, branch, index, `git status`, staged and unstaged changes, refs, attributes and reachable commits are the same in all 120, and so are the 40 rebase todo lists and the 40 `file_changes.patch`.
* **Files**: the same in 117 tasks. In both tasks of `apache-groovy-file-commit-chain-0000` five `.bat` files have CRLF line endings on Harbor and LF on the original side, with `git status` clean on both. In `thingsboard-thingsboard-file-commit-chain-0001-chunk` one id in `all_changes.patch` has 8 characters on the original side.
* **Environment**: the same system packages, Python and Git versions, Git configuration, agent toolchain, CPU and memory limits, user and shell, and reachable hosts (the model endpoint and `api.openai.com`, not `github.com` or `pypi.org`). Different: the kernel release and CPU count of the host, the size of the root filesystem (10 GB on Harbor), the `DAYTONA_*` variables of the Harbor sandbox and the name of the working directory.

What still differs between the sides is this list, where the verifier runs and the scoring differences listed for Lite.

### Order and repeated runs

On 2026-12-01: the check without a model at 06:03, the pilot at 06:16, run 1 at 06:40, run 2 at 08:18, run 3 at 08:57; the last trial ended at 10:15. The pilot ran 9 tasks once per side: 3 merge tasks and 3 `file_commit_chain` samples, one of each language, with both tasks of `apache-groovy-file-commit-chain-0000`. All 18 agents received the complete prompt and submitted; 5 tasks were solved on the original side and 6 on Harbor, one of them after the verifier fix. The pilot is not part of the results.

Runs were repeated by the Lite rules, at most 3 times each:

| Reason | Original | Harbor |
|--------|----------|--------|
| The judge returned an empty answer in all 6 attempts | 7 | 11 |
| In flight while the machine driving Harbor slept | 0 | 30 |

* That machine slept from 06:46 to 07:22, six minutes into run 1, and Daytona removed the sandboxes Harbor no longer polled. All 30 trials whose time span overlaps the sleep were set aside whatever they reported (15 `DaytonaNotFoundError`, 6 reward 1, 9 reward 0) and made again with `harbor jobs resume`. The original side, whose harness runs inside the Daytona sandboxes, was not affected.
* `apache-groovy-file-commit-chain-0000-chunk` got no judge answer in all three attempts of run 1 on the original side and of run 3 on Harbor. Both count as unsolved.
* No run was repeated for a slow time limit, a setup error or a failed sandbox.

## Oracle and verifier checks

With `--oracle-mode` (harness) or `ORACLE_MODE=true` (Harbor) a history of exactly the original commits is solved without asking the judge; the adapter README gives the reason under [Oracle Verification](../README.md#oracle-verification).

| Experiment | Date | Outcome | File |
|------------|------|---------|------|
| Oracle, Harbor, Lite | 2026-11-29 | 178/178 | `results/oracle-harbor-daytona.json` |
| Oracle, Harbor, Full | 2026-11-24 | 1,343/1,343, one task in a second job | `results/oracle-harbor-daytona-full.json` |
| Oracle, original side, merge | 2026-10-19 | 60/60 | [`oracle/original/results.jsonl`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/oracle/original/results.jsonl) |
| Oracle, original side, other two | 2026-11-24 | 59/59 and 59/59 | [`oracle/original/results-file-commit-chain.jsonl`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/oracle/original/results-file-commit-chain.jsonl) |
| Negative controls, Harbor, one merge task | 2026-11-22 | 0 in all 10, with the merge verifier of that date | [`results_collection/verifier-controls-harbor-daytona.json`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/results_collection/verifier-controls-harbor-daytona.json) |

The verifier of this adapter gives the saved trials the verdicts reported here and in both experiments. All 534 Lite parity trials and all 1,343 Full oracle trials were graded again from their saved repositories and kept their verdict ([`results_collection/verifier-regrade.json`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/results_collection/verifier-regrade.json)): the judge-scored ones in the verifier's base image with their recorded judge answers, the merge ones on a host with Git 2.50. The [verifier fix](#verifier-fix) below changes no oracle trial and no Lite parity trial.

[`oracle/original/results-file-commit-chain.jsonl`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/oracle/original/results-file-commit-chain.jsonl) also holds the excluded sample, whose rebase ends with the setup error `cannot rebase: You have unstaged changes`. A no-op agent scores 0 on the harness's smoke samples.

### Verifier fix

`alteryx-featuretools-file-commit-chain-0000-rebase` was solved in every run of the original side in the hard Full experiment and scored 0 in every Harbor run, with `The history of current-scenario-branch cannot be shown`. The agent's repository reads the earlier history of the project from `/opt/scenario/history.git` through Git alternates, and Git does not write an object the repository can already read, so a commit that brings back an earlier state of a file or directory refers to objects stored only there. The verifier has the agent's `.git` and the original commits of the scenario, not that history, so `git show` failed. The Evaluator runs in the agent's container, where the object can be read.

The verifier of the judge-scored tasks now checks that every object of the agent's commits can be read. If one is missing, it fetches the history of the repository from GitHub; if the fetch fails, the trial ends with an error and no reward. A history whose objects are all at hand is graded as before. The merge verifier is not affected: it reads only the commit objects the agent wrote and compares tree ids.

The check was run without a model on the saved repository of every judge-scored trial: 246 Harbor trials of the hard Full experiment, the 354 Lite parity trials, and the oracle trials, 118 in Lite and 898 in Full. No oracle trial needs the earlier history. 5 trials of the hard Full experiment and 1 Lite trial do; they were graded again once each with `harbor trials regrade` on Daytona, and the verdict was taken as it came:

| Trial | Verdict of the run | Graded again |
|-------|--------------------|--------------|
| `alteryx-featuretools-file-commit-chain-0000-rebase`, pilot and runs 1, 2, 3 | 0, the history cannot be shown | 1, the judge preferred the agent's history both times |
| `aws-aws-sdk-java-v2-file-commit-chain-0000-rebase`, run 2 | 0, the history does not lead back to the commit the scenario started from | 0, same reason |
| Lite, `mlflow-mlflow-file-commit-chain-0013-rebase`, one run | 0, same reason | 0, same reason |

In the last two the agent amended the commit the scenario starts from, which is unsolved on both sides. The Lite results do not change. In the hard Full experiment the Harbor rate was 58.33% for interactive rebase and 40.83% overall before the regrade. The result file carries both verdicts (`reward`, `reward_before_regrade`), and the trials as the run graded them are kept.

Cost of the fetch, in a sandbox with the verifier's resources (1 CPU, 2 GB memory, 10 GB disk), for `aws/aws-sdk-java-v2` and the six largest repositories of the `file_commit_chain` samples: 1 to 71 seconds, at most 640 MB on disk, a memory peak of 1.1 GB.

## Reproduction

### Lite

```bash
export OPENAI_API_KEY="your_api_key"
export OPENAI_BASE_URL="your_openai_compatible_endpoint"
export JUDGE_MODEL=deepseek-v4.1-flash

# Harbor side, from the root of the adapters repository: generate the 178 tasks,
# then 3 attempts on Daytona with Harbor 0.27.0
cd src/gitgoodbench && uv run gitgoodbench && cd ../..
uvx --from 'harbor[daytona]==0.27.0' harbor run -c src/gitgoodbench/parity/run_gitgoodbench_parity.yaml

# Original side, in another directory: the reference harness
git clone https://github.com/YanggWendy/git-good-bench.git && cd git-good-bench
git checkout a2a7e1537bc9d0a583ce8f07ae3fedba47e5f4e0
docker build -f docker/cli-agent.Dockerfile --build-arg BASE_IMAGE=ubuntu:24.04 -t gitgoodbench-cli-agent .
pip install docker datasets "mini-swe-agent==2.4.6" "litellm==1.111.0"

# The 119 converted Lite samples: all but the excluded one
python - <<'EOF' > lite-sample-ids.txt
from datasets import load_dataset
ids = load_dataset("JetBrains/git_good_bench-lite", split="train",
                   revision="086d113d9e584ad0dde7cd08a693b17546800f2d")["id"]
print("\n".join(sorted(i for i in ids if i != "coil_kt_coil_file_commit_chain_0003")))
EOF

python -m src.agent_client.run_cli_agent_benchmark --agent mini-swe-agent \
    --model openai/deepseek-v4.1-flash --image gitgoodbench-cli-agent \
    --scenario-types merge chunk rebase --sample-ids $(cat lite-sample-ids.txt) \
    --hide-ground-truth --runs 3 --run-name mswea-deepseek-v4.1-flash-lite
python -m src.agent_client.summarize_cli_agent_results results/mswea-deepseek-v4.1-flash-lite/results.jsonl
```

These commands reproduce the reported runs. `extra_allowed_hosts` in [`run_gitgoodbench_parity.yaml`](run_gitgoodbench_parity.yaml) names the endpoint host of the runs; replace it with yours. The job file pins the mini-swe-agent version and runs 3 attempts on Daytona. The harness also has `--shard k/n` for disjoint subsets in parallel, `--agent oracle` and `--agent nop`.

### Hard Full tasks

Harbor side, from the root of the adapters repository, with the same three variables set:

```bash
cd src/gitgoodbench
uv run gitgoodbench --split full --output-dir ../../datasets/gitgoodbench-full-hard \
    --task-ids $(cat parity/results/full-hard-task-ids.txt)
cd ../..

# One run; three runs are three jobs. <artifacts> is full_hard_parity/ of the artifact repository.
# In the job file, set jobs_dir, the dataset path and the host under extra_allowed_hosts to yours.
PYTHONPATH=<artifacts>/harbor-agent uvx --from 'harbor[daytona]==0.27.0' harbor run \
    -c <artifacts>/runs/harbor-jobs/run1.yaml
```

Original side, as root on a Linux x86_64 host with Docker, once per sample, scenario and run:

```bash
git clone https://github.com/YanggWendy/git-good-bench.git && cd git-good-bench
git checkout a2a7e1537bc9d0a583ce8f07ae3fedba47e5f4e0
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

The runs made each call in a Daytona sandbox (`docker:28.3.3-dind`, 4 CPUs, 8 GB memory, 10 GB disk), 16 at a time, driven by [`full_hard_parity/tools/orig_orchestrator.py`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/full_hard_parity/tools/orig_orchestrator.py), and read the sample rows from a local export of the dataset at `09ea69b` (`--dataset-path`, [`full_hard_parity/sample/dataset-rows.jsonl`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/full_hard_parity/sample/dataset-rows.jsonl)). For the check without a model, add `capture: true` under the agent's `kwargs` in the job file and disable the verifier, add `--capture --skip-evaluation` to the harness call, and compare the two sides with [`full_hard_parity/tools/compare_capture.py`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/blob/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/full_hard_parity/tools/compare_capture.py).

### A new parity run

Use the setup of the hard Full experiment, the head of the `harbor-parity` branch, a model that can be requested by a dated id for the agent and the judge, and the order of the adapter guide: a check on 5 to 10 tasks, one full run, then three.

## Files

In this folder:

* `results/mswea-deepseek-v4.1-flash-lite-*`, `results/mswea-deepseek-v4.1-flash-full-hard-*`: one record per run of each side and the summary of each experiment; the hard Full summary also lists the regraded and repeated runs.
* `results/oracle-harbor-daytona.json`: the Lite oracle job.
* `results/oracle-harbor-daytona-full.json`: the Full oracle, which ran as two Harbor jobs because the sandbox of `mihonapp-mihon-file-commit-chain-0000-rebase` could not be built in the first. It is the result of the first job with that trial replaced by the one of the second job, aggregated as Harbor aggregates a job; the replacement is listed under `oracle__adhoc`. Both job files are in [`oracle/harbor_full/`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/oracle/harbor_full).
* `results/full-hard-task-ids.txt`: the 120 tasks of the hard Full experiment.
* `run_gitgoodbench_parity.yaml`: the job file of the Lite runs.

In the artifact repository, [yanggwendy/gitgoodbench-parity](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench) at revision `733d8df`:

* [`original_parity/`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/original_parity), [`harbor_parity/`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/harbor_parity): the Lite trajectories of both sides, the final repository of every Harbor trial and the replaced runs. `unpack_harbor_trial.sh` prepares a trial for `harbor trials regrade`; the repository README has the commands.
* [`full_hard_parity/`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/full_hard_parity): the same for the hard Full experiment, plus the sample and the script that draws it, the Harbor agent with its pinned toolchain, the job files, the check without a model, the interrupted and regraded trials and the scripts that drove both sides.
* [`oracle/`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/oracle), [`results_collection/`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/733d8dfd0da7e5408918961e0347a0dca4faf947/adapters/gitgoodbench/results_collection): the oracle jobs and original-side oracle runs; the lookup scans, rerun rules, verifier controls and regrade, and judge checks.
