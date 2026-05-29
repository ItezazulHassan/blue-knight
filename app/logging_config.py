import datetime
import json
import logging


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log: dict = {
            "ts": datetime.datetime.now(datetime.UTC).isoformat(),
            "level": record.levelname,
            "name": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "user_id", "report_id", "section_key", "version", "event", "source"):
            if hasattr(record, key):
                log[key] = getattr(record, key)
        return json.dumps(log)
