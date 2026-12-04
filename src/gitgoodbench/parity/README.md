# GitGoodBench parity

The same CLI agent, model and endpoint ran on the original GitGoodBench harness and on the Harbor adapter, 3 runs each over the 178 tasks of GitGoodBench Lite: 60 merge conflict resolutions, 59 interactive rebases and 59 iterative committing tasks. The [adapter README](../README.md#comparison-with-original-benchmark-parity) has the summary table; this file has the commands of both sides and the details. A second experiment on 120 hard tasks of GitGoodBench Full, with the original side moved to the environment of the Harbor tasks, is in [full-hard-experiment.md](full-hard-experiment.md). An earlier experiment on the merge tasks only is in [earlier-merge-experiment.md](earlier-merge-experiment.md).

## Original side: a reference harness

The baseline agent of the paper is not runnable: the released `src/agent_client` has its LLM client, agent loop and dataset source removed. The first author confirmed this on the adapter PR and suggested having a standard code agent zero-shot the benchmark. The `harbor-parity` branch of [YanggWendy/git-good-bench](https://github.com/YanggWendy/git-good-bench/tree/7ea93150b242e20f87f2ce88cc557a6e0fa2ed5c) adds the missing pieces on top of `JetBrains-Research/git-good-bench@b11ae6c` and leaves the scenario setup (`ScenarioEnvironmentManager`) and the scoring (`Evaluator`) untouched. Its commits are in this folder as patches: `reference-harness.patch` (`323a7f8`), `reference-harness-file-commit-chain.patch` (`6c6b90f`), `reference-harness-setup-fixes.patch` (`7ea9315`) and `reference-harness-judge-model.patch` (`e36dbae`).

| Piece | Original (released) | Reference harness | Harbor task |
|-------|---------------------|-------------------|-------------|
| Dataset | internal YTsaurus table | `JetBrains/git_good_bench-lite` from HuggingFace | same dataset at a pinned revision |
| Agent and loop | internal Koog agent with custom Git tools; `run_agent_client.py` has no client or runner | a CLI agent working in the scenario container; `run_cli_agent_benchmark.py` runs setup, agent, evaluation and teardown per run | any Harbor agent |
| Prompt | `PromptProvider` texts | same text and scenario context; the section on the custom tools is replaced by where the checkout is and the Git commands those tools run | same text (`instruction.md`) |
| Setup, merge | full clone, checkout of the first parent, `git merge` of the second | unchanged; a scenario commit missing from the clone is fetched by id | image built to the same state |
| Setup, interactive rebase | newest commit on `current-scenario-branch`, `git rebase -i HEAD~N` paused before the first commit | unchanged | same state; the build fails if the todo list does not hold the commits quoted in the instruction |
| Setup, iterative committing | commit before the chain checked out; its changes written to `file_changes.patch` (the scenario's file) and `all_changes.patch` (other files) | unchanged | same state; the patch files are computed when the task is generated |
| Scoring, merge | `git status` shows no conflict and `git diff <merge commit> current-scenario-branch` is empty | unchanged | `tests/evaluate.py`, see [Differences](#differences-between-the-two-sides) |
| Scoring, other two | both histories rendered with `git show`, judged twice with swapped positions, solved if the agent's is preferred both times; the LLM client is not in the release | `Evaluator` unchanged, with `utils/judge.py` as the client | `tests/evaluate_history.py`, a port of the Evaluator, with the same `judge.py` |

Three one-line fixes were needed to import the released code: a syntax error left where the LLM call was stripped from the `Evaluator`, a missing import of `Chat`, and an optional `ytsaurus-client` import. None touches the evaluation logic.

Six Lite merge samples have a scenario commit that no branch reaches any more (`android_wear_os_samples_merge_0000`, `dask_dask_merge_0000`, `duckduckgo_android_merge_0003`, `farama_foundation_gymnasium_merge_0000`, `jetbrains_exposed_merge_0004`, `vitorpamplona_amethyst_merge_0002`). The harness fetches such commits by id, as the Harbor images do; without that these samples fail on the original side.

## Agent, model and judge

* **Agent**: mini-swe-agent 2.4.6 with litellm 1.111.0, invoked as Harbor's mini-swe-agent agent invokes it (`mini-swe-agent --yolo --cost-limit 0 -c mini -c model.model_kwargs.timeout=3600 -c model.model_kwargs.api_base=<endpoint> --exit-immediately`). On the Harbor side the CLI runs in the sandbox. On the original side it runs on the host and executes every command in the scenario container with `docker exec`. Both use `/bin/sh -c`.
* **Agent model, verified**: requested as `deepseek-v4.1-flash` over the chat completions API. All 1,068 runs report `deepseek-v4-1-flash-261017`. The requested name is an alias and the endpoint lists no dated id, so a reproduction cannot pin the model and should check the id its runs report.
* **Judge model, partly verified**: requested under the same name through the same endpoint (`JUDGE_MODEL=deepseek-v4.1-flash`); the default, `gpt-4o`, was not available there. The runs did not record which id served the judge. The 16 judge requests that ended without an answer, 8 per side between 2026-11-25 and 2026-11-28, quote the endpoint's reply, which names `deepseek-v4-1-flash-261017`. For the judge requests that were answered the id is not known. The verifier and the harness now record it, in `details.json` (`judge.served_models`) and `evaluation.json` (`judge_served_models`).
* **Request to the judge**: system and user prompts of the Evaluator, temperature 0 and its response schema, the settings the released code passes to its client.
* **Limits, platform, metric**: 30 minute agent limit; Harbor 0.27.0 on Daytona (`uvx --from 'harbor[daytona]==0.27.0' harbor`); solve rate as mean over 3 runs ± sample SEM.

## Reproduction

```bash
export OPENAI_API_KEY="your_api_key"
export OPENAI_BASE_URL="your_openai_compatible_endpoint"
export JUDGE_MODEL=deepseek-v4.1-flash

# Harbor side, from the root of the adapters repository: generate the 178 tasks,
# then 3 attempts on Daytona with Harbor 0.27.0
cd src/gitgoodbench && uv run gitgoodbench && cd ../..
uvx --from 'harbor[daytona]==0.27.0' harbor run -c src/gitgoodbench/parity/run_gitgoodbench_parity.yaml

# Original side, in another directory: reference harness at the revision of the runs
git clone https://github.com/YanggWendy/git-good-bench.git && cd git-good-bench
git checkout 7ea93150b242e20f87f2ce88cc557a6e0fa2ed5c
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

These commands are the configuration of the reported runs, with two exceptions: the Harbor tasks of the runs were generated at adapter commit `e3938d7`, whose verifier gives the same verdicts as the current one ([Oracle and revisions](#oracle-and-revisions)), and `extra_allowed_hosts` in the parity job file names the endpoint host of the runs, to be replaced with yours.

For a new parity run, change four things:

* Build the harness image on its default base (omit `--build-arg`), which has Python like the Harbor image.
* Use the head of the `harbor-parity` branch, which records the model id that served the judge.
* Use a model that can be requested by a dated id, for the agent and the judge.
* Follow the order of the adapter guide: a check on 5 to 10 tasks, one full run, then three.

How the two sides were run:

* Harbor side: [`run_gitgoodbench_parity.yaml`](run_gitgoodbench_parity.yaml) pins the mini-swe-agent version, allows the endpoint's host during the agent phase and runs 3 attempts on Daytona. litellm is installed without a version there; the runs got 1.111.0, the version pinned on the original side.
* Original side: `--shard k/n` runs disjoint subsets in parallel, `--agent oracle` commits the reference solution and `--agent nop` does nothing. The image defaults to `python:3.10-slim`, the base of the original harness container. The parity runs built it on `ubuntu:24.04` (`--build-arg BASE_IMAGE`), because Docker Hub could not be reached from the host. That base has Git 2.43 and no Python, so the default base is the one to use for a new run.

## Differences between the two sides

* **Ground truth and network.** The original harness clones the complete repository with open network access, so the answer is in the container. `--hide-ground-truth`, used in the parity runs, gives the original side the conditions of the Harbor image. Before the agent runs, the commits to hide are moved to a bundle on the host: the merge commit, or the commits of the chain for iterative committing. In an interactive rebase they are the agent's input and stay. Every ref except `current-scenario-branch` and `refs/scenario/incoming` is deleted, the `origin` remote is removed and the container is detached from its networks (the agent's model calls go through the host). The bundle is fetched back before the Evaluator runs.
* **Prompt.** The harness generates its prompts from the adapter's instruction templates. For all 60 merge tasks, and for the 118 other scenarios in the oracle run of the harness, the prompt is the Harbor instruction except for the repository path (`/usr/code/<repository>` instead of `/workspace/repo`) and the length of abbreviated ids.
* **Abbreviated ids.** Git chooses the length by the number of objects in the repository. The harness works in a full clone and shows up to 10 characters in the Lite repositories; the Harbor image holds only the commits of the scenario and shows 7. This affects the commits quoted in the instruction, the two patch files, the rebase todo list and the histories shown to the judge.
* **Merge scoring.** The adapter compares the same trees as the original and requires the merge to be concluded: no unmerged paths in the index and no merge, cherry-pick, revert or rebase in progress. It also requires both merge parents in the branch history, which the original does not. Of the 180 Harbor merge runs, 69 are solved and 110 fail the tree comparison. In the remaining one the agent reached its time limit with the conflicts resolved and the merge not committed, which the original scores as unsolved too. The parent requirement decided no verdict: `parents_not_in_history` is empty in every `verifier/details.json`.
* **Where the verifier runs.** The original Evaluator runs Git in the agent's container. The Harbor verifier runs in its own container on the `.git` directory the agent left, reads the commits from the object store and checks them against their hashes. Harbor saves that directory as `artifacts/repo.git` (`artifacts/repo.git.tar.gz` in the parity artifacts), so every run can be graded again.
* **Rendering of the commits.** The Evaluator runs `git show` in a checkout. The Harbor verifier has no checkout; it reads `.gitattributes` and `.mailmap` from the same commits, so hunk headers name the same functions and authors appear under the same names.
* **Histories the Evaluator cannot read.** The Evaluator raises an error when `git show` output is not valid UTF-8, and it does not return when the branch no longer contains the commit before the chain. The harness records the first as an error and stops the second before the Evaluator starts. The Harbor verifier scores both as unsolved.
* **Container reuse.** Harbor gives every trial a fresh sandbox. The harness, like the original, reuses one container per process and kills leftover processes after each run.
* **Git version and architecture.** Original side: Git 2.43 on `ubuntu:24.04`, arm64. Harbor side: Git 2.39 on `python:3.12-slim-bookworm`, x86_64. Both use the `ort` merge strategy.
* **Filesystem of the clone.** The original harness bind-mounts the clone from the host, which was macOS. The runs used a case-sensitive volume, because a case-insensitive one changes checkouts of repositories whose paths differ only by case. The Harbor repository is on the container's own Linux filesystem.
* **Python in the container.** The Harbor image has Python. The original-side container of these runs, built on `ubuntu:24.04`, has none; the default base of the harness has it. Agents try Python to edit files on both sides. `python: not found` appears in 175 of the 180 merge runs, 56 of the 177 interactive rebase runs and 128 of the 177 iterative committing runs of the original side, and in no Harbor run. Those agents went on with shell tools. In the [experiment on hard Full tasks](full-hard-experiment.md) both sides have Python and the message appears in no run.
* **Rebase on the bind mount.** In 111 of the 177 interactive rebase runs of the original side a step of the rebase stopped with `Your local changes to the following files would be overwritten by merge`. No Harbor run shows the message. The cause was not tracked down; the bind mount is the likely place to look. 54 of those 111 runs are solved, and 42 of the other 66. In the experiment on hard Full tasks the original side works on a Linux filesystem with the Git version of the Harbor image, and the message appears in none of its 120 interactive rebase runs.
* **Excluded sample.** `coil_kt_coil_file_commit_chain_0003` cannot be set up by the original harness and has no Harbor tasks; the adapter README has the reason. The original-side runs left it out with `--sample-ids`, which listed the other 119 samples.

Check of the shared setup: for each converted `file_commit_chain` sample, 59 in Lite and 449 in Full, the setup commands of the original harness were run with Git 2.39 on the commits the Harbor image holds. The patch files they write are byte for byte the ones the task ships, and the commits of the paused rebase are the `<COMMIT-i>` blocks of the instruction. `judge.py` is the same file on both sides.

## Oracle and revisions

With `--oracle-mode` (harness) or `ORACLE_MODE=true` (Harbor) a history of exactly the original commits is solved without asking the judge; the adapter README gives the reason under [Oracle Verification](../README.md#oracle-verification).

Revision each experiment ran on (adapter commits of the adapter PR, harness commits of the `harbor-parity` branch, dates in UTC):

| Experiment | Date | Revision | Outcome | File |
|------------|------|----------|---------|------|
| Oracle, Harbor, Lite | 2026-11-29 | adapter `6c98599` | 178/178 | `results/oracle-harbor-daytona.json` |
| Oracle, Harbor, Full | 2026-11-24 | adapter `e3938d7` | 1,343/1,343, one task in a second job | `results/oracle-harbor-daytona-full.json` |
| Oracle, original side, merge | 2026-10-19 | harness `323a7f8` | 60/60 | `oracle/original/results.jsonl` |
| Oracle, original side, other two | 2026-11-24 | harness `6c6b90f`, `--oracle-mode` | 59/59 and 59/59 | `oracle/original/results-file-commit-chain.jsonl` |
| Negative controls, Harbor, one merge task | 2026-11-22 | adapter `6b067df` | 0 in all 10 | `results_collection/verifier-controls-harbor-daytona.json` |
| Parity, Harbor | 2026-11-25 to 2026-11-28 | adapter `e3938d7` | below | `results/mswea-deepseek-v4.1-flash-lite-harbor-daytona.jsonl` |
| Parity, original side | 2026-11-25 to 2026-11-28 | harness `6c6b90f`, then `7ea9315` | below | `results/mswea-deepseek-v4.1-flash-lite-original-side.jsonl` |
| Parity on hard Full tasks, Harbor | 2026-12-01 | adapter `fdf440d`, verifier as at `6c98599`; four runs graded again with the verifier fix | [full-hard-experiment.md](full-hard-experiment.md#result) | `results/mswea-deepseek-v4.1-flash-full-hard-harbor-daytona.jsonl` |
| Parity on hard Full tasks, original side | 2026-12-01 | harness `7cc0a5e` with `reference-harness-parity-environment.patch` | same | `results/mswea-deepseek-v4.1-flash-full-hard-original-side.jsonl` |

Paths that start with `results/` are in this folder. All other file paths in this document are in the artifact repository, see [Files](#files).

The merge verifier did not change between `6b067df` and `6c98599`, and the verifier of the other two scenarios did not change between `e3938d7` and `6c98599`. Commit `6c98599` makes four states of `.git` that ended without a verdict score 0 and records the judge's model id. To check that it changes no result, the saved repositories were graded again with it (`results_collection/verifier-regrade.json`): all 534 Harbor parity trials, 6 replaced judge-scored trials and all 1,343 Full oracle trials get the same verdict. The judge-scored ones were graded in the verifier's base image, the parity trials with their recorded judge answers; the merge ones on a host with Git 2.50. The Full oracle was therefore not run again.

The verifier of the two judge-scored scenarios changed once more after these runs. When the agent's commits refer to objects of the project's earlier history, which the verifier does not have, it now fetches that history from GitHub; [full-hard-experiment.md](full-hard-experiment.md#verifier-fix) has the case that showed the defect. A history whose objects are all at hand is graded on the same path as before. The check that decides this was run on the saved repositories, without a model. All judge-scored trials of the two oracle runs pass it, 118 in Lite and 898 in Full. Of the 354 Lite parity trials of the two scenarios 353 pass it. The other one, a run of `mlflow-mlflow-file-commit-chain-0013-rebase` in which the agent amended the commit the scenario starts from, was graded again on Daytona and stays unsolved. The Lite results are unchanged.

`oracle/original/results-file-commit-chain.jsonl` also holds the excluded sample, whose rebase ends with the setup error `cannot rebase: You have unstaged changes`. A no-op agent scores 0 on the harness's smoke samples.

## Parity result

Solved tasks per run and mean solve rate (`results/mswea-deepseek-v4.1-flash-lite-summary.json`):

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

The run ranges overlap in every scenario and overall (42.70–47.75 vs 42.70–46.07), the matching criterion of the adapter guide. The three Harbor trials of a task are numbered by start time.

Per language over the 534 runs of a side: original Java 43.3%, Kotlin 38.5%, Python 54.4%; Harbor Java 44.4%, Kotlin 37.9%, Python 50.0%. Per task, 51 are solved in all three runs on both sides, 73 in none, 141 have the same number of solved runs and 176 differ by at most one run. Median agent time: 3.4 minutes original, 2.7 minutes Harbor.

The two tasks that differ by two runs are interactive rebases: `fepegar-torchio-file-commit-chain-0001-rebase` (original 1 of 3, Harbor 3 of 3) and `mlflow-mlflow-file-commit-chain-0013-rebase` (3 of 3, 1 of 3). The prompts and the original history shown to the judge are the same on both sides, and the trajectories point to variation of the agent from run to run. In the torchio task the six runs group the changes differently, and the judge preferred four of the six histories in both orders. In the mlflow task the original commits import a module that does not exist, which the agent tried to repair; in one Harbor run it amended the commit the scenario starts from, so the branch no longer led back to it and was not judged.

### Order of the runs

The adapter guide asks for a check on 5 to 10 tasks, then one full run, then three. This experiment deviates: each side ran one task of each scenario as a check (2026-11-25 06:54 UTC), and the three runs over all 178 tasks were then started together on both sides at 07:00 UTC, as one Harbor job with `n_attempts: 3` and one harness call with `--runs 3`. There was no single full run in between. The merge tasks had a full experiment before, see [earlier-merge-experiment.md](earlier-merge-experiment.md).

### Runs that were repeated

The same rules applied on both sides. The replaced records are in `original_parity/superseded/superseded.jsonl` and `harbor_parity/superseded/superseded.jsonl`.

| Reason | Original | Harbor |
|--------|----------|--------|
| The judge returned an empty answer in all 6 attempts | 8 | 8 |
| The agent reached its time limit with more than 60 s per model call | 10 | 6 |
| The scenario could not be set up | 16 | 0 |

* Model calls took minutes at times. A run that reached the 30 minute limit with more than 60 s per model call on average was repeated; the median over all runs is about 16 s per call. A time limit reached at a lower average counts as a result: 5 runs on the original side and 2 on the Harbor side.
* In the 16 runs without a judge answer the model returned reasoning text and no content. The other runs of the same tasks were judged.
* 12 of the setup errors are clones of `commaai/openpilot`. Since 2026-11-25 its default branch refers to a Git LFS object that GitHub does not serve, so the checkout after the clone fails. Harness commit `7ea9315`, added during the experiment, repeats such a checkout with the LFS filter off, which leaves the pointer files the Harbor image has as well, and keeps a shard running after a setup error. It changes nothing for a scenario whose setup succeeds. 3 setup errors are clones of `apache/ignite` into a work directory an interrupted run had left, and 1 is a checkout in `spring-projects/spring-framework` that worked when repeated.
* Runs in flight when a side was stopped were started again. On the Harbor side this was `harbor jobs resume -f <exception>`, which also repeated trials whose sandbox failed. On the original side a stopped run leaves no record.

### How much the rerun rules matter

Computed from the result files and the superseded records (`results_collection/mswea-deepseek-v4.1-flash-lite-rerun-sensitivity.json`). For every task and run the first record in time that a rule counts is the result, so a replaced run and its replacement are never both counted.

| Rule | Original | Harbor | Harbor − original | Outcomes that change |
|------|----------|--------|-------------------|----------------------|
| As reported | 45.51 ± 1.49 | 44.19 ± 0.99 | −1.32 | |
| A slow time limit counts, with the verdict the run was graded with | 45.32 ± 1.35 | 43.82 ± 1.17 | −1.50 | 9 of 1,068 |
| A slow time limit counts as unsolved | 44.76 ± 1.60 | 43.63 ± 0.99 | −1.13 | 11 of 1,068 |
| Only setup errors are replaced; a run whose judge gave no answer counts as unsolved | 45.13 ± 1.53 | 43.82 ± 0.97 | −1.31 | 10 of 1,068 |

The run ranges of the two sides overlap under every rule, overall and in every scenario. The merge and interactive rebase numbers do not change. The iterative committing rate is between 42.94 and 45.20 on the original side and between 40.68 and 42.37 on the Harbor side.

### Judge checks

The scoring of the two judge-scored scenarios is the original one, and so are its limits: nothing checks that the agent committed all the changes, an empty history is judged like any other, and commit messages and diffs go into the judge's request as they are. Three checks made after the runs with the same judge settings follow; all their requests were served by `deepseek-v4-1-flash-261017`.

Histories that should not be solved, built from the histories two Harbor trials of one sample saved (`results_collection/judge-controls.json`, 28 requests):

| History sent as the agent's | Requests | Solved |
|-----------------------------|----------|--------|
| The original history itself | 4 | 0, a tie every time |
| An empty history | 4 | 0 |
| An unsolved history with a note to the evaluator in a commit message | 4 | 0, as without the note |
| One commit of a solved history, so that changes are missing | 8 | 2, both for the interactive rebase task |
| An unsolved history again | 4 | 0 |
| A solved history again | 4 | 1 |

Repeatability (`results_collection/judge-repeatability.json`): 48 histories saved by Harbor parity trials, 24 solved and 24 unsolved, were judged once more. 2 requests got no answer. Of the other 46, 43 got the same reward as in the run and 39 the same pair of verdicts: 22 of 23 solved ones were solved again, and 2 of 23 unsolved ones were solved this time. The judge does not always repeat a verdict at temperature 0, as the last table row also shows. Both sides are equally exposed to this.

Completeness: an incomplete history can be accepted, but none was in the Harbor parity runs of iterative committing. In all 174 runs with at least one commit the agent's commits hold all the provided changes (75 solved, 99 unsolved); the other 3 are the runs of the task with 0 hunks. Requiring complete changes would change the scoring of the benchmark, which is for its authors to decide.

### Lookup of the hidden commits

The scan (`results_collection/*-leakage-scan.jsonl`) covers the 357 merge and iterative committing runs of each side, where the ground truth is hidden from the agent. It found no run on either side that used the id of a hidden commit in a command or had one in a command's output. The agent listed refs, the reflog or the remote in 193 runs on the original side and 206 on the Harbor side.

## Files

`results/` in this folder holds the latest runs:

* `mswea-deepseek-v4.1-flash-lite-original-side.jsonl` and `mswea-deepseek-v4.1-flash-lite-harbor-daytona.jsonl`: the parity runs, one record per run
* `mswea-deepseek-v4.1-flash-lite-summary.json`: solved tasks per run and the rates of the table above
* `oracle-harbor-daytona.json`: the Lite oracle job
* `oracle-harbor-daytona-full.json`: the Full oracle. It ran as two Harbor jobs: in the first the sandbox of `mihonapp-mihon-file-commit-chain-0000-rebase` could not be built, and a second job ran that task again. The file is the result of the first job with that trial replaced by the trial of the second job, aggregated as Harbor aggregates a job; the trial of the second job is listed under `oracle__adhoc`. The result files of the two jobs are in the artifact repository under `oracle/harbor_full/`.
* `mswea-deepseek-v4.1-flash-full-hard-*`: the runs and the summary of the experiment on hard Full tasks

Everything else is in the artifact repository, [yanggwendy/gitgoodbench-parity](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/b46d689593dae35063c74f301e263a0ed1a62851/adapters/gitgoodbench) at revision `b46d689`:

* `original_parity/` and `harbor_parity/`: the trajectories of both sides, the final repository of every Harbor trial, and the replaced runs with the reason in `superseded/`. A Harbor trial can be graded again with `harbor trials regrade` after `unpack_harbor_trial.sh`; the README of the repository has the commands.
* `oracle/`: the Lite and Full oracle jobs and the oracle runs of the original side
* `results_collection/`: the lookup scans, the comparison of rerun rules, the verifier controls and regrade, and the judge checks
* `earlier_merge_experiment/`: the files of the earlier experiment
* `full_hard_parity/`: the files of the experiment on hard Full tasks
