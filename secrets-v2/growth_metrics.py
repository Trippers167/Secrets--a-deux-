"""Optional beta-only anonymous event counters (not unique-person analytics).

No IPs, nicknames, room IDs, session tokens, answers, referrers or raw UTM
values are accepted or retained. Flush aggregate deltas to private host logs.
"""
import json
import secrets
from collections import Counter
from datetime import datetime, timezone

SOURCES = frozenset(('direct', 'tiktok', 'youtube', 'facebook', 'instagram',
                     'press', 'invite', 'challenge', 'other'))
EVENTS = frozenset(('page_request', 'room_created', 'player_joined',
                    'match_started', 'player_seats_started', 'match_completed',
                    'rematch_started', 'match_interrupted'))


def source(value):
    return value if isinstance(value, str) and value in SOURCES else 'other'


class GrowthMetrics:
    def __init__(self, emit=None):
        self.pending = Counter()
        self.emit = emit if emit is not None else lambda line: print(line, flush=True)
        self.run = secrets.token_hex(8)  # process only, never a browser identifier
        self.sequence = 0

    def record(self, event, channel='direct', amount=1):
        if event not in EVENTS or type(amount) is not int or not 1 <= amount <= 12:
            return
        day = datetime.now(timezone.utc).date().isoformat()
        self.pending[(day, source(channel), event)] += amount

    def flush(self):
        if not self.pending:
            return
        self.sequence += 1
        counts = [{'day': d, 'source': s, 'event': e, 'count': n}
                  for (d, s, e), n in sorted(self.pending.items())]
        self.emit('SAD_GROWTH ' + json.dumps({'schema': 1, 'run': self.run,
                                               'sequence': self.sequence,
                                               'counts': counts}, separators=(',', ':')))
        self.pending.clear()


def room_event(room, event, amount=1):
    metrics = room.get('_growth_metrics')
    if metrics is not None:
        metrics.record(event, room['_growth_source'], amount)
