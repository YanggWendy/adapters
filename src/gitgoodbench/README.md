# GitGoodBench → Harbor Adapter

## Overview

This adapter converts [GitGoodBench](https://github.com/JetBrains-Research/git-good-bench) into Harbor tasks. GitGoodBench evaluates agents on Git tasks mined from open-source repositories: resolving merge conflicts, cleaning up a branch in an interactive rebase and committing changes in small steps.

- **Benchmark type:** Version control with Git
- **Languages:** Repositories in Python, Java and Kotlin; the agent works with Git in a shell
- **Dataset size:** `jetbrains/gitgoodbench-lite`, GitGoodBench Lite, 178 tasks; `jetbrains/gitgoodbench`, GitGoodBench Full, 1,343 tasks. The two have no sample in common.
- **Source:** [JetBrains-Research/git-good-bench](https://github.com/JetBrains-Research/git-good-bench) and the HuggingFace datasets [`JetBrains/git_good_bench-lite`](https://huggingface.co/datasets/JetBrains/git_good_bench-lite) at `086d113d9e584ad0dde7cd08a693b17546800f2d` and [`JetBrains/git_good_bench`](https://huggingface.co/datasets/JetBrains/git_good_bench) at `09ea69bd80fe88ad86a0919fc57b0eb357b6b04f`, pinned in `adapter.py`
- **Licensing:** Apache-2.0 for the dataset; Apache-2.0, MIT or BSD for the source repositories
- **Adapter scope:** All three scenarios. Seven samples are not converted, so Lite has 178 of the 180 scenarios of the paper and Full 1,343 of 1,350; see [Notes & Caveats](#notes--caveats).
- **Agent type:** Any Harbor agent with a shell. The paper's baseline agent cannot be run, so parity uses mini-swe-agent on both sides. Four Full instructions are longer than Harbor's mini-swe-agent agent can pass; see [Notes & Caveats](#notes--caveats).

Agents work in a shell instead of the original custom tools, the commits to be reproduced are not in the agent's container, and the merge verifier also requires both merge parents in the branch history. [Notes & Caveats](#notes--caveats) lists every difference from the original benchmark.

---

## What is GitGoodBench?

GitGoodBench ([paper](https://aclanthology.org/2025.realm-1.19/)) by JetBrains Research was presented at REALM 2025, co-located with ACL 2025. Each sample is a real situation from the history of a repository:

| Scenario | The agent has to | Scoring | Lite | Converted | Full | Converted |
|----------|------------------|---------|------|-----------|------|-----------|
| Merge conflict resolution | resolve the conflicts of a real merge and conclude it | Exact match with the original merge commit | 60 | 60 | 450 | 445 |
| Interactive rebase | clean up the last 3 to 6 commits of a branch in a paused interactive rebase | LLM judge | 60 | 59 | 450 | 449 |
| Iterative committing | split the uncommitted changes of such commits into small commits | LLM judge | 60 | 59 | 450 | 449 |

The judge compares the agent's history with the original developer's twice, with the positions swapped, and the task is solved only if it prefers the agent's history both times.\*

**Metrics:** Solve rate, the fraction of solved tasks. With GPT-4o and custom tools the paper reports Lite solve rates of 13.33% (merge), 26.67% (interactive rebase) and 23.33% (iterative committing), 21.11% overall.

\* For interactive rebase and iterative committing the oracle reproduces the original commits. Comparing that history with itself would give a tie, so oracle mode accepts an exact match without calling the judge. See [Oracle Verification](#oracle-verification).

---

## Adapter Features

- **Original starting states**: One task per `merge` sample and two per `file_commit_chain` sample, in the state the original harness creates. The image build fails if the conflict hunks or patch files differ from what the original setup produces.
- **Original prompts**: The scenario context and wording of the original prompts; only the section on the custom tools is replaced.
- **Ported verifiers**: The scoring of the original `Evaluator`, run in a separate container on the `.git` directory the agent left.
- **Hidden ground truth**: The agent's container holds none of the commits to be reproduced, and the agent can reach model APIs only.
- **Oracle solution** for every task.

---

## Generated Task Structure

```
gitgoodbench-lite/                # or gitgoodbench/ for Full
├── <sample>-merge-NNNN/          # Merge conflict resolution
│   ├── task.toml                 # Separate verifier, `.git` handed over as artifact
│   ├── instruction.md            # Original prompt with the conflict hunks
│   ├── environment/              # Dockerfile, setup_scenario.py, scenario.json
│   ├── solution/                 # solve.sh, ground_truth.bundle (the original merge)
│   └── tests/                    # Dockerfile, test.sh, evaluate.py, config.json
├── <sample>-rebase/              # Interactive rebase
│   ├── task.toml                 # Separate verifier, `.git` handed over as artifact
│   ├── instruction.md            # Original prompt with the commits of the paused rebase
│   ├── environment/              # Dockerfile, setup_scenario.py, setup_chain.py, scenario.json
│   ├── solution/                 # solve.sh
│   └── tests/                    # Dockerfile, test.sh, evaluate_history.py, judge.py, fetch_ground_truth.py, evaluate.py, config.json
└── <sample>-chunk/               # Iterative committing
    ├── task.toml                 # Separate verifier, `.git` handed over as artifact
    ├── instruction.md            # Original prompt with the scenario context
    ├── environment/              # Dockerfile, setup_scenario.py, setup_chain.py, scenario.json, file_changes.patch, all_changes.patch
    ├── solution/                 # solve.sh, ground_truth.bundle (the original commits)
    └── tests/                    # as in -rebase
```

A `merge` sample gives one task, a `file_commit_chain` sample gives `<sample>-rebase` and `<sample>-chunk`. Task names are `jetbrains/gitgoodbench__<task-id>` in both datasets, for example `jetbrains/gitgoodbench__spulec-freezegun-merge-0000`.

The adapter directory:

```
src/gitgoodbench/
├── README.md
├── adapter_metadata.json
├── parity_experiment.json        # Parity results
├── pyproject.toml, uv.lock
├── run_gitgoodbench.yaml         # Job configuration: oracle on Lite
├── parity/                       # Parity details, job files and result files
├── src/gitgoodbench/
│   ├── adapter.py                # Converts samples to tasks; pinned dataset revisions, excluded samples
│   ├── main.py                   # CLI: uv run gitgoodbench
│   ├── task-template/            # Merge tasks; tests/evaluate.py is the verifier
│   └── task-template-file-commit-chain/   # Interactive rebase and iterative committing; tests/evaluate_history.py and judge.py
└── tests/                        # Unit tests
```

---

## Run Evaluation / Harness in Harbor

### Local Example

This works before the dataset is published. Start in the root of the adapters repository, generate one task and run the oracle on it:

```bash
cd src/gitgoodbench
uv run gitgoodbench --task-ids spulec-freezegun-merge-0000    # Writes datasets/gitgoodbench-lite/spulec-freezegun-merge-0000
cd ../..
ORACLE_MODE=true harbor run -p datasets/gitgoodbench-lite/spulec-freezegun-merge-0000    # Oracle, reward 1.0
```

The tasks limit the agent's network, which Docker Desktop for macOS cannot enforce. Add `-e daytona` there, or use OrbStack or a Linux host.

### Running with Datasets Registry

After the dataset is published:

```bash
# Oracle
ORACLE_MODE=true harbor run -d jetbrains/gitgoodbench-lite

# Your agent and model (OPENAI_API_KEY is for the LLM judge)
export OPENAI_API_KEY="your_api_key"
harbor run -d jetbrains/gitgoodbench-lite -a <agent-name> -m <model-name>

# GitGoodBench Full
harbor run -d jetbrains/gitgoodbench -a <agent-name> -m <model-name>

# Single task
harbor run -t jetbrains/gitgoodbench__spulec-freezegun-merge-0000 -a <agent-name> -m <model-name>
```

### Using Job Configurations

From the adapters repository root:

```bash
ORACLE_MODE=true harbor run -c src/gitgoodbench/run_gitgoodbench.yaml
```

Or without a config, on generated tasks:

```bash
harbor run -p datasets/gitgoodbench-lite -a <agent-name> -m <model-name>
```

### Running Individual Trials

```bash
harbor trial start -p datasets/gitgoodbench-lite/spulec-freezegun-merge-0000 -a <agent-name> -m <model-name>
```

The agent can reach `api.anthropic.com` and `api.openai.com` only; add another provider with `--allow-agent-host <host>`. The settings of the judge are under [Installation / Prerequisites](#installation--prerequisites).

---

## Usage: Create Task Directories

```bash
# From the adapters repository root
cd src/gitgoodbench

# Generate all GitGoodBench Lite tasks (178) into datasets/gitgoodbench-lite
uv run gitgoodbench

# Generate all GitGoodBench Full tasks (1,343) into datasets/gitgoodbench
uv run gitgoodbench --split full

# Generate specific tasks, or one scenario
uv run gitgoodbench --task-ids spulec-freezegun-merge-0000
uv run gitgoodbench --scenario-types merge
```

### Command-Line Options

- `--split`: `lite` (default) or `full`
- `--task-ids`: Harbor task names, task ids or original sample ids
- `--scenario-types`: `merge`, `rebase` or `chunk` (iterative committing)
- `--limit`: Generate only the first N tasks
- `--output-dir`: Default `datasets/gitgoodbench-lite`, or `datasets/gitgoodbench` for `--split full`
- `--overwrite`: Overwrite existing task directories
- `--dataset-path`: Read the samples from a local `.jsonl`, `.json`, `.parquet` or `.csv` export instead of HuggingFace; the ground truth is still fetched from GitHub

---

## Evaluation Logic

The verifier runs in its own container (`environment_mode = "separate"`) on the `.git` directory the agent left, which Harbor saves as `artifacts/repo.git`.

- **Merge conflict resolution** (`tests/evaluate.py`): Solved if the tree of `current-scenario-branch` is the tree of the original merge commit, the merge is concluded (no unmerged paths, no merge, cherry-pick, revert or rebase in progress) and both merge parents are in the branch history.
- **Interactive rebase and iterative committing** (`tests/evaluate_history.py`): Both histories are rendered with `git show`, newest commit first; for iterative committing only the diff of the scenario's file is shown. The judge gets the prompt of the original `Evaluator` twice, with the positions swapped, and the task is solved if it prefers the agent's history both times. An interactive rebase still in progress is unsolved.
- **Reward**: Binary, written to `/logs/verifier/reward.txt`. `verifier/details.json` records what the verifier found, both answers of the judge and the model id the endpoint reports. If the judge cannot be reached or gives no verdict, no reward is written and the trial ends with an error.

---

## Comparison with Original Benchmark (Parity)

The baseline agent of the paper cannot be run: its LLM client, agent loop and data source are not in the released code, which the first author confirmed. The original side is therefore a reference harness that adds those pieces and runs a standard CLI agent in the original scenario container, with the original setup and scoring. Both sides ran mini-swe-agent 2.4.6 with litellm 1.111.0 and `deepseek-v4.1-flash`, served as `deepseek-v4-1-flash-261017`; the judge was requested under the same name. Results are in `parity_experiment.json`.

| Agent | Model | Metric | Number of Runs | Dataset Size | Original Benchmark Performance | Harbor Adapter Performance |
|-------|-------|--------|----------------|--------------|--------------------------------|----------------------------|
| mini-swe-agent@2.4.6 | deepseek-v4-1-flash-261017 | Solve rate (%) | 3 | 178 tasks (100% of Lite) | 45.51 ± 1.4864 | 44.19 ± 0.9909 |
| mini-swe-agent@2.4.6 | deepseek-v4-1-flash-261017 | Solve rate (%) | 3 | 120 tasks (8.9% of Full) | 41.94 ± 1.0015 | 41.67 ± 0.8333 |

Per scenario, mean ± SEM in %:

| Scenario | Lite tasks | Lite, original | Lite, Harbor | Full tasks | Full, original | Full, Harbor |
|----------|------------|----------------|--------------|------------|----------------|--------------|
| Merge | 60 | 37.22 ± 1.4699 | 38.33 ± 1.9245 | 40 | 15.83 ± 0.8333 | 18.33 ± 0.8333 |
| Interactive rebase | 59 | 54.24 ± 3.3898 | 51.98 ± 0.5650 | 40 | 64.17 ± 1.6667 | 60.83 ± 1.6667 |
| Iterative committing | 59 | 45.20 ± 0.5650 | 42.37 ± 2.9357 | 40 | 45.83 ± 3.3333 | 45.83 ± 1.6667 |

- **Lite**: Per-run solve rates: original 42.70, 46.07, 47.75; Harbor 42.70, 46.07, 43.82. The run ranges overlap overall and in every scenario, and 176 of the 178 tasks differ by at most one run.
- **Full**: The review asked for a parity run on harder tasks. 120 of the 1,343 tasks of `jetbrains/gitgoodbench` were drawn from samples labelled hard, 40 per scenario, with seed `20261130` (`parity/full-hard/select_sample.py`); the oracle covers all 1,343, the 493 hard ones among them. The original side ran in the image, limits and network policy of the Harbor tasks. Per-run solve rates: original 42.50, 43.33, 40.00; Harbor 42.50, 42.50, 40.00. The run ranges overlap overall and in iterative committing; in merge and in interactive rebase they share one value (17.50 and 62.50). 116 of the 120 tasks differ by at most one run. This run showed a defect of the verifier: a commit of the agent that brings back an earlier state of a file or directory could not be read, and the run scored 0. The verifier is fixed, four Harbor runs were graded again with it, and three of them changed from 0 to 1.

Two points deviate from the adapter guide:

- **Order of the runs**: The guide asks for a check on 5 to 10 tasks, then one full run, then three. For Lite each side ran 3 tasks as a check, and the three full runs were then started together on both sides. The Full run followed the order of the guide.
- **Model id**: `deepseek-v4.1-flash` is an alias and the endpoint offers no dated id. All 1,068 Lite runs report `deepseek-v4-1-flash-261017` for the agent. For the judge of the Lite runs the id was saved only in the 16 requests that failed, which name the same id; for its other requests it is not known. In the Full run the id is saved for every judge request, and it is the same one.

To run the adapted benchmark, with `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `JUDGE_MODEL=deepseek-v4.1-flash` set:

```bash
# From the adapters repository root: generate the 178 Lite tasks, then 3 attempts on Daytona with Harbor 0.27.0
cd src/gitgoodbench && uv run gitgoodbench && cd ../..
uvx --from 'harbor[daytona]==0.27.0' harbor run -c src/gitgoodbench/parity/run_gitgoodbench_parity.yaml
```

The commands of the original side, those of the Full run and what to change for a new parity run are in [`parity/README.md`](parity/README.md#reproduction), which also has the setup of both sides, their differences, the repeated runs, the judge checks and the revision each experiment used.

### Oracle Verification

On Daytona with Harbor 0.27.0 and `ORACLE_MODE=true`:

| Split | Merge | Interactive rebase | Iterative committing | Total |
|-------|-------|--------------------|----------------------|-------|
| Lite, `jetbrains/gitgoodbench-lite` | 60/60 | 59/59 | 59/59 | 178/178 (100%) |
| Full, `jetbrains/gitgoodbench` | 445/445 | 449/449 | 449/449 | 1,343/1,343 (100%) |

Both runs predate the last change to the verifier of the judge-scored tasks, which fetches the earlier history of a repository when the agent's commits refer to it. A history that does not need it is graded on the same path as before, and the saved repositories of all judge-scored oracle trials, 118 in Lite and 898 in Full, pass the check that decides this. The Full run also predates the change before that one; its saved repositories were graded again with that verifier and all got the same verdict. The original side passes as well: 60/60 merge samples and both scenarios of the 59 `file_commit_chain` samples.

For a merge task the oracle commits the ground-truth merge. For the other two scenarios it leaves the original history, which the judge can only call a tie, unsolved by the rule of the paper. The first author agreed that a tie may count as solved, so `ORACLE_MODE=true` accepts exactly the original commits without asking the judge. An oracle run therefore does not test the judge path. The parity runs do, on all 118 judge-scored Lite tasks, and so do the unit tests with fixed judge answers.

Negative controls: on Daytona, ten wrong submissions for one merge task, `spulec-freezegun-merge-0000`, scored 0 and its reference solution scored 1 (`results_collection/verifier-controls-harbor-daytona.json` in the parity artifacts, with the merge verifier before its last change). The unit tests (`uv run --with pytest pytest tests`) run both verifiers on local repositories: forged or unreadable Git data is not solved, a judge without a verdict leaves no reward, and an empty or incomplete history is left to the judge, as in the original.

---

## Installation / Prerequisites

- Python 3.13+ and `uv`
- `git`, with access to GitHub and HuggingFace
- An environment that supports per-phase network policies: Docker on Linux, OrbStack, Daytona, E2B or Modal
- Harbor 0.27.0 or newer, for the separate verifier:
  ```bash
  uv tool install "harbor>=0.27.0"
  ```
- API keys for the evaluated agent and model. The verifier of the two judge-scored scenarios calls the judge through an OpenAI-compatible chat completions API and reads these variables from the environment of `harbor run`; merge tasks need none.

| Variable | Required | Meaning |
|----------|----------|---------|
| `OPENAI_API_KEY` | For agent runs | API key of the judge |
| `OPENAI_BASE_URL` | No | Endpoint of the judge (default `https://api.openai.com/v1`) |
| `JUDGE_MODEL` | No | Judge model (default `gpt-4o`, the model of the paper's baseline) |
| `ORACLE_MODE` | For oracle runs | `true` counts the original history as solved without asking the judge |

### Task Images

Each task builds its own image on `python:3.12-slim-bookworm` with Git 2.39 from Debian bookworm; other Git versions can cut conflict hunks differently. Builds fetch history from GitHub and can take several minutes and a few GB of disk; the tasks request 10 GB.

---

## Troubleshooting

- **`could not fetch <commit>` during generation or image build**: GitHub is unreachable or rate limiting; run again. If the commit was removed upstream, the sample cannot be built.
- **`network_mode='allowlist' is not supported by docker environment`**, or **`this environment cannot change network policy after start`**: Docker Desktop for macOS cannot enforce the allowlist. Use OrbStack, a Linux host or Daytona (`-e daytona`).
- **Image build fails with `The conflict hunks in the image differ`**: The Git in the image cut the conflicts differently from the Git that generated the task. Regenerate the task.
- **`OPENAI_API_KEY is not set`, or the oracle scores 0 on the judge-scored tasks**: Set `OPENAI_API_KEY` for agent runs, or `ORACLE_MODE=true` for an oracle run.
- **A trial scored 0**: `verifier/details.json` records what the verifier found, including both answers of the judge. `verifier/agent_history.txt` and `verifier/ground_truth_history.txt` are the two histories it compared.

---

## Notes & Caveats

1. **Shell instead of custom tools**: The tool section of each prompt is replaced by where the checkout is and how to finish the task with Git; the rest is unchanged. For interactive rebase, `reword` and `squash` are written as `pick` or `fixup` followed by `exec git commit --amend -m`, as the original tool writes them, because no editor is available.
2. **Merge scoring**: The original reads `git status`, the verifier reads the index and the merge state files. Requiring both merge parents in the branch history is new, so committing the right files without merging does not count. This decided no verdict in the parity runs.
3. **Judge limitations**: Inherited from the benchmark; the scoring is unchanged. Nothing checks that the agent committed all the changes, and commit messages and diffs go into the judge's request as they are. In checks with the judge of the parity runs it rejected empty histories and ignored a note addressed to the evaluator, but accepted a history with changes missing in 2 of 8 requests. At temperature 0 it does not always repeat a verdict: of 46 saved histories judged once more, 43 got the same reward. `parity/README.md` has the checks.
4. **Judge model**: The paper names none; its baseline is GPT-4o, so `JUDGE_MODEL` defaults to `gpt-4o`, asked at temperature 0 with the original response schema.
5. **`ORACLE_MODE`**: For oracle runs only. In an agent run it would let an interactive rebase that changes nothing pass.
6. **Verifier robustness**: The verifier takes trees and parents from commit objects whose content matches their id, and does not use the agent's Git configuration, hooks or any ref but the graded branch. The unit tests cover a forged commit-graph, replacement refs, grafts, a tampered commit, hostile configuration and repositories Git cannot read; each ends in a verdict that follows the real commits. The original commits of a judge-scored task are fetched into the verifier image at build time. Git does not store an object twice, so a commit of the agent that brings back an earlier state of the project refers to objects of the earlier history, which stays in the agent's container. The verifier then fetches that history from GitHub and reads the commits with it.
7. **Ground truth**: The agent's container holds only the history the scenario needs, in `/opt/scenario/history.git`, borrowed through Git alternates. The build prunes the original merge commit and fails if it is still present; its id stays in a lower image layer (`scenario.json`) that the container does not show. For iterative committing the build fetches only the commit before the chain, and a unit test checks that the original commits are absent; in an interactive rebase they are the agent's input. With open network access an agent could fetch the answer from GitHub, hence the allowlist. A scan of the parity trajectories found no run using a hidden commit id. With so few commits, diffs and the rebase todo list show 7-character ids where a full clone shows up to 10.
8. **Parity environment**: The original-side container of the Lite parity runs had no Python (`python: not found` in 359 of its 534 runs), while the Harbor image has it. In 111 of the 177 interactive rebase runs of the original side a step stopped on a "local changes would be overwritten" error that no Harbor run shows; the cause was not tracked down. See `parity/README.md`. In the Full run the original side ran in the Harbor image on a Linux filesystem, and neither message appears in any run.
9. **Build-time checks**: The image build replays the merge and fails if its conflict hunks differ from the ones quoted in the instruction. For all 508 converted `file_commit_chain` samples the patch files and the quoted commits are byte for byte what the original setup produces.
10. **Excluded samples** (`EXCLUDED_SAMPLES` in `adapter.py`): Seven samples are not converted, one in Lite and six in Full. A `file_commit_chain` sample gives two tasks.
    - `coil-kt-coil-file-commit-chain-0003` (Lite): the repository's `.gitattributes` marks every file as text with LF line endings, so binary files it does not list as binary (`.mp4`, `.gif`, `.heic`, `.ico`) show as modified right after a checkout. The original harness cannot start the rebase (`cannot rebase: You have unstaged changes`), and the patch files of iterative committing would contain unrelated changes.
    - `elastic-elasticsearch-hadoop-file-commit-chain-0001` (Full): the changes are not valid UTF-8, which the original harness cannot read.
    - `alluxio-alluxio-merge-0000`, `pinterest-teletraan-merge-0003` and `spring-projects-spring-security-merge-0036` (Full): replaying the merge gives fewer conflict hunks than the dataset records (1 of 2, 2 of 5 and 5 of 6, with Git 2.39 and 2.50), so the instruction cannot quote the recorded hunks.
    - `apache-sedona-merge-0000` (Full): the files the dataset lists as conflicted are not in conflict.
    - `microsoft-olive-merge-0000` (Full): the repository is no longer on GitHub.
11. **Dataset irregularities**: `micrometer-metrics-micrometer-merge-0054` and `mockito-mockito-merge-0002` have one conflict the dataset does not list, recorded in `task.toml` under `metadata.unlisted_conflict_files` (25 tasks in Full). `montrealcorpustools-montreal-forced-aligner-file-commit-chain-0000` has 0 hunks to commit, as in the original prompt; Full has two more such samples.
12. **Long instructions**: An interactive rebase instruction quotes every commit of the rebase, up to 88 KB in Lite. Four instructions in Full exceed 128 KB, more than one command line argument can hold on Linux: both tasks of `apache-groovy-file-commit-chain-0000` and the rebase tasks of `apache-iceberg-file-commit-chain-0003` and `mekanism-mekanism-file-commit-chain-0005`. Harbor's mini-swe-agent agent passes the instruction as one argument (`--task=<text>`), so the Full parity run, which has the two Groovy tasks, gave it to the agent in a config file ([`parity/full-hard/ggb_parity_agent.py`](parity/full-hard/ggb_parity_agent.py)). `jetbrains/gitgoodbench` has these four tasks unchanged: with Harbor's mini-swe-agent agent they stop before the agent starts, unless the instruction is passed another way as in that run.
13. **Earlier experiment**: A first parity experiment covered the 60 Lite merge tasks only. Its final repositories were not saved, so its runs cannot be graded again; see [`parity/README.md`](parity/README.md#earlier-experiment-merge-tasks-only).

---

## Citation

```bibtex
@inproceedings{lindenbauer-etal-2025-gitgoodbench,
    title = "{G}it{G}ood{B}ench: A Novel Benchmark For Evaluating Agentic Performance On Git",
    author = "Lindenbauer, Tobias  and
      Bogomolov, Egor  and
      Zharov, Yaroslav",
    booktitle = "Proceedings of the 1st Workshop for Research on Agent Language Models (REALM 2025)",
    month = jul,
    year = "2025",
    address = "Vienna, Austria",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.realm-1.19/",
    doi = "10.18653/v1/2025.realm-1.19",
    pages = "272--288"
}
```

---

## Links

- [GitGoodBench repository](https://github.com/JetBrains-Research/git-good-bench/tree/b11ae6cd92be2b8b96e237d379427e04ad59c455), at `b11ae6c`
- [GitGoodBench paper](https://aclanthology.org/2025.realm-1.19/)
- HuggingFace datasets: [GitGoodBench Lite](https://huggingface.co/datasets/JetBrains/git_good_bench-lite) and [GitGoodBench](https://huggingface.co/datasets/JetBrains/git_good_bench)
- Reference harness: the `harbor-parity` branch of [YanggWendy/git-good-bench](https://github.com/YanggWendy/git-good-bench/tree/harbor-parity), `7ea9315` for the Lite runs and `a2a7e15` for the Full run
- [Adapter PR](https://github.com/harbor-framework/adapters/pull/78) and [dataset PR](https://github.com/harbor-framework/harbor-datasets/pull/277)
- Parity artifacts: [parity-experiments PR 281](https://huggingface.co/datasets/harborframework/parity-experiments/discussions/281). That repository does not accept uploads at the moment, so the files are at [yanggwendy/gitgoodbench-parity](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/b46d689593dae35063c74f301e263a0ed1a62851/adapters/gitgoodbench), revision `b46d689`, in the same layout.

---

## Authors & Contributions

This adapter is developed and maintained by [Wenting Yang](mailto:yanggwendy0213@gmail.com).

**Issues and Contributions:**

- Submit Issues and Pull Requests to the main repository
- Follow the project's coding style and commit guidelines

---

## Acknowledgement

API inference compute for running parity tests is generously supported by [2077AI](https://www.2077ai.com/).
