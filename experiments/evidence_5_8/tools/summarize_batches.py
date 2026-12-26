import csv, glob, os
for d in glob.glob(r'CsvBench-M4/statflow/data/batches/*'):
    rows = list(csv.DictReader(open(os.path.join(d, 'summary.csv'), encoding='utf-8')))
    formal = [r for r in rows if r['phase'] == 'formal']
    sets = sorted(set(r['dataset_id'] for r in formal))
    meths = sorted(set(r['method'] for r in formal))
    comp = [r for r in formal if r['complete'].lower() == 'true']
    print(os.path.basename(d), 'formal', len(formal), 'complete', len(comp), 'datasets', len(sets), 'methods', meths)
    for r in formal[:2]:
        print(' ', r['method'], r['config_id'], r['n_valid'], r['n_failed'], r['complete'], r['dataset_id'])
