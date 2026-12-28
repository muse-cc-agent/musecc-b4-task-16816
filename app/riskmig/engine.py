"""Legacy v1 to v2 risk event migration engine.

Baseline stub shipped to the solver. The migration contract lives in
instruction.md. This stub intentionally does not satisfy it.
"""


def convert_minor(amount_cents, currency):
    return amount_cents


def risk_band(score, signal_count=0, signals=()):
    return "low"


def normalize_record(record, seq=0):
    return dict(record)


def migrate_file(input_path, output_path, quarantine_path,
                 checkpoint_path=None, batch_size=500, resume=False):
    raise NotImplementedError("migration engine not implemented")
