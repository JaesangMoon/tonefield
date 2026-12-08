"""Exact one-sided binomial test and Wilson 95% interval using Python stdlib."""
import argparse
import csv
import json
import math


def analyze(n, k, baseline):
    if n <= 0 or not 0 <= k <= n or not 0 < baseline < 1:
        raise ValueError('Require n > 0, 0 <= k <= n and 0 < baseline < 1.')
    if k == 0:
        p_value = 1.0
    else:
        logs = [math.lgamma(n+1)-math.lgamma(i+1)-math.lgamma(n-i+1)+i*math.log(baseline)+(n-i)*math.log1p(-baseline) for i in range(k,n+1)]
        maximum = max(logs)
        p_value = min(1.0, math.exp(maximum)*math.fsum(math.exp(v-maximum) for v in logs))
    proportion = k/n
    z = 1.959963984540054
    center = (proportion+z*z/(2*n))/(1+z*z/n)
    half = z*math.sqrt(proportion*(1-proportion)/n+z*z/(4*n*n))/(1+z*z/n)
    return {'visitors':n,'successes':k,'conversion':proportion,'baseline':baseline,
            'alternative':'greater','exact_binomial_p':p_value,
            'wilson_95_low':max(0,center-half),'wilson_95_high':min(1,center+half),
            'reject_at_0_05':p_value<0.05}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='H0: p <= baseline; H1: p > baseline. Freeze baseline before collecting data.')
    parser.add_argument('--csv', help='Aggregate CSV downloaded from the admin screen')
    parser.add_argument('--visitors',type=int)
    parser.add_argument('--successes',type=int)
    parser.add_argument('--baseline',required=True,type=float,help='Your pre-registered comparison rate, e.g. 0.10')
    args=parser.parse_args()
    if args.csv:
        with open(args.csv,encoding='utf-8-sig',newline='') as source:
            rows=list(csv.DictReader(source))
        if len(rows)!=1:
            parser.error('Use one cohort/window per file. Summing overlapping windows double-counts users.')
        n,k=int(rows[0]['visitors']),int(rows[0]['successes'])
    else:
        n,k=args.visitors,args.successes
    if n is None or k is None:
        parser.error('Supply --csv OR both --visitors and --successes.')
    try:
        print(json.dumps(analyze(n,k,args.baseline),ensure_ascii=False,indent=2))
    except ValueError as error:
        parser.error(str(error))
