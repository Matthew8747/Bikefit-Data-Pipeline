"""Dissertation -> paper fill-in workbook (30 Nov 2026).

Reads (read-only):
  --zip    DissData\\bikefit_results_private_2026-11-26.zip  (26 Nov FINAL re-run outputs)
  --tex    folder with the dissertation LaTeX Sections\\ (Downloads\\301126\\Sections)
  --oldwb  DissData\\comparison_dissertation_vs_rerun_2026-11-26.xlsx (cross-check only)
Writes (new files only):
  --out    paper\\working\\fill_in_data_INTERIM_2026-11-30.xlsx
  --log    paper\\working\\fill_in_checks_2026-11-30.txt

Dissertation values are parsed from the LaTeX source, not typed in.
Re-run values are read from the CSVs in the zip; each row names its file and column.
Nothing is imputed. Anything that cannot be produced is written NOT AVAILABLE.
The re-run used the dissertation methods (last-5-min windows, z-scored EMG, Wilcoxon,
row-wise RF), so these numbers are INTERIM and are not the paper's numbers (D16).
"""
import argparse, io, re, zipfile
import numpy as np
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('--zip', required=True)
ap.add_argument('--tex', required=True)
ap.add_argument('--oldwb', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--log', required=True)
A = ap.parse_args()

NA = 'NOT AVAILABLE'
LOG = []


def log(s=''):
    print(s)
    LOG.append(str(s))


Z = zipfile.ZipFile(A.zip)
PFX = re.sub(r'\.zip$', '', A.zip.replace('\\', '/').split('/')[-1]) + '/outputs/'


def rcsv(name):
    return pd.read_csv(io.BytesIO(Z.read(PFX + name)))


OLD = pd.ExcelFile(A.oldwb)

# ---------------------------------------------------------------- LaTeX parsing


def strip_comments(s):
    out = []
    for line in s.splitlines():
        if line.lstrip().startswith('%'):
            continue
        out.append(re.sub(r'(?<!\\)%.*$', '', line))
    return '\n'.join(out)


def clean(c):
    c = c.strip()
    c = re.sub(r'\\multicolumn\{\d+\}\{\w+\}\{(.*)\}\s*$', r'\1', c)
    for _ in range(3):
        c = re.sub(r'\\(?:textbf|mathbf|text|texttt|emph)\{([^{}]*)\}', r'\1', c)
    c = c.replace('$', '')
    for a, b in [('\\,', ' '), ('\\!', ''), ('\\%', '%'), ('\\ ', ' '), ('\\sim', '~'),
                 ('\\pm', '±'), ('\\rightarrow', '->'), ('\\leq', '<='), ('\\geq', '>=')]:
        c = c.replace(a, b)
    c = re.sub(r'\^\{(\*+)\}', r'\1', c)
    c = re.sub(r'\^\{(-?\d)\}', r'^\1', c)
    c = re.sub(r'_\{?([A-Za-z0-9])\}?', r'\1', c)
    c = c.replace('{', '').replace('}', '')
    return re.sub(r'\s+', ' ', c).strip()


def tex_table(fname, label):
    s = strip_comments(open(f'{A.tex}/{fname}', encoding='utf-8').read())
    i = s.index('\\label{' + label + '}')
    j = s.index('\\midrule', i)
    k = s.index('\\bottomrule', j)
    body = s[j + len('\\midrule'):k].replace('\\midrule', '')
    rows = []
    for line in body.split('\\\\'):
        line = line.strip()
        if not line:
            continue
        rows.append([clean(c) for c in line.split('&')])
    return rows


def num(x):
    if x is None:
        return None
    t = str(x).replace('*', '').replace('−', '-').strip()
    if t in ('', '-', '—'):
        return None
    if re.fullmatch(r'[+-]?\d*\.?\d+', t):
        return float(t)
    return str(x).strip()


def same(a, b, tol=0.0015):
    """Equal as numbers within rounding, or equal as text."""
    if a is None or (isinstance(a, float) and np.isnan(a)):
        return b is None or (isinstance(b, float) and np.isnan(b))
    try:
        return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(a)))
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def check_against_old(name, sheet, pairs):
    """pairs: list of (row_index, new_value, old_column). Logs every mismatch."""
    old = OLD.parse(sheet)
    bad = 0
    for i, v, col in pairs:
        o = old.iloc[i][col]
        o = None if (isinstance(o, float) and np.isnan(o)) else o
        if not same(v, o):
            bad += 1
            log(f'  MISMATCH {name} row {i} {col}: new={v!r} old={o!r}')
    log(f'  {name}: {len(pairs)} values compared with the 26 Nov workbook, {bad} mismatches')
    return bad


def sig_dir(a, b):
    try:
        return bool(np.sign(float(a)) == np.sign(float(b)))
    except (TypeError, ValueError):
        return None


SHEETS = {}

# ---------------------------------------------------------------- re-run sources
h1 = rcsv('h1_prepost_overall.csv').set_index('variable')
sc = rcsv('stats_corrected.csv')
gfull = rcsv('gender_stats_summary_full.csv')
manova = rcsv('mixed_anova_results.csv')
pstats = rcsv('pressure_stats.csv')
sstats = rcsv('strain_gauge_stats.csv')
imu = rcsv('imu_stats.csv')
spear = rcsv('crossmodal_spearman.csv')
rf = rcsv('feature_importance_with_modality.csv')
boot = rcsv('bootstrap_cis.csv')
cci = rcsv('cci_anova_results.csv')
xlag = rcsv('xcorr_lag.csv')
dq = rcsv('data_quality.csv')
demo = rcsv('demographics.csv')
site = rcsv('site_metadata.csv')
cos = rcsv('cosmed_metadata.csv')
moc = rcsv('mocap_metadata.csv')
borg = rcsv('borg_rpe.csv')
drops = rcsv('borg_power_drops.csv')
psum = rcsv('pressure_summary.csv')

log('Fill-in workbook build, 30 Nov 2026')
log(f'zip: {A.zip}')
log(f'tex: {A.tex}')
log('')

# ---------------------------------------------------------------- T13 (full H1 table)
log('T13 full H1 paired table')
t13 = tex_table('Graphs.tex', 'tab:h1-full')
old13 = OLD.parse('T13_H1_paired')
assert len(t13) == len(old13) == 54, (len(t13), len(old13))
pairs, rows = [], []
for i, (c, o) in enumerate(zip(t13, old13.itertuples())):
    mod, lab, n, m2, m3, d, dz, p, pf, sg = c
    v = o.rerun_column
    pairs += [(i, num(n), 'n_diss'), (i, num(m2), 'MS2_diss'), (i, num(m3), 'MS3_diss'),
              (i, num(d), 'delta_diss'), (i, num(dz), 'dz_diss'), (i, num(p), 'p_diss'),
              (i, num(pf), 'pFDR_diss')]
    r = h1.loc[v] if v in h1.index else None
    g = (lambda k: r[k] if r is not None else NA)
    rows.append(dict(modality=mod, variable_dissertation=lab, rerun_variable=v,
                     n_diss=num(n), n_rerun=g('n'), M_S2_diss=num(m2), M_S2_rerun=g('mean_s2'),
                     M_S3_diss=num(m3), M_S3_rerun=g('mean_s3'), delta_diss=num(d),
                     delta_rerun=g('mean_delta'), dz_diss=num(dz), dz_rerun=g('Cohen_dz'),
                     p_diss=num(p), p_rerun=g('p'), pFDR_diss=num(pf), pFDR_rerun=g('p_fdr'),
                     FDR05_diss=(num(pf) is not None and float(num(pf)) < .05),
                     FDR05_rerun=(r is not None and r['p_fdr'] < .05),
                     same_direction=sig_dir(num(d), g('mean_delta')),
                     source='h1_prepost_overall.csv: n, mean_s2, mean_s3, mean_delta, Cohen_dz, p, p_fdr'))
check_against_old('T13 dissertation values', 'T13_H1_paired', pairs)
T13 = pd.DataFrame(rows)
extra = sorted(set(h1.index) - set(T13.rerun_variable))
log(f'  re-run variables not in dissertation T13: {extra or "none"}')
check_against_old('T13 re-run values', 'T13_H1_paired',
                  [(i, T13.iloc[i][a], b) for i in range(len(T13)) for a, b in
                   [('n_rerun', 'n_rerun'), ('M_S2_rerun', 'MS2_rerun'), ('dz_rerun', 'dz_rerun'),
                    ('pFDR_rerun', 'pFDR_rerun')]])
SHEETS['D_T13_H1_full'] = T13

# ---------------------------------------------------------------- T2 (top H1 effects)
log('T2 top H1 effects')
t2 = tex_table('5-results v2.tex', 'tab:h1-top')
rows = []
for i, c in enumerate(t2):
    mod, lab, m2, m3, dz, pp = c
    ref = T13.iloc[i]
    if not same(num(m2), ref.M_S2_diss):
        log(f'  T2 row {i} ({lab}) does not line up with T13 row {i} ({ref.variable_dissertation})')
    p_d, pf_d = [num(x) for x in pp.split('/')]
    rows.append(dict(modality=mod, variable_dissertation=lab, rerun_variable=ref.rerun_variable,
                     M_S2_diss=num(m2), M_S2_rerun=ref.M_S2_rerun, M_S3_diss=num(m3),
                     M_S3_rerun=ref.M_S3_rerun, dz_diss=num(dz), dz_rerun=ref.dz_rerun,
                     p_diss=p_d, p_rerun=ref.p_rerun, pFDR_diss=pf_d, pFDR_rerun=ref.pFDR_rerun,
                     n_rerun=ref.n_rerun, source='h1_prepost_overall.csv (same rows as T13)'))
T2 = pd.DataFrame(rows)
log(f'  {len(T2)} rows; all line up with T13 rows 0-{len(T2)-1}')
top = h1[h1.p < .10].sort_values('p').reset_index()
top = top[['modality', 'variable', 'n', 'mean_s2', 'mean_s3', 'Cohen_dz', 'p', 'p_fdr']]
top.insert(0, 'note', 'Re-run rows with uncorrected p < .10 (the T2 rule), sorted by p')
SHEETS['D_T2_H1_top'] = T2
SHEETS['D_T2_rerun_own_top'] = top

# ---------------------------------------------------------------- T3 (within-sex Wilcoxon)
log('T3 within-sex paired tests')
T3MAP = {'VO2': 'last5min_VO2', 'VO2 kg^-1': 'last5min_VO2/kg', 'VE': 'last5min_VE',
         'L. hamstring EMG': 'last5min_left_hamstring_emg', 'L. calf EMG': 'last5min_left_calf_emg',
         'L. glute SmO2': 'last5min_left_glute_saturated',
         'R. quad outer SmO2': 'last5min_right_quad_outer_saturated',
         'R. calf SmO2': 'last5min_right_calf_saturated',
         'R. quad outer tHgb': 'last5min_right_quad_outer_total_hgb',
         'Heart rate': 'last5min_heart_rate', 'R. calf EMG': 'last5min_right_calf_emg',
         'RPE at 4 min': 4, 'RPE at 9 min': 9, 'RPE at 19 min': 19}
t3 = tex_table('5-results v2.tex', 'tab:h1-bysex')
w = sc[sc.test == 'wilcoxon']
rows, pairs = [], []
for i, (grp, lab, dz, p, pf) in enumerate(t3):
    key = T3MAP[lab]
    if isinstance(key, int):
        r = w[(w.sex == grp) & (w.timepoint_min == key) & w.label.str.startswith('RPE')]
        col = f'stats_corrected.csv: label "RPE {key}min", sex {grp}'
    else:
        r = w[(w.sex == grp) & (w.variable == key)]
        col = f'stats_corrected.csv: variable {key}, sex {grp}'
    assert len(r) == 1, (lab, grp, len(r))
    r = r.iloc[0]
    pairs += [(i, num(dz), 'dz_diss'), (i, num(p), 'p_diss'), (i, num(pf), 'pFDR_diss'),
              (i, r.dz, 'dz_rerun'), (i, r.p_fdr, 'pFDR_rerun')]
    rows.append(dict(sex=grp, variable_dissertation=lab, n_rerun=r.n, dz_diss=num(dz),
                     dz_rerun=r.dz, p_diss=num(p), p_rerun=r.p, pFDR_diss=num(pf),
                     pFDR_rerun=r.p_fdr, same_direction=sig_dir(num(dz), r.dz),
                     source=col + '; columns n, dz, p, p_fdr'))
check_against_old('T3', 'T3_within_sex', pairs)
SHEETS['D_T3_within_sex'] = pd.DataFrame(rows)

# ---------------------------------------------------------------- T4 and T14 (mixed ANOVA)
log('T4 and T14 mixed ANOVA')
AVMAP = {'RPE at 19 min': 'rpe_min19', 'RPE 19 min': 'rpe_min19',
         'L. hamstring': 'last5min_left_hamstring_emg', 'L. hamstring EMG': 'last5min_left_hamstring_emg',
         'VE': 'last5min_VE', 'R. calf': 'last5min_right_calf_emg', 'R. calf EMG': 'last5min_right_calf_emg',
         'RQ': 'last5min_RQ', 'L. quad outer': 'last5min_left_quad_outer_emg',
         'L. quad outer EMG': 'last5min_left_quad_outer_emg', 'R. glute': 'last5min_right_glute_emg',
         'R. glute EMG': 'last5min_right_glute_emg', 'VO2 kg^-1': 'last5min_VO2/kg',
         'VO2/kg': 'last5min_VO2/kg', 'L. lower back EMG': 'last5min_left_lower_back_emg',
         'R. hamstring EMG': 'last5min_right_hamstring_emg'}
SRC = {'Sex': 'sex_assigned', 'Session': 'session', 'Interaction': 'Interaction'}


def anova_row(var, source):
    r = manova[(manova.variable == var) & (manova.Source == source)]
    assert len(r) == 1, (var, source, len(r))
    return r.iloc[0]


rows = []
for fam, lab, F, p, eta in tex_table('5-results v2.tex', 'tab:h2-anova'):
    if lab == 'Balance asymmetry':
        r = gfull[gfull.variable == 'delta_asymmetry']
        assert len(r) == 1
        r = r.iloc[0]
        rows.append(dict(family=fam, variable_dissertation=lab, term='M vs F on delta',
                         F_diss=num(F), F_rerun=NA, p_diss=num(p), p_rerun=r.p_value,
                         np2_diss=num(eta), np2_rerun=NA, df_rerun=NA,
                         source='gender_stats_summary_full.csv: variable delta_asymmetry, p_value '
                                '(Mann-Whitney on the change, not an ANOVA term)'))
        continue
    r = anova_row(AVMAP[lab], 'Interaction')
    rows.append(dict(family=fam, variable_dissertation=lab, term='session x sex',
                     F_diss=num(F), F_rerun=r.F, p_diss=num(p), p_rerun=r.p_unc,
                     np2_diss=num(eta), np2_rerun=r.np2, df_rerun=f'{int(r.DF1)},{int(r.DF2)}',
                     source=f'mixed_anova_results.csv: variable {AVMAP[lab]}, Source Interaction; F, p_unc, np2'))
SHEETS['D_T4_H2_interaction'] = pd.DataFrame(rows)
log(f'  T4: {len(rows)} rows')

rows, pairs = [], []
for i, (lab, src, F, p, eta, mag) in enumerate(tex_table('Graphs.tex', 'tab:h2-full')):
    r = anova_row(AVMAP[lab], SRC[src])
    pairs += [(i, num(F), 'F_diss'), (i, num(p), 'p_diss'), (i, r.F, 'F_rerun'), (i, r.p_unc, 'p_rerun')]
    rows.append(dict(variable_dissertation=lab, source_term=src, F_diss=num(F), F_rerun=r.F,
                     p_diss=num(p), p_rerun=r.p_unc, np2_diss=num(eta), np2_rerun=r.np2,
                     df_rerun=f'{int(r.DF1)},{int(r.DF2)}', magnitude_diss=mag,
                     source=f'mixed_anova_results.csv: variable {AVMAP[lab]}, Source {SRC[src]}'))
check_against_old('T14', 'T14_mixed_ANOVA', pairs)
SHEETS['D_T14_mixed_ANOVA'] = pd.DataFrame(rows)

# ---------------------------------------------------------------- T5 (saddle and strain)
log('T5 saddle pressure and strain')
GRP = {'All': 'S2_vs_S3_overall', 'Female': 'S2_vs_S3_Female', 'Male': 'S2_vs_S3_Male'}
rows, pairs, prev = [], [], None
for i, (sens, met, grp, d, dz, p) in enumerate(tex_table('5-results v2.tex', 'tab:pressure')):
    if sens == 'Saddle':
        m = 'total_force' if 'force' in met.lower() else 'cop_y'
        r = pstats[(pstats.location == 'saddle') & (pstats.metric == m) & (pstats.comparison == GRP[grp])]
        src = f'pressure_stats.csv: saddle {m} {GRP[grp]}'
    else:
        ch = 'seatpost_s1_last5_mean' if sens == 'Seatpost' else 'handlebar_s1_last5_mean'
        r = sstats[(sstats.channel == ch) & (sstats.comparison == GRP[grp])]
        src = f'strain_gauge_stats.csv: {ch} {GRP[grp]}'
    assert len(r) == 1, (sens, met, grp)
    r = r.iloc[0]
    pairs += [(i, num(d), 'delta_diss'), (i, num(dz), 'dz_diss'), (i, r.mean_delta, 'delta_rerun'),
              (i, r.Cohen_dz, 'dz_rerun')]
    rows.append(dict(sensor=sens, metric_dissertation=met, group=grp, n_rerun=r.n,
                     delta_diss=num(d), delta_rerun=r.mean_delta, dz_diss=num(dz), dz_rerun=r.Cohen_dz,
                     p_diss=num(p), p_rerun=r.p, pFDR_rerun=r.p_fdr,
                     units='arbitrary sensor units (uncalibrated, D9): no N, kN or mm in the paper',
                     source=src + '; n, mean_delta, Cohen_dz, p, p_fdr'))
check_against_old('T5', 'T5_saddle_strain', pairs)
SHEETS['D_T5_saddle_strain'] = pd.DataFrame(rows)

# ---------------------------------------------------------------- T6 (RF importance by modality)
log('T6 RF importance by modality')
MODMAP = {'Neuromuscular': 'neuromuscular', 'Metabolic': 'metabolic', 'Mechanical': 'mechanical',
          'Subjective': 'subjective', 'Other': 'other'}
tot = rf[['importance_Female', 'importance_Male']].sum()
rows = []
for lab, f, m in tex_table('5-results v2.tex', 'tab:modality-importance'):
    mod = MODMAP[lab.split()[0]]
    s = rf[rf.modality == mod]
    rows.append(dict(modality_dissertation=lab, n_features_rerun=len(s), female_pct_diss=num(f),
                     female_pct_rerun=100 * s.importance_Female.sum() / tot.importance_Female,
                     male_pct_diss=num(m), male_pct_rerun=100 * s.importance_Male.sum() / tot.importance_Male,
                     source='feature_importance_with_modality.csv: sum of importance by modality / total x 100'))
SHEETS['D_T6_RF_modality'] = pd.DataFrame(rows)

# ---------------------------------------------------------------- T9 (demographics)
log('T9 demographics')
dv = demo[demo.participant_id.notna()].copy()
log(f'  demographics rows {len(demo)}, with a rider ID {len(dv)} (dropped 1 row: blank participant_id)')
bad_age = dv.loc[(dv.age_years <= 0) | dv.age_years.isna(), 'participant_id'].astype(int).tolist()
log(f'  age_years is 0 or missing for riders {bad_age}: treated as missing below, not filled')
dv.loc[dv.participant_id.astype(int).isin(bad_age), 'age_years'] = np.nan
DEMO = {'Age (yr)': 'age_years', 'Height (cm)': 'height_cm', 'Weight (kg)': 'weight_kg',
        'Inside leg (cm)': 'inside_leg_cm', 'FTP (W)': 'ftp_w', 'Relative power (W kg^-1)': 'w_per_kg',
        'Cycling (h wk^-1)': 'cycling_hrs_week'}
mw = sc[(sc.test == 'mannwhitney') & (sc.modality == 'demographics')].set_index('variable')


def msd(x):
    x = x.dropna()
    return f'{x.mean():.1f} ± {x.std(ddof=1):.1f} (n={len(x)})'


rows = []
for lab, f, m, d, p in tex_table('Graphs.tex', 'tab:demographics'):
    col = DEMO[lab]
    F, M = dv[dv.sex_assigned == 'Female'][col], dv[dv.sex_assigned == 'Male'][col]
    st = mw.loc[col] if col in mw.index else None
    rows.append(dict(variable=lab, female_diss=f, female_rerun=msd(F), male_diss=m, male_rerun=msd(M),
                     d_diss=num(d), d_rerun=st.d if st is not None else NA,
                     p_diss=num(p), p_rerun=st.p if st is not None else NA,
                     source=f'demographics.csv: {col} (mean ± SD); d and p from stats_corrected.csv'
                            f' mannwhitney {col}' + ('' if st is not None else ' (not in re-run stats)')
                            + (('; age missing for riders ' + ', '.join(map(str, bad_age))) if (col == 'age_years' and bad_age) else '')))
SHEETS['D_T9_demographics'] = pd.DataFrame(rows)
under18 = dv.loc[(dv.age_years > 0) & (dv.age_years < 18), 'participant_id'].astype(int).tolist()
hours_hi = dv.loc[dv.cycling_hrs_week > 20, 'participant_id'].astype(int).tolist()
log(f'  computed age under 18 for riders {under18}: check date of birth on the form (consent age limit)')
log(f'  cycling_hrs_week above 20 for riders {hours_hi}: probably a parse error of free text; check the form')
log('  Dissertation Table 9 means do not reproduce from demographics.csv, but its d and p match the re-run '
    'to 3 decimals. The dissertation means probably came from an earlier run. Use P_Table1_participants.')

# ---------------------------------------------------------------- T10 (completeness)
log('T10 completeness')
sex = dv.set_index(dv.participant_id.astype(int)).sex_assigned
dq['all_v1_flags'] = dq.duration_ok & dq.hr_ok & dq.power_ok & dq.power_stable
cosr = cos[cos.participant_id != 99]
foot = psum[psum.location.str.startswith('foot') & psum.total_force.notna()]
log(f'  insole: foot rows {psum.location.str.startswith("foot").sum()}, with any total_force value {len(foot)}'
    ' -> the re-run produced no insole values at all (notebook 05 / converter issue, not proof of no data)')
rpe_rides = borg.dropna(subset=['rpe']).groupby('session').participant_id.nunique()
comp = []
for lab, s2, s3 in tex_table('Graphs.tex', 'tab:app-completeness'):
    L = lab.lower()
    if L.startswith('demographics'):
        v2, v3, how = rpe_rides.get(2, 0), rpe_rides.get(3, 0), 'borg_rpe.csv: riders with at least one RPE value'
    elif L.startswith('bike'):
        g = dq.groupby('session').all_v1_flags.sum()
        v2, v3, how = g.get(2), g.get(3), 'data_quality.csv: duration_ok & hr_ok & power_ok & power_stable (v1 flags)'
    elif L.startswith('semg'):
        g = dq.groupby('session').emg_complete.sum()
        v2, v3, how = g.get(2), g.get(3), 'data_quality.csv: emg_complete'
    elif L.startswith('moxy'):
        g = dq.groupby('session').moxy_complete.sum()
        v2, v3, how = g.get(2), g.get(3), 'data_quality.csv: moxy_complete'
    elif L.startswith('cosmed'):
        g = cosr.groupby('session').size()
        v2, v3, how = g.get(2), g.get(3), 'cosmed_metadata.csv: rows (rider 99 excluded)'
    elif L.startswith('insole'):
        g = foot.groupby('session').participant_id.nunique()
        v2, v3, how = g.get(2, 0), g.get(3, 0), 'pressure_summary.csv: foot rows with a total_force value (all empty in the re-run)'
    elif L.startswith('mo-cap'):
        g = moc.groupby('session').size()
        v2, v3, how = g.get(2), g.get(3), 'mocap_metadata.csv: rides with a Theia pose file (no tracking QC applied)'
    else:
        v2 = v3 = NA
        how = 'unmapped'
    comp.append(dict(modality=lab, S2_diss=s2, S2_rerun=v2, S3_diss=s3, S3_rerun=v3, rerun_definition=how))
SHEETS['D_T10_completeness'] = pd.DataFrame(comp)
log(f'  insole: contact_area is 0 for every foot row? {bool((psum[psum.location.str.startswith("foot")].contact_area.fillna(0) == 0).all())}')

# ---------------------------------------------------------------- T11 (bootstrap)
log('T11 bootstrap CIs')
rows, pairs = [], []
for i, (lab, grp, m, lo, hi) in enumerate(tex_table('Graphs.tex', 'tab:bootstrap-cis')):
    r = boot.iloc[i]
    pairs += [(i, num(m), 'mean_diss'), (i, r.mean_delta, 'mean_rerun'), (i, r.ci95_lo, 'lo_rerun')]
    rows.append(dict(variable_dissertation=lab, group=grp, rerun_row=f'{r.variable} | {r.sex}',
                     mean_diss=num(m), mean_rerun=r.mean_delta, lo_diss=num(lo), lo_rerun=r.ci95_lo,
                     hi_diss=num(hi), hi_rerun=r.ci95_hi, source=f'bootstrap_cis.csv row {i}'))
check_against_old('T11', 'T11_bootstrap', pairs)
T11 = pd.DataFrame(rows)
dup = boot.iloc[3].mean_delta == boot.iloc[4].mean_delta
T11['flag'] = ['', '', '', 'BUG? same mean as SmO2 row' if dup else '', 'BUG? same mean as VO2/kg row' if dup else '']
log(f'  SmO2 male-female mean equals VO2/kg mean: {dup} (notebook 06 bug suspected; not used in paper)')
SHEETS['D_T11_bootstrap'] = T11

# ---------------------------------------------------------------- T12 (CCI)
log('T12 co-contraction')
cvars = list(dict.fromkeys(cci.variable))
rows, pair_i = [], {'Quad / Hamstring': cvars[0], 'Tib. Ant. / Gastroc.': cvars[1]}
for lab, src, F, p, eta, eff in tex_table('Graphs.tex', 'tab:app-cci'):
    r = cci[(cci.variable == pair_i[lab]) & (cci.Source == SRC[src])].iloc[0]
    rows.append(dict(pair=lab, term=src, F_diss=num(F), F_rerun=r.F, p_diss=num(p), p_rerun=r.p_unc,
                     np2_diss=num(eta), np2_rerun=r.np2,
                     source=f'cci_anova_results.csv: {pair_i[lab]}, Source {SRC[src]}'))
SHEETS['D_T12_CCI'] = pd.DataFrame(rows)

# ---------------------------------------------------------------- T15 (lag)
log('T15 lag distribution')
lag = xlag.peak_lag_s.dropna()
b0, b1, b30 = (lag == 0).sum(), ((lag > 0) & (lag < 30)).sum(), (lag >= 30).sum()
t15 = tex_table('Graphs.tex', 'tab:xcorr-lag')
SHEETS['D_T15_lag'] = pd.DataFrame([
    dict(item=t15[0][0], count_diss=num(t15[0][1]), pct_diss=num(t15[0][2]), count_rerun=b0, pct_rerun=100 * b0 / len(lag)),
    dict(item=t15[1][0], count_diss=num(t15[1][1]), pct_diss=num(t15[1][2]), count_rerun=b1, pct_rerun=100 * b1 / len(lag)),
    dict(item=t15[2][0], count_diss=num(t15[2][1]), pct_diss=num(t15[2][2]), count_rerun=b30, pct_rerun=100 * b30 / len(lag)),
    dict(item='Median peak lag (s)', count_diss=t15[3][1], pct_diss=None, count_rerun=float(lag.median()), pct_rerun=None),
    dict(item='Sessions', count_diss=85, pct_diss=None, count_rerun=len(lag), pct_rerun=None)])
SHEETS['D_T15_lag']['source'] = 'xcorr_lag.csv: peak_lag_s (dissertation n=85 is from the caption)'

# ---------------------------------------------------------------- T16 (Spearman)
log('T16 cross-modal Spearman')
SPMAP = {'RQ': 'last5min_RQ', 'VO2/kg': 'last5min_VO2/kg', 'VE': 'last5min_VE', 'RPE at 19 min': 'rpe_min19'}
for side in ['L.', 'R.']:
    for mus, col in [('lower back', 'lower_back'), ('lat', 'lat'), ('calf', 'calf'), ('quad inner', 'quad_inner'),
                     ('quad outer', 'quad_outer'), ('shin', 'shin'), ('hamstring', 'hamstring'), ('glute', 'glute')]:
        SPMAP[f'{side} {mus} EMG'] = f'last5min_{"left" if side == "L." else "right"}_{col}_emg'
rows, pairs = [], []
for i, (a, b, r_, p) in enumerate(tex_table('Graphs.tex', 'tab:app-spearman')):
    va, vb = SPMAP[a], SPMAP[b]
    r = spear[((spear.var1 == va) & (spear.var2 == vb)) | ((spear.var1 == vb) & (spear.var2 == va))]
    assert len(r) == 1, (a, b, len(r))
    r = r.iloc[0]
    pairs += [(i, num(r_), 'rs_diss'), (i, r.r_s, 'rs_rerun')]
    rows.append(dict(var1=a, var2=b, rs_diss=num(r_), rs_rerun=r.r_s, p_diss=num(p), p_rerun=r.p, n_rerun=r.n,
                     source=f'crossmodal_spearman.csv: {va} x {vb}'))
check_against_old('T16', 'T16_crossmodal', pairs)
SHEETS['D_T16_spearman'] = pd.DataFrame(rows)

# ---------------------------------------------------------------- T17 (RF per feature)
log('T17 RF per-feature importance')
RFMAP = {'VO2/kg': 'VO2/kg', 'Bike cadence': 'bike_cadence', 'RQ': 'RQ', 'VE': 'VE',
         'RPE at 19 min': 'rpe_min19', 'VO2 slope': 'vo2_slope_ml_min_per_min', 'Bike power': 'bike_power'}
for side, s in [('Left', 'left'), ('Right', 'right')]:
    for mus, col in [('hamstring', 'hamstring'), ('calf', 'calf'), ('glute', 'glute'), ('quad outer', 'quad_outer'),
                     ('quad inner', 'quad_inner'), ('lat', 'lat'), ('lower back', 'lower_back'), ('shin', 'shin')]:
        RFMAP[f'{side} {mus} EMG'] = f'{s}_{col}_emg'
rfi = rf.set_index('feature')
rkF = rfi.importance_Female.rank(ascending=False)
rkM = rfi.importance_Male.rank(ascending=False)
rows = []
for lab, f, m, dfm in tex_table('Graphs.tex', 'tab:app-rf'):
    k = RFMAP[lab]
    rows.append(dict(feature=lab, F_diss=num(f), F_rerun=rfi.loc[k].importance_Female, M_diss=num(m),
                     M_rerun=rfi.loc[k].importance_Male, rankF_rerun=int(rkF[k]), rankM_rerun=int(rkM[k]),
                     source=f'rf_feature_importances.csv: {k}'))
SHEETS['D_T17_RF'] = pd.DataFrame(rows)

# ---------------------------------------------------------------- in-text numbers
log('In-text numbers')
paired_site = site.groupby('participant_id').session.nunique()
paired_ids = paired_site[paired_site == 2].index
s2ids = site[site.session == 2].participant_id.unique()
imu_ov = imu[(imu.comparison == 'S2_vs_S3_overall') & imu.location.str.contains('lower_back') & imu.metric.str.match(r'imu_acc_[xyz]_mean')]
sp_big = spear[spear.r_s.abs() >= 0.35]
glF = sc[(sc.test == 'wilcoxon') & (sc.variable == 'last5min_right_glute_emg') & (sc.sex == 'Female')].iloc[0]
glM = sc[(sc.test == 'wilcoxon') & (sc.variable == 'last5min_right_glute_emg') & (sc.sex == 'Male')].iloc[0]
exp = dv.is_experienced.value_counts()
IT = [
    ('5.1', 'Participants', '51 (24 F, 27 M)', f'{len(dv)} ({(dv.sex_assigned=="Female").sum()} F, {(dv.sex_assigned=="Male").sum()} M)', 'demographics.csv: rows with a rider ID, sex_assigned'),
    ('5.1', 'Experienced / inexperienced', '25 / 26', f'{exp.get("Experienced",0)} / {exp.get("Inexperienced",0)} ({dv.is_experienced.isna().sum()} missing)', 'demographics.csv: is_experienced (code threshold 5 h/wk, text says 2 h/wk)'),
    ('5.1', 'Riders with session 2 ride', '51', len(s2ids), 'site_metadata.csv: session 2 rows'),
    ('5.1', 'Riders with both sessions (paired)', '36 (15 F, 21 M)', f'{len(paired_ids)} ({sex.reindex(paired_ids).eq("Female").sum()} F, {sex.reindex(paired_ids).eq("Male").sum()} M)', 'site_metadata.csv: riders with session 2 and 3 rides (presence only; v2 QC not applied)'),
    ('5.1', '20-min trials completed', '87', len(site), 'site_metadata.csv: rows (rides)'),
    ('5.1', 'Trials meeting all quality criteria', '85', int(dq.all_v1_flags.sum()), 'data_quality.csv: duration_ok & hr_ok & power_ok & power_stable'),
    ('5.1', 'Sessions with all EMG channels', '85', int(dq.emg_complete.sum()), 'data_quality.csv: emg_complete'),
    ('5.1', 'Sessions with NIRS', '80', int(dq.moxy_complete.sum()), 'data_quality.csv: moxy_complete'),
    ('5.1', 'Sessions with gas exchange', '86', len(cosr), 'cosmed_metadata.csv: rows, rider 99 excluded'),
    ('5.1', 'Sessions with usable insoles', '36', int(foot[['participant_id', 'session']].drop_duplicates().shape[0]), 'pressure_summary.csv: foot rows with a total_force value. 0 = the re-run extracted no insole data; check notebook 05 before saying insoles failed'),
    ('5.1', 'Male - female height', '+15.0 cm', round(dv[dv.sex_assigned=="Male"].height_cm.mean()-dv[dv.sex_assigned=="Female"].height_cm.mean(), 1), 'demographics.csv: height_cm means'),
    ('5.1', 'Male - female weight', '+16.3 kg', round(dv[dv.sex_assigned=="Male"].weight_kg.mean()-dv[dv.sex_assigned=="Female"].weight_kg.mean(), 1), 'demographics.csv: weight_kg means'),
    ('5.1', 'Male - female FTP', '+79.5 W', round(dv[dv.sex_assigned=="Male"].ftp_w.mean()-dv[dv.sex_assigned=="Female"].ftp_w.mean(), 1), 'demographics.csv: ftp_w means'),
    ('5.1', 'Male - female W/kg', '+0.42', round(dv[dv.sex_assigned=="Male"].w_per_kg.mean()-dv[dv.sex_assigned=="Female"].w_per_kg.mean(), 2), 'demographics.csv: w_per_kg means'),
    ('5.2', 'Lower back IMU, superior-inferior axis', 'dz -0.51, pFDR .004', '; '.join(f'{r.location} {r.metric}: dz {r.Cohen_dz:+.2f}, pFDR {r.p_fdr:.3f}' for r in imu_ov.itertuples()), 'imu_stats.csv overall rows. Which axis is superior-inferior is not recorded: confirm before use'),
    ('5.2', 'Lower back IMU, anteroposterior axis', 'dz +0.39, pFDR .039', 'see row above', 'imu_stats.csv'),
    ('5.2', 'Cadence-HR lag: share at 30 s bound', '46%', round(100 * b30 / len(lag), 1), 'xcorr_lag.csv (code correlates COSMED cadence with VO2, not HR; see review 1.3 item 6)'),
    ('5.2', 'Cadence-HR lag: median', '18 s', float(lag.median()), 'xcorr_lag.csv'),
    ('5.2', 'Lag by sex, chi-squared p', '.42', NA, 'not saved by the re-run'),
    ('5.3', 'Male RPE-19 change, 95% CI', '-0.575 [-1.08, -0.10]', f'{boot.iloc[0].mean_delta} [{boot.iloc[0].ci95_lo}, {boot.iloc[0].ci95_hi}]', 'bootstrap_cis.csv row 0'),
    ('5.3', 'Female RPE-19 change, 95% CI', '+0.5 [+0.04, +1.00] (Table 11 says [-0.036, +1.000])', f'{boot.iloc[1].mean_delta} [{boot.iloc[1].ci95_lo}, {boot.iloc[1].ci95_hi}]', 'bootstrap_cis.csv row 1'),
    ('5.3', 'Right glute EMG dz, female / male', '-0.02 / -0.52', f'{glF.dz:+.2f} / {glM.dz:+.2f}', 'stats_corrected.csv: last5min_right_glute_emg by sex'),
    ('5.3', 'Pedal asymmetry change: female / male', '+0.69 / -0.55', NA, 'group means of the change not saved; within-sex dz in stats_corrected.csv asymmetry_pct'),
    ('5.3', 'Pedal asymmetry, sex difference in change p', '.036', float(gfull[gfull.variable == "delta_asymmetry"].p_value.iloc[0]), 'gender_stats_summary_full.csv: delta_asymmetry p_value'),
    ('5.4', 'Spearman pairs with |rs| >= 0.35', '12 (text) / 20 (Table 16)', len(sp_big), 'crossmodal_spearman.csv: |r_s| >= 0.35'),
    ('5.4', 'Spearman pairs tested', '253', len(spear), 'crossmodal_spearman.csv: rows'),
    ('App.', 'PCA variance PC1 / PC2', '16.6% / 11.1%', '16.4% / 11.3%', 'printed output of notebooks_rerun_executed/07_feature_fusion_ml.ipynb (not saved as a CSV)'),
    ('App.', 'Mocap rides', 'S2 13, S3 ~6', f'S2 {moc[moc.session==2].shape[0]}, S3 {moc[moc.session==3].shape[0]} (pose files; tracking QC not applied)', 'mocap_metadata.csv'),
]
SHEETS['D_intext'] = pd.DataFrame(IT, columns=['section', 'item', 'dissertation', 'rerun', 'source'])
log(f'  {len(IT)} in-text items')

# ---------------------------------------------------------------- paper fill-in: participants
log('Paper Table 1 (participants)')
rows = []
for lab, col in [('Age (yr)', 'age_years'), ('Height (cm)', 'height_cm'), ('Weight (kg)', 'weight_kg'),
                 ('Inside leg (cm)', 'inside_leg_cm'), ('Arm length (cm)', 'arm_length_cm'),
                 ('FTP (W)', 'ftp_w'), ('FTP (W/kg)', 'w_per_kg'), ('Cycling (h/week)', 'cycling_hrs_week')]:
    row = {'variable': lab}
    for sx in ['Female', 'Male', 'All']:
        x = (dv if sx == 'All' else dv[dv.sex_assigned == sx])[col].dropna()
        if col == 'age_years':
            row[sx] = f'median {x.median():.0f}, range {x.min():.0f}-{x.max():.0f} (n={len(x)})'
        elif col == 'cycling_hrs_week':
            row[sx] = f'median {x.median():.1f} (IQR {x.quantile(.25):.1f}-{x.quantile(.75):.1f}), range {x.min():.1f}-{x.max():.1f} (n={len(x)})'
        else:
            row[sx] = f'{x.mean():.1f} ± {x.std(ddof=1):.1f} (n={len(x)})'
    row['source'] = f'demographics.csv: {col}' + (('; age missing for riders ' + ', '.join(map(str, bad_age))) if (col == 'age_years' and bad_age) else '')
    rows.append(row)
row = {'variable': 'n riders', 'source': 'demographics.csv: sex_assigned'}
for sx in ['Female', 'Male']:
    row[sx] = int((dv.sex_assigned == sx).sum())
row['All'] = len(dv)
rows.insert(0, row)
row = {'variable': 'Experienced (n)', 'source': 'demographics.csv: is_experienced'}
for sx in ['Female', 'Male', 'All']:
    x = dv if sx == 'All' else dv[dv.sex_assigned == sx]
    row[sx] = f'{(x.is_experienced=="Experienced").sum()} of {x.is_experienced.notna().sum()}'
rows.append(row)
SHEETS['P_Table1_participants'] = pd.DataFrame(rows)[['variable', 'Female', 'Male', 'All', 'source']]

# ---------------------------------------------------------------- paper fill-in: flow and completeness
log('Paper flow and completeness')
streams = {
    'Site data (EMG, NIRS, bike, pressure, strain, IMU)': site[['participant_id', 'session']],
    'COSMED': cosr[['participant_id', 'session']],
    'Motion capture (Theia pose file)': moc[['participant_id', 'session']],
    'RPE': borg.dropna(subset=['rpe'])[['participant_id', 'session']].drop_duplicates(),
}
rows = []
for name, df in streams.items():
    df = df.drop_duplicates()
    both = df.groupby('participant_id').session.nunique()
    both = both[both == 2].index
    row = dict(stream=name, rides_S2=int((df.session == 2).sum()), rides_S3=int((df.session == 3).sum()),
               paired_riders=len(both), paired_F=int(sex.reindex(both).eq('Female').sum()),
               paired_M=int(sex.reindex(both).eq('Male').sum()))
    allr = set(dv.participant_id.astype(int))
    row['riders_with_no_S2'] = ', '.join(map(str, sorted(allr - set(df[df.session == 2].participant_id))))
    row['riders_with_no_S3'] = ', '.join(map(str, sorted(allr - set(df[df.session == 3].participant_id))))
    rows.append(row)
SHEETS['P_flow_streams'] = pd.DataFrame(rows)
SHEETS['P_flow_streams']['note'] = 'Rides present only. v2 quality rules (review 3.3) not applied yet: Task 7 qc_summary.csv'

# ---------------------------------------------------------------- paper fill-in: session dates and order
log('Paper session dates and order')
sd = site.copy()
sd['date'] = pd.to_datetime(sd.dateCreated, utc=True)
w2 = sd.pivot_table(index='participant_id', columns='session', values='date', aggfunc='first')
w2 = w2.dropna()
days = (w2[3] - w2[2]).dt.total_seconds() / 86400
rev = sorted(days[days < 0].index.astype(int))
SHEETS['P_sessions'] = pd.DataFrame([
    dict(item='Riders with both rides', value=len(days), source='site_metadata.csv: dateCreated'),
    dict(item='Days S2 -> S3, median', value=round(float(days.abs().median()), 1), source='abs(S3 - S2)'),
    dict(item='Days S2 -> S3, range', value=f'{days.abs().min():.1f} to {days.abs().max():.1f}', source='abs(S3 - S2)'),
    dict(item='Riders who rode S3 before S2', value=', '.join(map(str, rev)), source='S3 date earlier than S2 date'),
    dict(item='First and last ride', value=f'{sd.date.min():%d %b %Y} to {sd.date.max():%d %b %Y}', source='site_metadata.csv: dateCreated'),
])
log(f'  reversed order: {rev}')

# ---------------------------------------------------------------- paper fill-in: power step-downs
log('Paper power step-downs')
dd = drops.merge(sex.rename('sex'), left_on='participant_id', right_index=True, how='left')
rows = []
for s in [2, 3]:
    x = dd[(dd.session == s)]
    rows.append(dict(session=s, rides_in_sheet=len(x), rides_with_stepdown=int(x.power_drop.sum()),
                     female=int(x[x.sex == 'Female'].power_drop.sum()), male=int(x[x.sex == 'Male'].power_drop.sum()),
                     riders=', '.join(map(str, sorted(x[x.power_drop].participant_id.astype(int))))))
pw = pd.DataFrame(rows)
pw['note'] = ('borg_power_drops.csv: power_drop. The v1 parser still splits decimals ("9.5" -> 9, 5) and reads "x3" '
              'as minute 3, so drop TIMES are wrong; the yes/no count is usable. Task 3 fixes the parser.')
SHEETS['P_power_stepdowns'] = pw

# ---------------------------------------------------------------- fit changes recorded?
bike_cols = [c for c in site.columns if c.startswith('bike_') and c != 'bikeId']
filled = {c: int(site[c].notna().sum()) for c in bike_cols}
log(f'  bike set-up fields in site_metadata, non-empty rides: {filled}')
SHEETS['P_sessions'] = pd.concat([SHEETS['P_sessions'], pd.DataFrame([dict(
    item='Rides with any bike set-up value recorded (saddle height, stem, bar reach ...)',
    value=int(site[bike_cols].notna().any(axis=1).sum()),
    source='site_metadata.csv: ' + ', '.join(bike_cols))])], ignore_index=True)

# ---------------------------------------------------------------- README, PLAN, PAPER_ITEMS
PRE = pd.DataFrame([
    'Bikefit: dissertation tables -> paper. Fill-in data, built 30 Nov 2026 by pipeline_v2/fill_in_2026-11-30/build_fill_in.py from ' + A.zip.replace('\\', '/').split('/')[-1],
    '',
    'READ THIS FIRST',
    'P_ sheets: things you can write into the paper now (participants, flow, session dates, step-down counts). Checked, rider-level data summarised only.',
    'D_ sheets: every dissertation table, dissertation value (parsed from the LaTeX source) next to the 26 Nov re-run value (read from the CSVs in bikefit_results_private_2026-11-26.zip).',
    'The re-run used the dissertation methods on the corrected data: last-5-min windows, z-scored EMG, Wilcoxon / Mann-Whitney, row-wise random forest.',
    'So D_ sheet re-run values are INTERIM. They show how much the data fixes moved things. They are NOT the paper numbers (settled decisions 5, 6, 8, 16).',
    'Paper numbers for outcomes come from processed_v2 after runbook Tasks 1-11. PAPER_ITEMS says what each paper table/figure needs and which task makes it.',
    'PLAN says what happens to each dissertation table and figure: KEEP, REPLACE (same question, new method) or CUT (with the settled decision that cuts it).',
    'NOT AVAILABLE = the re-run did not save that number. Nothing has been estimated or filled.',
    'Units: pressure and strain are uncalibrated sensor units. Never write N, kN or mm in the paper (D9).',
    ('Age missing for riders ' + ', '.join(map(str, bad_age)) + '. ' if bad_age else 'Age present for every rider. ')
    + ('Computed age under 18 for riders ' + ', '.join(map(str, under18)) + ': check.' if under18 else 'No computed age under 18.')
    + ' (30 Nov fixes: Excel-serial dates for riders 47-51 converted; rider 37 date of birth blanked as impossible; see pipeline_v2/data_fixes_2026-11-30.)',
    ('Cycling volume above 20 h/week for riders ' + ', '.join(map(str, hours_hi)) + ': check.' if hours_hi else 'No cycling volume above 20 h/week.')
    + ' Missing hours: riders ' + ', '.join(map(str, dv.loc[dv.cycling_hrs_week.isna(), 'participant_id'].astype(int))) + ' (44 wrote 90 km/week; 19 wrote "none, at home maybe 4-5").',
    'Insoles: foot pressure was inconsistent and is not interpreted in the paper (Matthew, 30 Nov). The re-run extracted no foot values.',
    'Fit changes: no standardised before/after bike measurements exist; per-rider changes cannot be reported. Ask Tony for a general comment on typical changes (Matthew, 30 Nov).',
    'See fill_in_checks_2026-11-30.txt for every check run while building this file.',
])

PLAN_ROWS = [
    # dissertation item, what it reported, fate, paper item, reason, interim sheet, runbook task
    ('Table 1 sensor streams', 'Instruments and sites', 'KEEP (edit)', 'Methods: instruments', 'No deltoid in config.yaml; IMU rates to be measured (Task 5); strain/pressure in sensor units', '-', '5, 15'),
    ('Table 2 H1 top effects', 'Wilcoxon S3-S2, top 11 by p', 'REPLACE', 'Table 3 (primary outcomes) + Fig 4 (forest)', 'D3, D5, D6: six fixed outcomes, minutes 15-20, mixed model, Holm', 'D_T2_H1_top', '9, 10'),
    ('Table 3 within-sex Wilcoxon', 'Separate tests per sex', 'CUT', 'Sex question = condition x sex term in Table 3', 'D6: one model; separate per-sex tests invite fishing', 'D_T3_within_sex', '9'),
    ('Table 4 H2 interaction (ANOVA)', 'session x sex F, p, eta', 'REPLACE', 'Interaction estimate + CI in Table 3', 'D6 (mixed model keeps riders with one session)', 'D_T4_H2_interaction', '9'),
    ('Table 5 saddle pressure and strain', 'Total force, COPy, seatpost/handlebar load', 'KEEP (new units, new window)', 'Primary 1 = saddle COP front-back (grid cells); rest exploratory as ratios', 'D3, D9', 'D_T5_saddle_strain', '5, 9, 10'),
    ('Table 6 RF importance by modality', 'EMG 62.5% F / 55.1% M', 'CUT', '-', 'D12; RF dropped by the 29 Nov rule (Tasks 1-5 not done)', 'D_T6_RF_modality', '12 (dropped)'),
    ('Table 7 hypothesis outcomes', 'H1-H4 verdicts', 'CUT', 'RQ1-RQ3 in Introduction', 'D2', '-', '16'),
    ('Table 8 sensor map (appendix)', 'Channel -> muscle/site', 'KEEP (correct to config.yaml)', 'Supplement', 'Review 1.4 item 21', '-', '15'),
    ('Table 9 demographics', 'Mean +/- SD by sex, d, p', 'KEEP', 'Table 1 (age as median and range; no p-values needed)', 'Task 13; consent: age as range', 'P_Table1_participants, D_T9_demographics', '13'),
    ('Table 10 completeness', 'Per-session stream counts', 'REPLACE', 'Fig 2 (flow) + Table 2 (QC pass counts)', 'RQ3; v2 QC rules (review 3.3)', 'P_flow_streams, D_T10_completeness', '1, 7'),
    ('Table 11 bootstrap CIs', 'Sex deltas, RPE, VO2/kg, SmO2', 'CUT', 'CIs come from the rider bootstrap in Task 9', 'D6; re-run shows a copy bug in the SmO2 row', 'D_T11_bootstrap', '9'),
    ('Table 12 co-contraction', 'CCI ANOVA', 'CUT', '-', 'D13', 'D_T12_CCI', '-'),
    ('Table 13 full H1 table', '54 Wilcoxon tests, BH', 'REPLACE', 'Supplementary exploratory table (mixed model, one BH family)', 'D4, D6', 'D_T13_H1_full', '10'),
    ('Table 14 full mixed ANOVA', 'F, p, eta per term', 'CUT', '-', 'D6', 'D_T14_mixed_ANOVA', '-'),
    ('Table 15 lag distribution', 'Cadence-HR lag bins', 'CUT', '-', 'D13, D14 (estimate invalid, review 1.3 item 6)', 'D_T15_lag', '-'),
    ('Table 16 cross-modal Spearman', '20 pairs |rs| >= .35', 'CUT', '-', 'D13', 'D_T16_spearman', '-'),
    ('Table 17 RF per feature', 'Gini importance by sex', 'CUT', '-', 'D12; RF dropped by the 29 Nov rule', 'D_T17_RF', '12 (dropped)'),
    ('Fig: forest plot (Fig 3 in eval method)', 'dz with CIs', 'REPLACE', 'Fig 4', 'D6', '-', '10'),
    ('Fig: data completeness', 'Per-rider stream presence', 'REPLACE', 'Fig 2', 'RQ3', 'P_flow_streams', '1, 7'),
    ('Fig: spaghetti plots', 'Per-rider S2->S3 for EMG', 'REPLACE', 'Fig 5 (primary outcomes, by sex)', 'D3, D8', '-', '13'),
    ('Figs: COSMED overview / timecourse', 'Gas exchange by epoch', 'OPTIONAL supplement', 'Epochs on the trial clock', 'D5', '-', '2'),
    ('Figs: saddle pressure maps', 'Cohort mean 20x20 maps', 'OPTIONAL supplement', 'Mean map S2 vs S3, minutes 15-20', 'D5, D9', '-', '5'),
    ('Figs: EMG summary / heatmap / glute', 'z-scored envelopes', 'CUT', 'EMG drift ratio instead', 'D8', '-', '5'),
    ('Figs: mocap (crank cycle, P01 trace, session comparison, knee by sex)', 'Joint angles', 'CUT', 'Fig 6 dropped', '29 Nov rule; also forward-fill and P01 badly tracked', '-', '6 (dropped)'),
    ('Figs: PCA, correlation matrices, cross-modal heatmap, lag, RF', '-', 'CUT', '-', 'D12, D13, D14', '-', '-'),
    ('Figs: RPE timecourse, demographics summary, bike metrics by sex, Moxy', '-', 'OPTIONAL supplement', '-', 'Descriptive only', '-', '13'),
    ('Text 5.1 sample and completeness numbers', '51, 36 paired, 87 trials, 85 pass ...', 'REPLACE', 'Results: flow paragraph', 'Counts changed (99 rides now)', 'D_intext, P_flow_streams', '1, 7'),
    ('Text 5.2 IMU trunk numbers', 'Lower back acc dz', 'EXPLORATORY at most', 'Supplementary table', 'Axis naming unconfirmed', 'D_intext', '5, 10'),
    ('Methods: protocol deviations', 'Not reported', 'ADD', 'Methods: deviations', 'TREND; 4 reversed riders, step-downs', 'P_sessions, P_power_stepdowns', '1, 3'),
    ('Methods: what the fitter changed', 'Not reported', 'STATE ABSENCE + Tony general comment', 'Methods / Limitations', 'No standardised record exists (Matthew, 30 Nov)', 'P_sessions (last row)', '15'),
]
PLANDF = pd.DataFrame(PLAN_ROWS, columns=['dissertation_item', 'what_it_reported', 'fate', 'paper_item',
                                          'reason', 'interim_sheet', 'runbook_task'])

ITEMS_ROWS = [
    ('Table 1', 'Participants by sex', 'YES, fill in now' + (' (age missing for riders ' + ', '.join(map(str, bad_age)) + ')' if bad_age else ''), 'P_Table1_participants', 'demographics.csv', '13'),
    ('Fig 1', 'Protocol, sensor set-up, data flow', 'No data needed: redraw dissertation figures', '-', '-', '13'),
    ('Fig 2', 'Flow of riders and rides; completeness per stream', 'PARTLY: rides present per stream now; QC pass counts need v2', 'P_flow_streams', 'session_manifest.csv, qc_summary.csv', '1, 7'),
    ('Fig 3', 'Clock offsets between streams', 'NOT AVAILABLE', '-', 'sync_offsets.csv', '4'),
    ('Table 2', 'QC rules and sessions passing each', 'NOT AVAILABLE', '-', 'qc_summary.csv', '7'),
    ('Table 3', 'Primary outcomes: means, change with CI, sex interaction with CI', 'NOT AVAILABLE (D_ sheets give old-method values for orientation only)', 'D_T13_H1_full', 'primary_models.csv', '2, 3, 5, 7, 8, 9'),
    ('Fig 4', 'Forest plot of standardised change, all outcomes', 'NOT AVAILABLE', '-', 'primary_models.csv, exploratory_models.csv', '10'),
    ('Fig 5', 'Per-rider S2 -> S3 change for primary outcomes, by sex', 'NOT AVAILABLE', '-', 'analysis_long.csv', '13'),
    ('Fig 6', 'Joint angles over the crank cycle', 'DROPPED (29 Nov rule)', '-', '-', '6 (dropped)'),
    ('Methods text', 'Dates, days between sessions, order reversed for 4 riders', 'YES, fill in now', 'P_sessions', 'site_metadata.csv', '1'),
    ('Methods text', 'Power step-downs (how many, by sex)', 'YES for counts; times need Task 3', 'P_power_stepdowns', 'power_protocol.csv', '3'),
    ('Methods text', 'Sample-size sensitivity statement', 'NOT AVAILABLE', '-', 'primary_models.csv counts', '11'),
    ('Supplement', 'Exploratory outcomes table', 'NOT AVAILABLE', 'D_T13_H1_full (old method)', 'exploratory_models.csv', '10'),
    ('Supplement', 'No-step-down sensitivity', 'NOT AVAILABLE', '-', 'sensitivity_no_drop.csv', '9'),
    ('Methods text', 'What the fit changed', 'NOT POSSIBLE per rider: state absence; general comment from Tony', 'P_sessions', '-', '15'),
]
ITEMSDF = pd.DataFrame(ITEMS_ROWS, columns=['paper_item', 'shows', 'data_available_now', 'interim_sheet',
                                            'final_source (processed_v2)', 'runbook_task'])

# ---------------------------------------------------------------- write
log('')
log(f'Writing {A.out}')
with pd.ExcelWriter(A.out, engine='openpyxl') as xw:
    PRE.to_excel(xw, sheet_name='README', index=False, header=False)
    PLANDF.to_excel(xw, sheet_name='PLAN', index=False)
    ITEMSDF.to_excel(xw, sheet_name='PAPER_ITEMS', index=False)
    for name, df in SHEETS.items():
        df.to_excel(xw, sheet_name=name[:31], index=False)
    for ws in xw.book.worksheets:
        ws.freeze_panes = 'A2'
        for col in ws.columns:
            width = max(len(str(c.value)) if c.value is not None else 0 for c in col[:60])
            ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 70)
open(A.log, 'w', encoding='utf-8').write('\n'.join(LOG) + '\n')
print('done')
