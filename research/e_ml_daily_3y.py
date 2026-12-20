"""evening model walk-forward for 2024-2026 (each quarter trained on all earlier days), keeping the 35 features"""
import sys; sys.path.insert(0, '/home/claude/saimam/research')
import numpy as np, lightgbm as lgb, e_ml_daily as MD
df = MD.build('/home/claude/mirror')
X = df[MD.FEATS].values.astype(np.float32)
y = np.clip(df.n_noc.values, -5, 5)
pred = np.full(len(df), np.nan)
params = dict(objective="regression", learning_rate=0.03, num_leaves=31, min_child_samples=500, feature_fraction=0.8,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, num_threads=2)
for yy in (2024, 2025, 2026):
    for q in (1, 4, 7, 10):
        te = np.flatnonzero((df.year == yy) & (df.month >= q) & (df.month < q + 3))
        if not len(te):
            continue
        tr = np.flatnonzero(df.j.values < df.j.values[te].min() - 1)
        if len(tr) < 20000:
            continue
        pred[te] = lgb.train(params, lgb.Dataset(X[tr], y[tr]), num_boost_round=400).predict(X[te])
        print(yy, q, 'trained on', len(tr), flush=True)
df['pred'] = pred
df = df[np.isfinite(df.pred)]
df.to_pickle('/home/claude/results/ml_daily_3y.pkl')
print('saved', len(df), 'rows', df.year.value_counts().sort_index().to_dict())
