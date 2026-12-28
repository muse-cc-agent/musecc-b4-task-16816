# Model trial report

Each attempt ran the full behavior suite in an isolated throwaway copy. Numbers below are copied from the measured run in audit/model_trial_log.jsonl.

1. baseline_stub: exit 1, 33 tests, 0.706 seconds suite time.
1. partial_mapping_only: exit 1, 33 tests, 2.042 seconds suite time.
1. reference: exit 0, 33 tests, 4.322 seconds suite time.
1. alt_impl: exit 0, 33 tests, 3.780 seconds suite time.

Reading: the stub and the mapping only attempt fail, which shows the suite cannot be passed by field renaming alone. Dedupe, tombstone, quarantine, checkpoint, and bench behavior are all load bearing. Both complete implementations pass, so the contract admits more than one internal design.
