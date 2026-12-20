import sys; sys.path.insert(0, '/home/claude/saimam/research')
import numpy as np, pandas as pd, e_exit_ml as M
D = M.build('/home/claude/mirror')
S, B, mkt = D['all']
feats = [f for f in M.STATIC if f not in ('gapn', 'mgapn')]
X = S[feats].values.astype(np.float32)
base5, _ = M.trade_res(B['O'], B['H'], B['L'], B['C'], stop=5, tgt=5, arm=0)
score = np.full(len(S), np.nan)
m2out = np.full(len(S), np.nan)
feats_s = ["pred", "atr20", "lprice", "rsi", "m_oc", "gap"]
Xs = S[feats_s].values.astype(np.float32)
for tr_years, te_year in (((2024,), 2025), ((2024, 2025), 2026)):
    tr = S.year.isin(tr_years).values; te = (S.year == te_year).values
    score[te] = M.lgbm(X[tr], np.clip(base5[tr], -8, 8)).predict(X[te])
    tr_idx, te_idx = np.flatnonzero(tr), np.flatnonzero(te)
    rows, _, _ = M.dyn_rows(S, B, mkt, tr_idx)
    Xtr = np.vstack([np.c_[f, Xs[tr_idx[a]]] for a, k, f, r, p in rows]); ytr = np.concatenate([r for a, k, f, r, p in rows])
    mdl = M.lgbm(Xtr, np.clip(ytr, -8, 8), rounds=300)
    def policy(idxs, th):
        rows_, r_stop, exb = M.dyn_rows(S, B, mkt, idxs)
        out = r_stop.copy(); closed = np.zeros(len(idxs), bool)
        for a, k, f, r, p in rows_:
            pr = mdl.predict(np.c_[f, Xs[idxs[a]]]); go = (~closed[a]) & (pr < th)
            out[a[go]] = p[go]; closed[a[go]] = True
        return out
    ths = (-0.5, -0.3, -0.2, -0.1, 0.0)
    best = max(ths, key=lambda th: np.nanmean(policy(tr_idx, th)))
    m2out[te_idx] = policy(te_idx, best)
    print(te_year, 'M2 threshold chosen on training years:', best)
S2 = S.assign(score=score)
order = S2.sort_values(['day', 'score'], ascending=[True, False]).index
Sr = S2.loc[order]
top6 = (S.r2 < M.LEGS).values
print('evening rank + target 5:          ', M.fmt(M.system(S, base5, top6)))
print('M3 re-rank + target 5:            ', M.fmt(M.system(Sr, base5[order])))
print('evening rank + M2 exit:           ', M.fmt(M.system(S, m2out, top6 & np.isfinite(m2out))))
print('M3 re-rank + M2 exit:             ', M.fmt(M.system(Sr, m2out[order])))
# liquidity of what gets traded
sel_base = S[top6 & S.year.isin([2025, 2026]).values]
sel_m3 = Sr[Sr.groupby('day').cumcount().values < M.LEGS]; sel_m3 = sel_m3[sel_m3.year.isin([2025, 2026])]
print(f"traded stocks: evening rank median turnover Rs{np.exp(sel_base.lturn.median())/1e7:.2f} crore, price Rs{np.exp(sel_base.lprice.median()):.0f} | "
      f"re-ranked Rs{np.exp(sel_m3.lturn.median())/1e7:.2f} crore, price Rs{np.exp(sel_m3.lprice.median()):.0f}")
# by quarter for the best combo
X2 = Sr.assign(res=m2out[order]); X2 = X2[X2.groupby('day').cumcount().values < M.LEGS]
X2 = X2[X2.year.isin([2025, 2026])]
import panel
P = panel.load('/home/claude/mirror')
q = pd.PeriodIndex(pd.to_datetime([str(P.dates[d]) for d in X2.day]), freq='Q')
print('M3 + M2, average % a trade before costs by quarter:', ' '.join(f"{str(k)}:{v:+.2f}" for k, v in X2.groupby(q).res.mean().items()))
