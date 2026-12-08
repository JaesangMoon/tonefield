"""Read the two original exports and report only aggregate legacy metrics.

Requires openpyxl. Original source files stay outside the public repository.
The exclusion is a sensitivity-analysis rule, not proof that retained rows are human visits.
"""
import argparse
import json
import re
from collections import Counter
from urllib.parse import urlsplit
import openpyxl


def load(path):
    workbook = openpyxl.load_workbook(path,read_only=True,data_only=True)
    result = {sheet.title:[tuple(row) for row in sheet.values if any(value is not None for value in row)] for sheet in workbook}
    workbook.close()
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('earlier')
    parser.add_argument('later')
    parser.add_argument('--host',required=True)
    args = parser.parse_args()
    earlier,later=load(args.earlier),load(args.later)
    old,allrows=earlier['visitors'][1:],later['visitors'][1:]
    expected=('id','landingUrl','ip','referer','time_stamp','utm','device')
    if tuple(later['visitors'][0])!=expected or tuple(earlier['visitors'][0])!=expected:
        raise SystemExit('Unexpected visitors columns')
    added=list((Counter(allrows)-Counter(old)).elements())
    suspect=[r for r in added if r[5]=='everytime' and r[2] not in ('unknown',None,'')]
    kept=list((Counter(allrows)-Counter(suspect)).elements())
    production=[r for r in kept if urlsplit(str(r[1])).netloc==args.host and re.fullmatch('[A-Z0-9]{6}',str(r[0])) and str(r[4]).startswith('2026-')]
    ids={r[0] for r in production}
    events=[r for r in later['events'][1:] if r[1]=='store_finder_click']
    matched=[e for e in events if any(v[0]==e[0] and v[4]<=e[3] for v in production)]
    successes=len({r[0] for r in matched})
    print(json.dumps({'old_rows':len(old),'later_rows':len(allrows),'unchanged_prefix':old==allrows[:len(old)],
        'suspicious_added_rows':len(suspect),'remaining_rows':len(kept),'production_rows':len(production),
        'visitors':len(ids),'matched_event_rows':len(matched),'successes':successes,
        'rate':successes/len(ids) if ids else None,
        'interpretation':'exploratory legacy fake-door browser IDs; authenticity and independence unverified'},ensure_ascii=False,indent=2))
