# GitGoodBench parity

The parity experiment runs the same CLI coding agent, model and provider on
the original GitGoodBench harness and on the Harbor adapter, 3 runs each, and
compares the solve rates. The runs cover the 178 tasks of GitGoodBench Lite:
60 merge conflict resolutions, scored by exact match against the ground-truth
merge commit, and 59 interactive rebases and 59 iterative committing tasks,
scored by the LLM judge of the original Evaluator (see
[the section on these scenarios](#interactive-rebase-and-iterative-committing)).
An earlier experiment covered the merge tasks only; it is kept under
[Earlier experiment](#earlier-experiment-merge-tasks).

## Why the original side is a reconstructed harness

The baseline agent of the paper is not runnable: the released
`src/agent_client` has its LLM client, agent loop and dataset source removed
(an early internal version of Koog and an internal YTsaurus table). The first
author confirmed this on the adapter PR and suggested having a standard code
agent zero-shot the benchmark instead. `reference-harness.patch` (one commit
on top of `JetBrains-Research/git-good-bench@b11ae6cd92be2b8b96e237d379427e04ad59c455`,
published as the `harbor-parity` branch of
[YanggWendy/git-good-bench](https://github.com/YanggWendy/git-good-bench/tree/0375616a91a58e495b370908918d01991bc6ebf4))
fills in exactly the
two missing pieces and leaves the scenario setup
(`ScenarioEnvironmentManager`) and the scoring (`Evaluator`) untouched:

| Piece | Original (released) | Reference harness |
|-------|---------------------|-------------------|
| Dataset source | internal YTsaurus table | `JetBrains/git_good_bench-lite` from HuggingFace (`data/hf_dataset_provider.py`) |
| Agent | internal Koog agent with custom Git tools | standard CLI agent working in the scenario container (`agents/cli_agent.py`): mini-swe-agent (used for parity), Codex CLI, plus an oracle and a no-op control |
| Prompt | `PromptProvider._USER_PROMPT_MERGE_CONFLICT` | same text and context (temporal ordering of the parents, files with conflicts, every conflict hunk), with the section describing the custom tools replaced by where the checkout is and how to conclude the merge (`data/cli_prompt_provider.py`) |
| Scenario setup | `ScenarioEnvironmentManager` (full `git clone`, checkout of the first parent, `git merge` of the second) | unchanged; if the clone does not contain a scenario commit (dropped from every branch since the dataset was mined) it is fetched by id, as the Harbor task images do |
| Scoring | `Evaluator._evaluate_diff_between_head_and`: `git status` must not mention conflicts and `git diff <merge commit> current-scenario-branch` must be empty | unchanged |
| Loop | `run_agent_client.py` (`llm_client = ...`, `runner.arun()` undefined) | `run_cli_agent_benchmark.py`: clone once per sample, then per run setup, agent, evaluation, teardown; resumable JSONL results, shards |

Three one-line fixes were needed to import the released code: the stripped LLM
call in `Evaluator._prompt_model_with` was left with invalid syntax, the
`Chat` class its judge prompts are built with has no import, and the
`ytsaurus-client` import in `schemas.py` is made optional. None touches the
evaluation logic.

## Agent and model (both sides)

* Agent: **mini-swe-agent 2.4.6** (`mini-swe-agent --yolo --cost-limit 0 -c mini
  -c model.model_kwargs.timeout=3600 -c model.model_kwargs.api_base=<endpoint>
  --exit-immediately`, the invocation of Harbor's mini-swe-agent agent) with
  litellm 1.111.0, the version Harbor 0.27.0 installed with the agent at the
  time of the runs. On the Harbor side the CLI runs inside the sandbox with its
  local environment; on the original side the same CLI runs on the host and
  executes every command in the scenario container with `docker exec`
  (`agents/mswea_environment.py`), with the container's `uname` fed to the
  prompt template.
* Model: `deepseek-v4-1-flash-261017` (a reasoning model), requested on both
  sides as `deepseek-v4.1-flash` over the chat completions API; all 1,068 runs
  report the dated id. `deepseek-v4.1-flash` is an alias: in October it was
  served by `deepseek-v4-1-flash-260910`. The endpoint lists no dated id for
  this model, so a reproduction cannot pin it and should check the id its
  runs report.
* Judge: the same model on both sides (`JUDGE_MODEL=deepseek-v4.1-flash`),
  asked through the same endpoint. The default judge, `gpt-4o`, was not
  available on that endpoint. The runs did not record which id served the
  judge. The 16 judge requests that ended without an answer, 8 on each side
  between 2026-11-25 and 2026-11-28, quote the endpoint's reply, and it names
  `deepseek-v4-1-flash-261017`. The verifier and the harness now write the id
  to `details.json` (`judge.served_models`) and `evaluation.json`
  (`judge_served_models`); for the harness this is commit `e36dbae`
  (`reference-harness-judge-model.patch`), added after the runs.
* Agent time limit: 30 minutes on both sides.
* Metric: solve rate, mean over 3 runs. A merge task is solved if the
  committed merge result is identical to the ground-truth merge commit. An
  interactive rebase or iterative committing task is solved if the judge
  prefers the agent's history to the original one in both orders.

## Running the original side

```bash
git clone https://github.com/YanggWendy/git-good-bench.git
cd git-good-bench && git checkout 7ea93150b242e20f87f2ce88cc557a6e0fa2ed5c
docker build -f docker/cli-agent.Dockerfile -t gitgoodbench-cli-agent .
pip install docker datasets "mini-swe-agent==2.4.6" "litellm==1.111.0"  # host side

export OPENAI_API_KEY=<key>
export OPENAI_BASE_URL=<OpenAI-compatible endpoint>
export JUDGE_MODEL=deepseek-v4.1-flash
python -m src.agent_client.run_cli_agent_benchmark --agent mini-swe-agent \
    --model openai/deepseek-v4.1-flash --image gitgoodbench-cli-agent \
    --scenario-types merge chunk rebase \
    --hide-ground-truth --runs 3 --run-name mswea-deepseek-v4.1-flash-lite
python -m src.agent_client.summarize_cli_agent_results results/mswea-deepseek-v4.1-flash-lite/results.jsonl
```

`--shard k/n` runs disjoint subsets in parallel processes (each with its own
container); `--agent oracle` commits the ground-truth merge (expected 100%),
`--agent nop` does nothing (expected 0%). Without `--scenario-types` only the
merge samples run. The image defaults to
`python:3.10-slim`, the base of the original harness container; our runs used
`--build-arg BASE_IMAGE=ubuntu:24.04` (Git 2.43 instead of 2.39) because Docker
Hub pulls were not available on the machine that ran them.

## Running the Harbor side

```bash
cd src/gitgoodbench && uv run gitgoodbench && cd ../..   # 178 tasks -> datasets/gitgoodbench
export OPENAI_API_KEY=<key> OPENAI_BASE_URL=<OpenAI-compatible endpoint>
export JUDGE_MODEL=deepseek-v4.1-flash
harbor run -c src/gitgoodbench/parity/run_gitgoodbench_parity.yaml
```

[`run_gitgoodbench_parity.yaml`](run_gitgoodbench_parity.yaml) pins the
mini-swe-agent version, allows the endpoint's host during the agent phase (the
tasks otherwise only allow `api.openai.com` and `api.anthropic.com`) and runs
3 attempts on Daytona.

The parity runs used Harbor 0.27.0 (`uvx --from 'harbor[daytona]==0.27.0'
harbor`). Its mini-swe-agent agent installs litellm without a version; the
runs got 1.111.0, which is the version pinned on the original side.

## Known differences between the two sides

* **Repository content and network.** The original harness clones the
  complete repository, so the ground-truth merge commit is in the container,
  the `origin` remote points at GitHub and the agent has open network access.
  The Harbor image contains only the history the scenario needs and
  restricts the agent to model APIs. `--hide-ground-truth` gives the original
  side the same conditions: before the agent runs, the merge commit is moved
  to a bundle on the host, every ref except `current-scenario-branch` and the
  incoming parent is deleted, the `origin` remote is removed and the
  container is detached from its networks (the agent's model calls go through
  the host). The bundle is fetched back before the Evaluator runs. The parity
  runs use this mode.
* **Prompt.** None. `instruction.md` is the prompt of the reference harness:
  the original `PromptProvider` text with the custom-tool section replaced,
  including the temporal order of the parents and every conflict hunk in
  `<CONFLICT-i>` tags. The harness reads the hunks from the working tree
  after `git merge`; the adapter replays the merge with `git merge-tree` at
  generation time. The instructions of all 60 tasks are identical to the
  prompts the harness wrote, except for the repository path
  (`/workspace/repo` instead of `/usr/code/<repository>`).
* **Ref of the incoming parent.** Both sides keep the incoming parent
  reachable through `refs/scenario/incoming`. In the earlier experiment the
  ref was called `refs/gitgoodbench/incoming` on both sides, so an agent that
  listed the refs could read the benchmark's name, which happened in 64 of
  the 180 runs on each side.
* **Shell.** Both sides execute the agent's commands with `/bin/sh -c`:
  mini-swe-agent's `LocalEnvironment` inside the Harbor sandbox, and the
  harness's `ExistingContainerEnvironment` through `docker exec`.
* **Container reuse.** Harbor gives every trial a fresh sandbox. The
  reference harness, like the original, reuses one container per process. A
  command that mini-swe-agent times out keeps running in that container, so
  the harness kills leftover processes after each run.
* **Scoring of the merge tasks.** The original harness requires `git status`
  to show no conflicts and `git diff <merge commit> current-scenario-branch`
  to be empty. The adapter compares the same trees, requires both merge
  parents in the branch history and requires the merge to be concluded: no
  unmerged paths in the index and no merge, cherry-pick, revert or rebase in
  progress. Of the 180 Harbor merge runs, 69 are solved and 110 fail the tree
  comparison. In the remaining one the agent reached its time limit with the
  conflicts resolved and the merge not committed, which the original scores
  as unsolved too, because the branch does not contain the merge. The parent
  requirement decided no verdict: `parents_not_in_history` is empty in every
  `verifier/details.json`.
* **Where the verifier runs.** The Harbor verifier runs in its own container
  (`environment_mode = "separate"`) with its own Git and Python and receives
  the `.git` directory of the agent's repository as an artifact. It reads the
  commits from the object store and checks them against their hashes. Harbor
  saves that directory in the trial directory (`artifacts/repo.git`), so every
  run can be graded again. The original Evaluator runs Git in the agent's
  container.
* **Git version / architecture.** Original side: Git 2.43 on ubuntu:24.04
  (arm64) in our runs; Harbor side: Git 2.39 on python:3.12-slim-bookworm
  (Daytona, x86_64). Both use the `ort` merge strategy.
* **Filesystem of the clone.** The original harness bind-mounts the clone
  from the host. On macOS the host filesystem is case-insensitive, which
  changes checkouts of repositories with paths that differ only by case
  (argilla) and breaks deleting tags that differ only by case. The parity
  runs used a case-sensitive APFS volume. The Harbor side runs on Linux.
* **Python in the container.** The Harbor image is built on
  `python:3.12-slim-bookworm` and has Python. The original-side container of
  our runs was built on `ubuntu:24.04` (see above) and has none; the default
  base of the harness, `python:3.10-slim`, has it. Agents try Python to edit
  files on both sides. `python: not found` appears in 175 of the 180 merge
  runs, 56 of the 177 interactive rebase runs and 128 of the 177 iterative
  committing runs of the original side, and in no Harbor run. Those agents
  went on with shell tools.
* **Rebase on the bind mount.** In 111 of the 177 interactive rebase runs of
  the original side a step of the rebase stopped with `Your local changes to
  the following files would be overwritten by merge`. No Harbor run shows the
  message.
  We did not track down the cause. The clone of the original side is a bind
  mount from the macOS host; the Harbor repository is on the container's own
  filesystem. 54 of those 111 runs are solved, and 42 of the other 66.

## Interactive rebase and iterative committing

Each `file_commit_chain` sample is a file that was changed in 3 to 6
consecutive commits and gives two scenarios. The harness runs them with
`--scenario-types chunk rebase` since commit `6c6b90f` of its `harbor-parity`
branch (`reference-harness-file-commit-chain.patch`); the Harbor adapter
generates one task for each (`<sample>-chunk`, `<sample>-rebase`).

| Piece | Original (released) | Reference harness | Harbor task |
|-------|---------------------|-------------------|-------------|
| Setup, interactive rebase | newest commit checked out on `current-scenario-branch`, `git rebase -i HEAD~N` started and paused before the first commit (`_setup_clean_local_branch_before_push`) | unchanged | image built to the same state; the build fails if the todo list does not hold the commits quoted in the instruction |
| Setup, iterative committing | commit before the chain checked out; the changes of the chain written to `file_changes.patch` (the file of the scenario) and `all_changes.patch` (other files) in a checkout (`_setup_iteratively_chunk_staged_diff_into_commits`) | unchanged | same state; the two patch files are computed from the commits when the task is generated |
| Prompt, interactive rebase | `PromptProvider._USER_PROMPT_REBASE`: the commits of the rebase in `<COMMIT-i>` tags, tools `update_rebase_todo_list`, `execute_rebase`, `show_changes_in` | same overview, commits, instructions and key requirements; the tool section is replaced by: edit `.git/rebase-merge/git-rebase-todo`, run `git rebase --continue`, and write `reword` and `squash` as `pick` or `fixup` followed by `exec git commit --amend -m`, which is how the original `execute_rebase` writes the todo list | same text (`instruction.md`) |
| Prompt, iterative committing | `PromptProvider._USER_PROMPT_CHUNK`: the hunks of the file as `HUNK-N`, tools `commit_changes_in`, `commit_remaining_changes` | same overview, hunks and instructions; the tool section is replaced by the two patch files and the commands the tools run (`git apply --whitespace=fix`, `git add <file>`, `git commit -m`, then `git apply --allow-empty --whitespace=fix all_changes.patch`) | same text |
| Scoring | `Evaluator._run_llm_as_a_judge_evaluation_for_git_histories`: both histories rendered with `git show`, judged twice with swapped positions, solved if the agent's history is preferred both times. The LLM client is not part of the release | `Evaluator` unchanged; `utils/judge.py` and `utils/judge_client.py` provide the client | `tests/evaluate_history.py`, a port of the Evaluator, with the same `judge.py` |

The judge is asked through an OpenAI-compatible chat completions API with the
system and user prompts of the Evaluator, temperature 0 and its response
schema, which are the settings the released code passes to its client.
`JUDGE_MODEL` selects the model on both sides.

With `--hide-ground-truth` the harness reduces the clone to what the Harbor
image contains before the agent starts. For iterative committing the commits
of the chain are moved to a bundle on the host and pruned from the clone; the
bundle is fetched back before the Evaluator runs. For interactive rebase the
commits of the chain are the agent's input and stay. In both scenarios the
`origin` remote and every ref except `current-scenario-branch` are removed and
the container is detached from its networks.

The reference solution is the history the original developer pushed. The
judge can only call it a tie, which the rule of the paper scores as unsolved.
The first author agreed that a tie may count as solved
([comment](https://github.com/harbor-framework/harbor/pull/3327#issuecomment-5905634867)).
Oracle runs use that on both sides and for the oracle only: with
`--oracle-mode` (harness) or `ORACLE_MODE=true` (Harbor) a history made of
exactly the original commits is solved without asking the judge. Agent runs
do not set it.

Checks of the shared setup:

* For each converted sample, 59 in Lite and 449 in the full split, the setup
  commands of the original harness were run in a Linux container with Git
  2.39, in a repository that holds the same commits as the Harbor image. The
  two patch files they write are byte for byte the ones the Harbor task ships,
  and the commits of the paused rebase, shown with `git show`, are the
  `<COMMIT-i>` blocks of the Harbor instruction.
* The prompts of the harness are generated from the instruction templates of
  the adapter. In the oracle run of the harness on Lite, the prompt of each of
  the 118 scenarios is the Harbor instruction except for the repository path
  and the length of abbreviated ids (see below).
* `judge.py` is the same file on both sides.

Differences between the two sides in these scenarios:

* **Where the commits are rendered.** The Evaluator runs `git show` in a
  checkout of the repository. The Harbor verifier has no checkout; it reads
  the `.gitattributes` files and the `.mailmap` of the same commits, so that
  hunk headers name the same functions and authors are shown under the same
  names.
* **Abbreviated ids.** Git chooses the length of abbreviated object ids by
  the number of objects in the repository. The harness works in a full clone,
  where the `index` lines of a diff and the rebase todo list show up to 10
  characters in the Lite repositories. The Harbor image holds only the commits
  of the scenario and shows 7. This affects the commits quoted in the
  instruction, the two patch files, the todo list and the histories shown to
  the judge.
* **Histories the Evaluator cannot read.** The Evaluator raises an error when
  `git show` output is not valid UTF-8, and it does not return when the branch
  no longer contains the commit before the chain. The harness records the
  first as an error and stops the second before the Evaluator starts. The
  Harbor verifier scores both as unsolved.
* **Excluded sample.** `coil_kt_coil_file_commit_chain_0003` cannot be set up
  by the original harness (the working tree is modified right after the
  checkout, so the rebase does not start) and has no Harbor tasks.

## Results

Oracle and negative control (environment and verifier check, 1 run each):

| Side | Oracle | No-op agent |
|------|--------|-------------|
| Original (reference harness) | merge 60/60 (`results/oracle-original-side.jsonl`, 2026-10-18). Interactive rebase 59/59 and iterative committing 59/59 with `--oracle-mode` (`results/oracle-original-side-file-commit-chain.jsonl`, 2026-11-24 UTC). The file also holds the excluded sample: its rebase ends with the setup error `cannot rebase: You have unstaged changes` | 0/2 on the smoke samples |
| Harbor adapter (Daytona) | 178/178, no exceptions: merge 60/60, interactive rebase 59/59, iterative committing 59/59 (`results/oracle-harbor-daytona.json`, 2026-11-29 UTC, Harbor 0.27.0, `ORACLE_MODE=true`, on the tasks as registered). Full split: 1,343/1,343, of which 1,342 in `results/oracle-harbor-daytona-full.json` and one in `results/oracle-harbor-daytona-full-rerun.json` (see the adapter README) | 0 on the negative controls in the adapter README |

Six samples (`android_wear_os_samples_merge_0000`, `dask_dask_merge_0000`, `duckduckgo_android_merge_0003`, `farama_foundation_gymnasium_merge_0000`, `jetbrains_exposed_merge_0004`, `vitorpamplona_amethyst_merge_0002`) have a scenario commit that is no longer reachable from any branch of the repository, so the original clone-based setup cannot check it out; the reference harness fetches such commits by id (`ensure_scenario_commits`), which is what the Harbor task images do. Without that fallback these six samples would fail on the original side.

### Parity result

mini-swe-agent 2.4.6 + deepseek-v4-1-flash-261017, 3 runs over the 178 Lite
tasks with the setup described above (original side with
`--hide-ground-truth`; 2026-11-25 to 2026-11-28;
`results/mswea-deepseek-v4.1-flash-lite-*`). Solved tasks per run and mean
solve rate:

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

The run ranges overlap in every scenario and overall (42.70–47.75 vs
42.70–46.07), which is the matching criterion of the adapters guide. The
three Harbor trials of a task are numbered by their start time.

Per language (all 534 runs of a side): original Java 43.3%, Kotlin 38.5%,
Python 54.4%; Harbor Java 44.4%, Kotlin 37.9%, Python 50.0%. Per task, 51
tasks are solved in all three runs on both sides, 73 are solved in none on
both sides, and 176 of the 178 differ by at most one run between the sides.
The other two are interactive rebase tasks:
`fepegar-torchio-file-commit-chain-0001-rebase` (original 1 of 3, Harbor 3 of
3) and `mlflow-mlflow-file-commit-chain-0013-rebase` (original 3 of 3, Harbor
1 of 3). The saved trajectories of both point to variation of the agent from
run to run. The prompts and the original history shown to the judge are the
same on both sides, apart from the length of abbreviated ids. In the torchio
task the six runs group the changes in different ways, and the judge
preferred four of the six histories in both orders. In the mlflow task the
original commits import a module that does not exist, and the agent tried to
repair that in several runs. In one Harbor run it amended the commit the
scenario starts from, so the branch no longer led back to it and was not
judged; in another the judge chose the first history in both orders. No two
runs with the same history got different verdicts.

Order of the runs. Before the experiment each side ran one task of each
scenario as a check (2026-11-25 06:54 UTC). The three runs over all 178 tasks
were then started together on both sides at 07:00 UTC, as one Harbor job with
`n_attempts: 3` and one harness call with `--runs 3`. There was no single
full run in between. The merge tasks had a full experiment in October (below).

Runs that were repeated. The same rules applied on both sides, and the
replaced records are in the two `-superseded.jsonl` files:

| Reason | Original | Harbor |
|--------|----------|--------|
| The judge returned an empty answer in all 6 attempts | 8 | 8 |
| The agent reached its time limit with more than 60 s per model call | 10 | 6 |
| The scenario could not be set up | 16 | 0 |

* The endpoint had stretches in which calls took minutes. A run that reached
  the 30 minute limit with more than 60 s per model call on average was
  repeated; the median over all runs is about 16 s per call. A time limit
  reached at a lower average counts as a result: 5 runs on the original side
  and 2 on the Harbor side.
* 12 of the setup errors are clones of `commaai/openpilot`. Since 2026-11-25
  its default branch refers to a Git LFS object that GitHub does not serve,
  so the checkout after the clone fails. The harness now repeats such a
  checkout with the LFS filter switched off, which leaves the pointer files
  that the Harbor image has as well. 3 are clones of `apache/ignite` into a
  work directory that a stopped process had left, and 1 is a checkout in
  `spring-projects/spring-framework` that worked when repeated.
* The original side started at commit `6c6b90f` of the harness. Commit
  `7ea9315` (`reference-harness-setup-fixes.patch`) was added during the
  experiment: the checkout without LFS objects, and a setup error no longer
  ends its shard process. It changes nothing for a scenario whose setup
  succeeds.
* Both sides were stopped while the endpoint did not answer and while the
  laptop that drove them was asleep. Runs in flight at those moments were
  started again: on the Harbor side with `harbor jobs resume -f <exception>`,
  which also repeated trials whose sandbox failed; on the original side a
  stopped run leaves no record. The original side ran as 6 and later 12 shard
  processes.

How much the rerun rules matter
(`results/mswea-deepseek-v4.1-flash-lite-rerun-sensitivity.json`, computed
from the result files and the superseded records). For every task and run the
first record in time that a rule counts is the result, so a replaced run and
its replacement are never both counted:

| Rule | Original | Harbor | Harbor − original | Outcomes that change |
|------|----------|--------|-------------------|----------------------|
| As reported | 45.51 ± 1.49 | 44.19 ± 0.99 | −1.32 | |
| A slow time limit counts, with the verdict the run was graded with | 45.32 ± 1.35 | 43.82 ± 1.17 | −1.50 | 9 of 1,068 |
| A slow time limit counts as unsolved | 44.76 ± 1.60 | 43.63 ± 0.99 | −1.13 | 11 of 1,068 |
| Only setup errors are replaced; a run whose judge gave no answer counts as unsolved | 45.13 ± 1.53 | 43.82 ± 0.97 | −1.31 | 10 of 1,068 |

The run ranges of the two sides overlap under every rule, overall and in
every scenario. The merge and interactive rebase numbers do not change; the
iterative committing rate is between 42.94 and 45.20 on the original side and
between 40.68 and 42.37 on the Harbor side. In the 16 runs without an answer
the model returned reasoning text and no content. The other runs of the same
tasks were judged.

Lookup of the hidden commits (`results/*-lite-*-leakage-scan.jsonl`): the
scan covers the 357 merge and iterative committing runs of each side, where
the ground truth is hidden from the agent. No run on either side used the id
of a hidden commit in a command or had one in a command's output. The agent
listed refs, the reflog or the remote in 193 runs on the original side and
206 on the Harbor side. In an interactive rebase the original commits are the
agent's input.

Median agent time was 3.4 minutes on the original side and 2.7 minutes on the
Harbor side.

### Earlier experiment: merge tasks

mini-swe-agent 2.4.6 + deepseek-v4-1-flash-260910 with litellm 1.91.1, 3 runs
over the 60 Lite merge samples, before the other two scenarios were added
(original side with `--hide-ground-truth`; 2026-10-26;
`results/mswea-deepseek-v4.1-flash-aligned-*.jsonl`). The original side ran
the reference harness at commit `0375616`, the Harbor side ran Harbor at
commit `357c5e74020fc0890d69fb3a7db610896b9ce57d` with `litellm==1.91.1`
pinned in the install command of its mini-swe-agent agent. The Harbor runs
were graded by the verifier of that time, inside the agent's container; the
checks added since then would change none of the 180 verdicts: all 105
unsolved runs fail the tree comparison, no solved run has a merge in progress
or a parent missing from its history, and no trajectory contains a
replacement ref, a grafts file, a commit-graph or a write to the object
store. Two processes left behind by timed-out commands were killed by hand
on the original side, after about 30 and 55 minutes.

| Side | Run 1 | Run 2 | Run 3 | Mean ± sample SEM (sample std) |
|------|-------|-------|-------|-------------------------------|
| Original (reference harness, ground truth hidden) | 22/60 = 36.67% | 25/60 = 41.67% | 26/60 = 43.33% | **40.56 ± 2.00** (3.47) |
| Harbor adapter (Daytona) | 24/60 = 40.00% | 26/60 = 43.33% | 25/60 = 41.67% | **41.67 ± 0.96** (1.67) |

The run ranges overlap (36.67–43.33 vs 40.00–43.33), which is the matching
criterion of the adapters guide.

Per language (all 180 runs): original Java 25.0%, Kotlin 46.7%, Python
50.0%; Harbor Java 25.0%, Kotlin 50.0%, Python 50.0%. Per task the two
sides agree closely: 21 tasks are solved in all three runs on both sides,
31 are solved in none on both sides, and no task differs by more than one
run between the sides (`results/mswea-deepseek-v4.1-flash-aligned-original-side.jsonl`,
`results/mswea-deepseek-v4.1-flash-aligned-harbor-daytona.jsonl`).

Leakage check (`results/*-aligned-*-leakage-scan.jsonl`):
on the original side the agent still enumerated all refs, the reflog or the
remote in 107 of 180 runs, but with the ground truth hidden none of the 180
runs ever used the ground-truth commit id; on the Harbor side no run
enumerated refs or used it either. No run on either side hit the 30 minute
agent timeout (median agent time about two minutes on both sides; a few
original-side records carry wall-clock durations of several hours because
the laptop slept while they were in flight, see below).

Notes on the runs: the original side ran as four shard processes on
a laptop that went to sleep twice with the lid closed; the agents' API
connections died during the sleeps, the affected shard processes were
killed and relaunched (the harness resumes from its JSONL results), and the
three runs that the sleep had turned into timeouts were removed and re-run
(all three unsolved before and after). The three replaced records are kept
in `results/mswea-deepseek-v4.1-flash-aligned-original-side-superseded.jsonl`
(`micrometer_metrics_micrometer_merge_0054` runs 2 and 3 and
`octodns_octodns_merge_0001` run 1, timed out after 7.5 to 13 hours of
wall-clock time); counting them instead of the re-runs gives the same 22, 25
and 26 solved. On the Harbor side one trial failed
with a Daytona `502` while its sandbox was created and was re-run with
`harbor jobs resume -f DaytonaBadGatewayError`; the job finished with 180
trials and no exceptions.

### Files in `results/`

Oracle checks: `oracle-original-side.jsonl`,
`oracle-original-side-file-commit-chain.jsonl`, `oracle-harbor-daytona.json`,
`oracle-harbor-daytona-full.json` and `oracle-harbor-daytona-full-rerun.json`.

Parity on the 178 Lite tasks, prefix `mswea-deepseek-v4.1-flash-lite-`:
`original-side.jsonl` (one record per scenario and run),
`harbor-daytona.jsonl` and `harbor-daytona-job.json` (every Harbor trial and
the job summary), `original-side-superseded.jsonl` and
`harbor-daytona-superseded.jsonl` (the replaced runs with the reason; not
part of the results), `original-leakage-scan.jsonl` and
`harbor-leakage-scan.jsonl` (lookup scan of the trajectories),
`summary.json` (the numbers of the table above) and
`rerun-sensitivity.json` (the result under other rerun rules).

Judge checks with the judge of the parity runs, on histories saved by the
Harbor trials: `judge-controls.json` (histories that should not be solved)
and `judge-repeatability.json` (saved histories judged once more). The
adapter README, Notes & Caveats, gives the outcomes.

Earlier experiment: `mswea-deepseek-v4.1-flash-aligned-original-side.jsonl`
(every run of the reference harness, one record per sample and run; every
record carries a `teardown_error` because the upstream teardown checks out
`main`, which `--hide-ground-truth` has deleted; the harness then re-clones
for the next sample, and the error occurs after the Evaluator has scored
the run), `mswea-deepseek-v4.1-flash-aligned-original-side-superseded.jsonl`
(the three records of that file's runs that were replaced by a re-run, each
marked `superseded`; not part of the results),
`mswea-deepseek-v4.1-flash-aligned-harbor-daytona.jsonl` and
`-job.json` (every Harbor trial and the job summary), and the two
`-leakage-scan.jsonl` files (per-run lookup scan of the trajectories).
