import re, html, sys
p = sys.argv[1] if len(sys.argv) > 1 else r'D:\csvbench_work\statflow\verify\smoke_57c\acc_report.html'
t = open(p, encoding='utf-8').read()
print('len', len(t), 'sections', re.findall(r'<section id="([^"]+)"', t))
print('h2:', re.findall(r'<h2>(.*?)</h2>', t))
print('h3:', re.findall(r'<h3>(.*?)</h3>', t)[:20])
print('http?', 'http://' in t, 'https://' in t, '<script' in t, '<link' in t, '<img' in t)
print('media print', '@media print' in t)
for s in ['25.0', '166.66666666666666', '12.909944487358056', '17.5', '32.5', '66.66666666666667', '50.0', '0.9333333333333333', '14/15', '4.0', '0.045500263896358355', '0.7691861580494431']:
    print(s, s in t)
print('leftover token', '__STATFLOW_EXPORT_MS__' in t)
print('notexec count', t.count('not-executed'))
print('svg count', t.count('<svg'))
txt = re.sub(r'<style.*?</style>', '', t, flags=re.S)
txt = re.sub(r'<svg.*?</svg>', '[SVG]', txt, flags=re.S)
txt = re.sub(r'<[^>]+>', ' ', txt)
txt = re.sub(r'\s+', ' ', txt)
print(txt[:1500])
