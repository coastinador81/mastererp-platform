"""Source-compatible PostgreSQL/ISO instants, including Python 3.10 readers."""
from datetime import datetime, timezone
import re


def parse_instant(value):
    if not isinstance(value, str):
        raise ValueError('Timestamp string required')
    normalized = value.replace('Z', '+00:00')
    normalized = re.sub(r'\.(\d{1,5})(?=[+-]\d{2}:\d{2}$)',
                        lambda match: '.' + match.group(1).ljust(6, '0'), normalized)
    result = datetime.fromisoformat(normalized)
    if result.tzinfo is None:
        raise ValueError('Timestamp timezone required')
    return result.astimezone(timezone.utc)
