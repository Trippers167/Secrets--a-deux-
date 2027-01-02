"""Offline summary of authorized Render aggregate logs, not unique people."""
import argparse
import json
from collections import Counter
from datetime import date
from growth_metrics import EVENTS, SOURCES


def summarize(lines):
    total = Counter()
    seen = set()
    for line in lines:
        if 'SAD_GROWTH ' not in line: continue
        try:
            batch = json.loads(line.split('SAD_GROWTH ', 1)[1].strip())
            if batch['schema'] != 1: continue
            key = (str(batch['run']), int(batch['sequence']))
            if key in seen: continue
            rows = []
            for row in batch['counts']:
                day, source, event, count = row['day'], row['source'], row['event'], row['count']
                day = date.fromisoformat(day).isoformat()
                if source not in SOURCES or event not in EVENTS or type(count) is not int or count < 0:
                    raise ValueError('invalid row')
                rows.append(((day, source, event), count))
            seen.add(key)
            for k, n in rows: total[k] += n
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    return total


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs',type=argparse.FileType('r'),help='Private authorized host log export')
    args=parser.parse_args()
    counts=summarize(args.logs)
    print('day,source,event,count')
    for (day, source, event), n in sorted(counts.items()):
        print(f'{day},{source},{event},{n}')
