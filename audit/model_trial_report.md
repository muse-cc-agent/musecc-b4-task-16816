# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 17797 / 65 | 5.805 s | edited 0 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 17547 / 4310 | 90.53 s | edited 2 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 20888 / 93 | 7.104 s | edited 0 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 16940 / 859 | 21.321 s | edited 1 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 56.894 s | exit 0; #15 resolving provenance for metadata file / #15 DONE 0.0s |

## Calibration Summary

- Total API-metered tokens consumed: `73172` input tokens, `5327` output tokens.
- Distinct files modified autonomously by the blind model: `3` (`app/riskmig/checkpoint.py, app/riskmig/currency.py, app/riskmig/engine.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`26219` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 0` (`exit 0; #15 resolving provenance for metadata file | #15 DONE 0.0s`).
