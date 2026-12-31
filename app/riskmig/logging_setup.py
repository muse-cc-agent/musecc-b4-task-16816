"""Structured one line logging for the CLI and the HTTP service.

Logs go to stderr so stdout stays reserved for the single JSON object
the CLI contract promises. Each line is a JSON object with a level, a
message, and caller supplied fields.
"""
import json
import logging
import sys


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {"level": record.levelname, "msg": record.getMessage()}
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        return json.dumps(payload, sort_keys=True)


def get_logger(name="riskmig"):
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log_event(logger, message, **fields):
    logger.info(message, extra={"fields": fields})
