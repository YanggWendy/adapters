# Earlier parity experiment: merge tasks only

A first parity experiment on 2026-10-26 covered the 60 merge tasks of GitGoodBench Lite, before the other two scenarios were added. The experiment on all 178 tasks in [README.md](README.md) replaces it. This file and the second entry of `parity_experiment.json` keep it as a record.

## Setup

- Agent and model: mini-swe-agent 2.4.6 with litellm 1.91.1 and `deepseek-v4-1-flash-260910`, 3 runs per side, 30 minute agent limit
- Original side: reference harness at commit `323a7f8`, published as `0375616` with a README section added, run with `--hide-ground-truth`
- Harbor side: Harbor at commit `357c5e74020fc0890d69fb3a7db610896b9ce57d` on Daytona, with `litellm==1.91.1` pinned in the install command of its mini-swe-agent agent
- Verifier: the one of that time, which ran inside the agent's container. The separate verifier, the check that the merge is concluded and the current repository layout were added on 2026-11-22.

## Result

| Side | Run 1 | Run 2 | Run 3 | Mean ± sample SEM (sample std) |
|------|-------|-------|-------|-------------------------------|
| Original (reference harness, ground truth hidden) | 22/60 = 36.67% | 25/60 = 41.67% | 26/60 = 43.33% | **40.56 ± 2.00** (3.47) |
| Harbor adapter (Daytona) | 24/60 = 40.00% | 26/60 = 43.33% | 25/60 = 41.67% | **41.67 ± 0.96** (1.67) |

The run ranges overlap (36.67–43.33 vs 40.00–43.33). Per language over all 180 runs: original Java 25.0%, Kotlin 46.7%, Python 50.0%; Harbor Java 25.0%, Kotlin 50.0%, Python 50.0%. 21 tasks are solved in all three runs on both sides, 31 in none, and no task differs by more than one run between the sides. No run reached the 30 minute agent limit; median agent time was about two minutes on both sides.

## Limits of this experiment

- **Final repositories were not saved.** The runs cannot be graded again with the current verifier. The saved trajectories and verifier output show no run that the checks added since would grade differently: all 105 unsolved Harbor runs fail the tree comparison, and no trajectory of a solved run shows a merge left in progress, a parent missing from the history, a replacement ref, a grafts file, a commit-graph or a write to the object store. This is a scan of the saved files, not a regrade.
- **Ref name.** The incoming parent was kept reachable through `refs/gitgoodbench/incoming` on both sides, and the name appeared in the output of a command in 64 of the 180 runs on each side, so those agents could read the benchmark's name. The ref is now `refs/scenario/incoming`.
- **Lookup of the hidden commit** (`results_collection/*-leakage-scan.jsonl`): the scan found the agent listing all refs, the reflog or the remote in 107 of the 180 original-side runs and in no Harbor run. It found no run on either side that used the id of the ground-truth commit.
- **Replaced runs.** Three original-side runs lost their model connection while the host was suspended and ended as timeouts after 7.5 to 13 hours of wall-clock time. They were run again, unsolved before and after. The replaced records are in `original_parity/superseded/superseded.jsonl`, and counting them instead of the repeats gives the same 22, 25 and 26 solved. One Harbor trial failed with a Daytona `502` while its sandbox was created and was run again with `harbor jobs resume`; the job finished with 180 trials and no exceptions.

## Files

The files are in the artifact repository, under [`earlier_merge_experiment/`](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/b46d689593dae35063c74f301e263a0ed1a62851/adapters/gitgoodbench/earlier_merge_experiment) at revision `b46d689`:

- `original_parity/results.jsonl`: one record per sample and run. Every record carries a `teardown_error`, because the upstream teardown checks out `main`, which `--hide-ground-truth` has deleted. The error occurs after the Evaluator has scored the run, and the harness then clones again for the next sample.
- `original_parity/superseded/superseded.jsonl`: the three replaced records, each marked `superseded`; not part of the results
- `results_collection/mswea-deepseek-v4.1-flash-aligned-harbor-daytona.jsonl` and `harbor_parity/result.json`: every Harbor trial and the job summary
- `results_collection/mswea-deepseek-v4.1-flash-aligned-original-leakage-scan.jsonl` and `-harbor-leakage-scan.jsonl`: the lookup scan of the trajectories
