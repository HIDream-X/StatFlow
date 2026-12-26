from pathlib import Path
import json,sys
import numpy as np,pandas as pd
from scipy import stats
from statsmodels.discrete.discrete_model import Logit
from statsmodels.regression.linear_model import OLS
from statsmodels.multivariate.factor import Factor
p=Path(__file__).parent
o=json.loads((p/'results.json').read_text(encoding='utf8'))
df=pd.read_csv(p.parent/'dist/AI-Survey-38.csv',encoding='utf-8-sig')
def results(m,table=0):return o['1_'+str(m)][table][1]
def verify(label,a,b,tol=1e-7):
 a,b=np.asarray(a,float),np.asarray(b,float)
 np.testing.assert_allclose(a,b,rtol=tol,atol=tol)
 print('PASS',label,a.size,'max difference %.4g'%np.max(np.abs(a-b)))
X=df.iloc[:,12:16].to_numpy(float)
verify('Mean / SD', [r[3:5] for r in results(3)],np.c_[X.mean(0),X.std(0,ddof=1)])
verify('Correlation',[r[1:] for r in results(7)],np.corrcoef(X.T))
verify('One sample t',results(8)[0][3],stats.ttest_1samp(X[:,0],3).statistic)
verify('Jarque Bera',[r[4] for r in results(26)],[stats.jarque_bera(x).statistic for x in X.T])
verify('PCA',[r[1] for r in results(11)],np.linalg.eigvalsh(np.corrcoef(X.T))[::-1])
def coef(m,model):
 verify(str(m)+' parameters',[r[1] for r in results(m)],model.params)
 verify(str(m)+' standard errors',[r[2] for r in results(m)],model.bse)
coef(10,OLS(X[:,3],np.c_[np.ones(len(X)),X[:,:3]]).fit())
coef(23,Logit(df.iloc[:,37].values,np.c_[np.ones(len(X)),df.iloc[:,[12,16,20,24,28,32]].values]).fit(disp=False))
A=df.iloc[:,12:20].to_numpy(float).copy()
A[:,[2,6]]=6-A[:,[2,6]]
factor=Factor(A,n_factor=2,method='pa').fit(maxiter=400,tol=1e-7)
L=np.array([r[1:3] for r in results(24)])
verify('Principal axes reproduced matrix',L@L.T,factor.loadings@factor.loadings.T,1e-5)
verify('CITC',[r[3] for r in results(5)],[np.corrcoef(A[:,j],np.delete(A[:,:4],j,1).sum(1))[0,1] for j in range(4)])
groups=list(df.groupby('年级',sort=False)['可接受月费'])
ranks=stats.rankdata(df['可接受月费'])
verify('Average rank',[r[3] for r in results(27)],[ranks[list(g.index)].mean() for n,g in groups])
verify('100 MB historical B',results(14)[1][1:4],[656.554,712.479,32.023])
q=stats.t.ppf(.975,len(X)-1)
sem=stats.sem(X)
verify('quartiles, SEM and mean CI',[r[8:13] for r in results(3)],np.c_[np.quantile(X,[.25,.75],axis=0).T,sem,X.mean(0)-q*sem,X.mean(0)+q*sem])
verify('single sample t difference CI',results(8)[0][6:8],X[:,0].mean()-3+np.array([-1,1])*q*sem[0])
fit=OLS(X[:,3],np.c_[np.ones(len(X)),X[:,:3]]).fit()
verify('OLS CI',[r[7:9] for r in results(10)],fit.conf_int())
verify('standardized beta',[r[6] for r in results(10)[1:]],fit.params[1:]*X[:,:3].std(0)/X[:,3].std())
cells=np.array([r[1:-1] for r in results(4)[:-1]],float)
expected=stats.contingency.expected_freq(cells)
adjusted=(cells-expected)/np.sqrt(expected*(1-cells.sum(1,keepdims=True)/cells.sum())*(1-cells.sum(0)/cells.sum()))
verify('adjusted residuals',[r[1:] for r in results(4,3)],adjusted)


from statsmodels.stats.oneway import anova_oneway
from sklearn.metrics import roc_auc_score,confusion_matrix,silhouette_score
from sklearn.decomposition import PCA
from xml.etree.ElementTree import fromstring
a=json.loads((p/'audit.json').read_text(encoding='utf8'))
w=anova_oneway([g.to_numpy() for _,g in groups],use_var='unequal')
verify('Welch ANOVA',results(9,1)[0][:3],[w.statistic,*w.df])
for left,right,d,t,dfree,padj in results(9,2):
 v=stats.ttest_ind(dict(groups)[left],dict(groups)[right],equal_var=False)
 np.testing.assert_allclose([t,dfree],[v.statistic,v.df],rtol=1e-7)
print('PASS unequal variance comparisons')
for left,right,z,padj in results(27,1):
 l,r=[ranks[list(dict(groups)[g].index)] for g in (left,right)]
 np.testing.assert_allclose(z,(l.mean()-r.mean())/np.sqrt(ranks.var(ddof=1)*(1/len(l)+1/len(r))),atol=1e-8)
print('PASS Dunn statistics')
verify('skew and kurtosis',[r[-2:] for r in results(3)],np.c_[stats.skew(X),stats.kurtosis(X)])
verify('OLS F',results(10,1)[0][4],fit.fvalue)
infl=fit.get_influence()
verify('OLS predictions & diagnostics',a['ols'],[fit.fittedvalues,fit.resid,infl.resid_studentized_internal,infl.cooks_distance[0]])
pr=np.array(a['classOut']['pr'])
verify('AUC',a['classOut']['auc'],roc_auc_score(df.iloc[:,37],pr))
verify('confusion',a['classOut']['cells'],confusion_matrix(df.iloc[:,37],pr>=.5))
std=stats.zscore(X,ddof=1)
verify('PC scores',np.abs(a['pc']),np.abs(PCA().fit_transform(std).T),1e-6)
verify('cluster size',results(12)[0][1],a['labels'].count(1))
from scipy.spatial.distance import cdist
ids=np.floor(np.arange(a['sil'][1])*len(X)/a['sil'][1]).astype(int)
from sklearn.metrics import silhouette_samples
verify('silhouette subsample',a['sil'][0],silhouette_samples(X,a['labels'])[ids].mean())
verify('99 percent CI',a['ci99'],stats.t.interval(.99,1,loc=2,scale=.8))
bysex=[g.values for _,g in df.groupby('性别',sort=False)[df.columns[12]]]
verify('median Levene',a['two'][2][1][0][1],stats.levene(*bysex).statistic)
verify('Welch 2 group',a['two'][0][1][0][3],stats.ttest_ind(*bysex,equal_var=False).statistic)
for s in a['svg']:
 assert fromstring(s).tag.endswith('svg')
 assert all(x not in s for x in ['undefined','NaN','Infinity'])
print('PASS 28 XML charts and escaped user titles')


# StatFlow 4.0, independent reference calculations
o4=json.loads((p/'four.json').read_text(encoding='utf8'))
from io import BytesIO
from PIL import Image
with Image.open(BytesIO(bytes(o4['tiff']))) as im:
 assert im.size==(2,1) and im.getpixel((0,0))==(11,22,33) and im.getpixel((1,0))==(44,55,66)
 assert int(im.info['dpi'][0])==600
print('PASS TIFF color and dpi')
rows=np.array(o4['rows'],float)
u,v,w=rows.T
verify('Kendall tau-b with ties',o4['tau'],stats.kendalltau(u,v,method='asymptotic'))
verify('Fisher 2x2',[o4['fisher']],[stats.fisher_exact([[1,9],[11,3]])[1]])
verify('Mann-Whitney with ties',o4['mw'][:2],stats.mannwhitneyu(u,v,method='asymptotic'))
try: ref=stats.wilcoxon(u,v,method='asymptotic')
except ValueError: ref=stats.wilcoxon(u,v,method='approx')
verify('Wilcoxon signed ranks',o4['signed'][:2],ref)
for key,x in [('mod',[u,w,u*w]),('hier',[u,w])]:
 fit=OLS(v,np.column_stack([np.ones(len(u)),*x])).fit()
 verify(key+' coefficients and SE',o4[key]['stats'],np.column_stack([fit.params,fit.bse,fit.tvalues,fit.pvalues]))
 verify(key+' covariance',o4[key]['cov'],fit.cov_params())
def effect(rows):
 u,v,w=rows.T
 x=np.column_stack([np.ones(len(u)),u])
 a=OLS(w,x).fit().params[1]
 direct,b=OLS(v,np.column_stack([x,w])).fit().params[1:]
 total=OLS(v,x).fit().params[1]
 return [a,b,total,direct,a*b]
verify('mediation effects',o4['path'][0],effect(rows))
seed=2026
observations=[]
for i in range(500):
 sample=[]
 for j in range(len(rows)):
  seed=(1664525*seed+1013904223)%2**32
  sample.append(rows[seed*len(rows)//2**32])
 observations.append(effect(np.array(sample))[-1])
alpha=1-o4['conf']/100
verify('bootstrap percentile CI',o4['path'][1:3],np.quantile(observations,[alpha/2,1-alpha/2]))

