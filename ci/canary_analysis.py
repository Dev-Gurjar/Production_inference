import json, csv
from statistics import mean

# Load baseline and canary results (CSV: latency_ms,error)
def load_results(path):
    with open(path) as f:
        reader = csv.DictReader(f)
        return [float(r['latency_ms']) for r in reader if r['error']=='0']

baseline = load_results('baseline.csv')
canary = load_results('canary.csv')

p95_base = sorted(baseline)[int(0.95*len(baseline))]
p95_canary = sorted(canary)[int(0.95*len(canary))]
err_base = 1 - len(baseline)/1000
err_canary = 1 - len(canary)/1000

report = {
    "p95_base": p95_base,
    "p95_canary": p95_canary,
    "err_base": err_base,
    "err_canary": err_canary,
    "pass": p95_canary <= p95_base * 1.10 and err_canary <= err_base * 1.10
}

with open("../reports/canary_report.html", "w") as f:
    f.write(f"<html><body><h1>Canary Analysis</h1><pre>{json.dumps(report, indent=2)}</pre></body></html>")
