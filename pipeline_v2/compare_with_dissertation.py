"""Side-by-side: dissertation (May 2026) vs notebook re-run on corrected data (26 Nov 2026).
Dissertation values are transcribed from Matthew_Pearson_Dissertation.pdf (tables named per row).
Re-run values are read from results/rerun_2026-11-26/stats/*.csv. Group-level only."""
import pandas as pd, numpy as np, sys
NEW = sys.argv[1] if len(sys.argv) > 1 else "results/rerun_2026-11-26/stats"
OUT = sys.argv[2] if len(sys.argv) > 2 else "results/rerun_2026-11-26/comparison_with_dissertation.xlsx"
rd = lambda f: pd.read_csv(f'{NEW}/{f}')
rows = []
def add(table, item, stat, diss, new, note=''):
    rows.append(dict(table=table, item=item, statistic=stat, dissertation=diss, rerun=new, note=note))

# ---------- Table 13 / Table 2: H1 paired effects (all features) ----------
T13 = [  # label, rerun variable, n, MS2, MS3, delta, dz, p, pFDR
('VCO2 (ml/min)','VCO2',36,3018.7,3182.6,163.8,0.43,0.001,0.024),
('EMG left calf','left_calf_emg',36,0.595,0.553,-0.042,-0.56,0.001,0.024),
('VO2/kg','VO2/kg',36,41.88,47.06,5.18,0.46,0.003,0.053),
('VT (L)','VT',36,2.10,2.22,0.12,0.49,0.005,0.053),
('EE (kcal)','EEkc',36,21466,23987,2521,0.39,0.005,0.053),
('Heart rate (bpm)','heart_rate',36,173.2,162.0,-11.2,-0.35,0.010,0.086),
('Right calf SmO2 (%)','right_calf_saturated',35,43.66,36.24,-7.42,-0.37,0.013,0.100),
('VO2 (ml/min)','VO2',36,3204.9,3373.5,168.6,0.38,0.016,0.108),
('EMG right lower back','right_lower_back_emg',36,0.586,0.654,0.068,0.36,0.041,0.221),
('RPE at 9 min','rpe_9min',36,7.42,6.92,-0.50,-0.36,0.041,0.221),
('Right glute SmO2 (%)','right_glute_saturated',36,45.62,54.17,8.55,0.41,0.050,0.244),
('Right glute tHgb','right_glute_total_hgb',36,21.41,19.50,-1.91,-0.36,0.060,0.270),
('Left calf SmO2 (%)','left_calf_saturated',35,43.73,38.73,-5.00,-0.29,0.065,0.270),
('PetCO2','PetCO2',36,74.33,36.52,-37.81,-0.23,0.074,0.287),
('EMG left shin','left_shin_emg',36,0.622,0.643,0.021,0.26,0.095,0.332),
('RPE at 4 min','rpe_4min',36,6.17,5.79,-0.38,-0.30,0.100,0.332),
('Right hamstring SmO2','right_hamstring_saturated',36,41.92,47.57,5.65,0.26,0.105,0.332),
('CHO ox. rate','CHO',34,2.89,3.12,0.23,0.32,0.134,0.375),
('PetO2','PetO2',36,107.0,109.7,2.70,0.15,0.135,0.375),
('VE/VCO2','VE/VCO2',36,35.97,32.41,-3.55,-0.18,0.139,0.375),
('R. quad outer SmO2','right_quad_outer_saturated',34,33.75,30.43,-3.32,-0.22,0.168,0.420),
('VE/VO2','VE/VO2',36,30.89,41.32,10.43,0.15,0.176,0.420),
('Left glute SmO2','left_glute_saturated',34,54.13,47.62,-6.51,-0.24,0.179,0.420),
('R. quad outer tHgb','right_quad_outer_total_hgb',34,19.92,19.77,-0.16,-0.07,0.209,0.470),
('EMG right calf','right_calf_emg',36,0.585,0.565,-0.020,-0.25,0.239,0.516),
('EMG left hamstring','left_hamstring_emg',36,0.595,0.615,0.020,0.22,0.293,0.586),
('EMG left lat','left_lat_emg',36,0.656,0.661,0.005,0.02,0.293,0.586),
('VE','VE',36,97.92,97.97,0.04,0.00,0.371,0.715),
('R. hamstring tHgb','right_hamstring_total_hgb',36,20.12,20.37,0.24,0.07,0.396,0.738),
('EMG right lat','right_lat_emg',36,0.658,0.699,0.041,0.19,0.414,0.745),
('Rf (breaths/min)','Rf',36,47.06,45.47,-1.59,-0.20,0.451,0.770),
('L. hamstring tHgb','left_hamstring_total_hgb',35,19.74,20.27,0.53,0.14,0.461,0.770),
('L. quad outer SmO2','left_quad_outer_saturated',35,29.97,31.86,1.89,0.13,0.471,0.770),
('EMG left quad outer','left_quad_outer_emg',36,0.500,0.497,-0.003,-0.04,0.539,0.857),
('EMG right shin','right_shin_emg',36,0.604,0.590,-0.014,-0.19,0.581,0.897),
('L. quad outer tHgb','left_quad_outer_total_hgb',35,18.23,19.18,0.95,0.18,0.599,0.897),
('Pedal L/R balance','pedal_lr_balance',15,50.04,49.30,-0.75,-0.16,0.639,0.897),
('RPE at 19 min','rpe_19min',34,8.26,8.13,-0.13,-0.11,0.642,0.897),
('L. hamstring SmO2','left_hamstring_saturated',35,52.10,48.92,-3.18,-0.17,0.656,0.897),
('Cadence (rpm)','bike_cadence',36,86.50,88.03,1.53,0.17,0.669,0.897),
('EMG right quad inner','right_quad_inner_emg',36,0.533,0.522,-0.011,-0.13,0.681,0.897),
('RQ','RQ',36,0.943,0.945,0.002,0.03,0.762,0.923),
('EMG right glute','right_glute_emg',36,0.605,0.601,-0.004,-0.02,0.786,0.923),
('Left calf tHgb','left_calf_total_hgb',35,19.98,19.73,-0.24,-0.09,0.802,0.923),
('RPE at 14 min','rpe_14min',36,7.79,7.58,-0.21,-0.13,0.835,0.923),
('Left glute tHgb','left_glute_total_hgb',34,20.49,20.39,-0.10,-0.02,0.840,0.923),
('Asymmetry %','asymmetry_pct',15,6.97,6.00,-0.98,-0.19,0.847,0.923),
('EMG right hamstring','right_hamstring_emg',36,0.604,0.599,-0.004,-0.06,0.858,0.923),
('Power (W)','bike_power',36,230.9,231.1,0.15,0.01,0.858,0.923),
('EMG right quad outer','right_quad_outer_emg',36,0.496,0.492,-0.004,-0.09,0.871,0.923),
('EMG left lower back','left_lower_back_emg',36,0.569,0.587,0.018,0.11,0.895,0.923),
('EMG left quad inner','left_quad_inner_emg',36,0.529,0.529,0.00,0.00,0.895,0.923),
('Fat ox. rate','Fat',34,0.39,0.37,-0.02,-0.06,0.906,0.923),
('Right calf tHgb','right_calf_total_hgb',35,20.53,20.18,-0.34,-0.10,0.929,0.929),
]
h1 = rd('h1_prepost_overall.csv').set_index('variable')
h1_wide = []
for lab, v, n, a, b, d, dz, p, q in T13:
    r = h1.loc[v] if v in h1.index else None
    g = lambda c: (float(r[c]) if r is not None else np.nan)
    rec = dict(variable=lab, rerun_column=v, n_diss=n, n_rerun=g('n'), MS2_diss=a, MS2_rerun=g('mean_s2'),
               MS3_diss=b, MS3_rerun=g('mean_s3'), delta_diss=d, delta_rerun=g('mean_delta'),
               dz_diss=dz, dz_rerun=g('Cohen_dz'), p_diss=p, p_rerun=g('p'), pFDR_diss=q, pFDR_rerun=g('p_fdr'))
    rec['FDR<.05 diss'] = q < .05
    rec['FDR<.05 rerun'] = rec['pFDR_rerun'] < .05
    rec['direction same'] = np.sign(dz) == np.sign(rec['dz_rerun']) if dz != 0 else ''
    h1_wide.append(rec)
    for s, x, y in [('n', n, rec['n_rerun']), ('dz', dz, rec['dz_rerun']), ('p', p, rec['p_rerun']), ('pFDR', q, rec['pFDR_rerun'])]:
        add('T13 H1 paired (cohort)', lab, s, x, y)
h1_wide = pd.DataFrame(h1_wide)
missing_h1 = sorted(set(h1.index) - {t[1] for t in T13})

# ---------- Table 14: mixed ANOVA ----------
T14 = [('VO2/kg','last5min_VO2/kg','sex_assigned',5.27,.028,.134),('VO2/kg','last5min_VO2/kg','session',7.40,.010,.179),
('VO2/kg','last5min_VO2/kg','Interaction',0.36,.553,.010),('VE','last5min_VE','sex_assigned',11.87,.002,.259),
('VE','last5min_VE','session',0.00,.988,0.0),('VE','last5min_VE','Interaction',3.17,.084,.085),
('RQ','last5min_RQ','sex_assigned',0.70,.407,.020),('RQ','last5min_RQ','session',0.03,.875,.001),
('RQ','last5min_RQ','Interaction',1.35,.254,.038),('RPE 19 min','rpe_min19','Interaction',7.78,.009,.196),
('L. lower back EMG','last5min_left_lower_back_emg','sex_assigned',4.84,.035,.125),
('L. lower back EMG','last5min_left_lower_back_emg','Interaction',0.38,.540,.011),
('L. quad outer EMG','last5min_left_quad_outer_emg','Interaction',1.41,.244,.040),
('L. hamstring EMG','last5min_left_hamstring_emg','Interaction',3.21,.082,.086),
('R. hamstring EMG','last5min_right_hamstring_emg','Interaction',0.27,.607,.008),
('R. calf EMG','last5min_right_calf_emg','sex_assigned',4.45,.042,.116),
('R. calf EMG','last5min_right_calf_emg','Interaction',1.32,.259,.037),
('R. glute EMG','last5min_right_glute_emg','Interaction',0.95,.336,.027)]
ma = rd('mixed_anova_results.csv')
t14 = []
for lab, v, src, F, p, e in T14:
    r = ma[(ma.variable == v) & (ma.Source == src)]
    r = r.iloc[0] if len(r) else None
    rec = dict(variable=lab, source=src.replace('sex_assigned','Sex').replace('session','Session'),
               F_diss=F, F_rerun=r.F if r is not None else np.nan, p_diss=p, p_rerun=r.p_unc if r is not None else np.nan,
               np2_diss=e, np2_rerun=r.np2 if r is not None else np.nan,
               df_rerun=f'{int(r.DF1)},{int(r.DF2)}' if r is not None else '')
    t14.append(rec)
    for s in ['F', 'p', 'np2']:
        add('T14 mixed ANOVA', f'{lab} | {rec["source"]}', s, rec[s+'_diss'], rec[s+'_rerun'])
t14 = pd.DataFrame(t14)

# ---------- Table 11: bootstrap CIs ----------
bs = rd('bootstrap_cis.csv')
T11 = [('RPE 19 min | Male','RPE delta','Male',-0.575,-1.075,-0.100),('RPE 19 min | Female','RPE delta','Female',0.500,-0.036,1.000),
('RPE 19 min | Male-Female','RPE delta','Male-Female diff',-1.075,-1.786,-0.343),
('VO2/kg | Male-Female','VO2/kg delta','Male-Female diff',-2.315,-9.631,4.713),
('SmO2 (right glute) | Male-Female','SmO2 delta','Male-Female diff',7.395,-8.826,24.593)]
t11 = []
for lab, v, sx, m, lo, hi in T11:
    r = bs[(bs.variable == v) & (bs.sex == sx)].iloc[0]
    t11.append(dict(item=lab, mean_diss=m, mean_rerun=r.mean_delta, lo_diss=lo, lo_rerun=r.ci95_lo, hi_diss=hi, hi_rerun=r.ci95_hi,
                    excludes0_diss=(lo > 0) or (hi < 0), excludes0_rerun=(r.ci95_lo > 0) or (r.ci95_hi < 0)))
    for s, x, y in [('mean', m, r.mean_delta), ('ci_lo', lo, r.ci95_lo), ('ci_hi', hi, r.ci95_hi)]:
        add('T11 bootstrap CI', lab, s, x, y)
t11 = pd.DataFrame(t11)

# ---------- Table 12: CCI ----------
cci = rd('cci_anova_results.csv')
T12 = [('Quad/Hamstring','quad_hamstring_cci','sex_assigned',0.45,.509,.013),('Quad/Hamstring','quad_hamstring_cci','session',0.01,.936,0.0),
('Quad/Hamstring','quad_hamstring_cci','Interaction',1.08,.305,.031),('TA/Gastroc','ta_gastroc_cci','sex_assigned',3.02,.091,.082),
('TA/Gastroc','ta_gastroc_cci','session',0.31,.581,.009),('TA/Gastroc','ta_gastroc_cci','Interaction',0.30,.587,.009)]
t12 = []
for lab, v, src, F, p, e in T12:
    r = cci[(cci.variable == v) & (cci.Source == src)].iloc[0]
    t12.append(dict(pair=lab, source=src, F_diss=F, F_rerun=r.F, p_diss=p, p_rerun=r.p_unc, np2_diss=e, np2_rerun=r.np2))
    for s, x, y in [('F', F, r.F), ('p', p, r.p_unc), ('np2', e, r.np2)]:
        add('T12 CCI ANOVA', f'{lab} | {src}', s, x, y)
t12 = pd.DataFrame(t12)

# ---------- Table 3: within-sex paired tests ----------
sc = rd('stats_corrected.csv'); w = sc[sc.test == 'wilcoxon']
T3 = [('Female','VO2','last5min_VO2',.79,.010,.104),('Female','VO2/kg','last5min_VO2/kg',.62,.010,.104),('Female','VE','last5min_VE',.65,.026,.178),
('Female','L. hamstring EMG','last5min left hamstring',.75,.018,.149),('Female','L. calf EMG','last5min left calf',-.56,.035,.187),
('Female','L. glute SmO2','last5min_left_glute_saturated',-.65,.049,.187),('Female','R. quad outer SmO2','last5min_right_quad_outer_saturated',-.76,.012,.104),
('Female','R. calf SmO2','last5min_right_calf_saturated',-.74,.020,.149),('Female','R. quad outer tHgb','last5min_right_quad_outer_total_hgb',-.62,.035,.187),
('Male','Heart rate','heart_rate',-.62,.032,.187),('Male','L. calf EMG','last5min left calf',-.54,.016,.149),('Male','R. calf EMG','last5min right calf',-.52,.038,.187),
('Male','RPE at 4 min','RPE 4min',-.48,.033,.187),('Male','RPE at 9 min','RPE 9min',-.84,.001,.020),('Male','RPE at 19 min','RPE 19min',-.50,.034,.187)]
t3 = []
for sx, lab, v, dz, p, q in T3:
    r = w[(w.label == v) & (w.sex == sx)]
    r = r.iloc[0] if len(r) else None
    g = lambda c: (float(r[c]) if r is not None else np.nan)
    t3.append(dict(sex=sx, variable=lab, n_rerun=g('n'), dz_diss=dz, dz_rerun=g('dz'), p_diss=p, p_rerun=g('p'), pFDR_diss=q, pFDR_rerun=g('p_fdr')))
    for s, x, y in [('dz', dz, g('dz')), ('p', p, g('p')), ('pFDR', q, g('p_fdr'))]:
        add('T3 within-sex paired', f'{sx} | {lab}', s, x, y)
t3 = pd.DataFrame(t3)

# ---------- Table 5: saddle pressure and strain ----------
ps = rd('pressure_stats.csv'); sg = rd('strain_gauge_stats.csv')
T5 = [('Saddle total force','All',ps,'location','saddle','metric','total_force','S2_vs_S3_overall',-21777,-0.90,'<.001'),
('Saddle total force','Female',ps,'location','saddle','metric','total_force','S2_vs_S3_Female',-12117,-0.93,.005),
('Saddle total force','Male',ps,'location','saddle','metric','total_force','S2_vs_S3_Male',-28678,-1.02,'<.001'),
('Saddle COPy','All',ps,'location','saddle','metric','cop_y','S2_vs_S3_overall',0.45,0.85,'<.001'),
('Saddle COPy','Female',ps,'location','saddle','metric','cop_y','S2_vs_S3_Female',0.39,1.04,.003),
('Saddle COPy','Male',ps,'location','saddle','metric','cop_y','S2_vs_S3_Male',0.49,0.79,.004),
('Seatpost S1 mean load','All',sg,'sensor','Seatpost','channel','seatpost_s1_last5_mean','S2_vs_S3_overall',-386,-1.02,'<.001'),
('Handlebar S1 mean load','All',sg,'sensor','Handlebar','channel','handlebar_s1_last5_mean','S2_vs_S3_overall',26.6,0.83,'<.001'),
('Handlebar S1 mean load','Female',sg,'sensor','Handlebar','channel','handlebar_s1_last5_mean','S2_vs_S3_Female',17.2,0.74,.017),
('Handlebar S1 mean load','Male',sg,'sensor','Handlebar','channel','handlebar_s1_last5_mean','S2_vs_S3_Male',32.9,0.91,.001)]
t5 = []
for lab, grp, df, k1, v1, k2, v2, comp, d, dz, p in T5:
    r = df[(df[k1] == v1) & (df[k2] == v2) & (df.comparison == comp)].iloc[0]
    pr = r.p_fdr if (df is sg) else r.p
    t5.append(dict(metric=lab, group=grp, n_rerun=r.n, delta_diss=d, delta_rerun=r.mean_delta, dz_diss=dz, dz_rerun=r.Cohen_dz,
                   p_diss=p, p_rerun=pr, p_type='Wilcoxon p (strain: FDR within strain family, as in Table 5)'))
    for s, x, y in [('delta', d, r.mean_delta), ('dz', dz, r.Cohen_dz), ('p', p, pr)]:
        add('T5 saddle/strain', f'{lab} | {grp}', s, x, y)
t5 = pd.DataFrame(t5)

# ---------- Table 9: demographics tests ----------
dm = sc[sc.modality == 'demographics'].set_index('label')
T9 = [('Age','age_years',-0.26,0.92),('Height','height_cm',-1.94,'<.001'),('Weight','weight_kg',-1.25,'<.001'),('Inside leg',None,-0.90,0.003),
('FTP','ftp_w',-1.47,'<.001'),('Relative power','w_per_kg',-0.63,0.046),('Cycling h/wk','cycling_hrs_week',0.33,0.87)]
t9 = []
for lab, v, d, p in T9:
    r = dm.loc[v] if v in dm.index else None
    t9.append(dict(variable=lab, n_F_rerun=r.n_a if r is not None else np.nan, n_M_rerun=r.n_b if r is not None else np.nan,
                   d_diss=d, d_rerun=r.d if r is not None else np.nan, p_diss=p, p_rerun=r.p if r is not None else np.nan,
                   note='' if r is not None else 'not in re-run stats tables'))
    add('T9 demographics', lab, 'd', d, r.d if r is not None else np.nan); add('T9 demographics', lab, 'p', p, r.p if r is not None else np.nan)
t9 = pd.DataFrame(t9)

# ---------- Table 16: cross-modal Spearman ----------
cm = rd('crossmodal_spearman.csv')
nm = {'L. lower back EMG':'last5min_left_lower_back_emg','R. lower back EMG':'last5min_right_lower_back_emg','R. lat EMG':'last5min_right_lat_emg',
'L. lat EMG':'last5min_left_lat_emg','R. calf EMG':'last5min_right_calf_emg','R. quad inner EMG':'last5min_right_quad_inner_emg','RQ':'last5min_RQ',
'L. shin EMG':'last5min_left_shin_emg','VO2/kg':'last5min_VO2/kg','L. hamstring EMG':'last5min_left_hamstring_emg','R. glute EMG':'last5min_right_glute_emg',
'VE':'last5min_VE','R. quad outer EMG':'last5min_right_quad_outer_emg','RPE at 19 min':'rpe_min19','R. shin EMG':'last5min_right_shin_emg'}
T16 = [('L. lower back EMG','R. lower back EMG',.64),('R. lat EMG','L. lat EMG',.61),('R. calf EMG','R. quad inner EMG',.54),('RQ','R. lat EMG',-.52),
('R. calf EMG','L. shin EMG',.48),('VO2/kg','L. hamstring EMG',.47),('R. glute EMG','R. lower back EMG',.47),('RQ','VO2/kg',-.45),('VE','VO2/kg',.44),
('R. lat EMG','R. lower back EMG',.43),('L. lower back EMG','L. lat EMG',.42),('VO2/kg','R. lat EMG',.41),('L. lower back EMG','R. lat EMG',.41),
('R. lower back EMG','L. lat EMG',.41),('R. quad inner EMG','R. quad outer EMG',.39),('R. glute EMG','L. lat EMG',.38),('R. calf EMG','R. quad outer EMG',.38),
('VE','RPE at 19 min',.36),('R. shin EMG','L. lat EMG',-.35),('L. hamstring EMG','L. lat EMG',.34)]
t16 = []
for a, b, r_ in T16:
    x, y = nm[a], nm[b]
    r = cm[((cm.var1 == x) & (cm.var2 == y)) | ((cm.var1 == y) & (cm.var2 == x))]
    r = r.iloc[0] if len(r) else None
    t16.append(dict(var1=a, var2=b, rs_diss=r_, rs_rerun=r.r_s if r is not None else np.nan, p_rerun=r.p if r is not None else np.nan,
                    n_rerun=r.n if r is not None else np.nan))
    add('T16 cross-modal rs', f'{a} ~ {b}', 'r_s', r_, r.r_s if r is not None else np.nan)
t16 = pd.DataFrame(t16)

# ---------- Table 17: RF importances ----------
rf = rd('rf_feature_importances.csv').set_index('feature')
fm = {'Left hamstring EMG':'left_hamstring_emg','Left calf EMG':'left_calf_emg','VO2/kg':'VO2/kg','Right glute EMG':'right_glute_emg',
'Right quad outer EMG':'right_quad_outer_emg','Right lat EMG':'right_lat_emg','Right lower back EMG':'right_lower_back_emg',
'Left quad outer EMG':'left_quad_outer_emg','Left lat EMG':'left_lat_emg','Bike cadence':'bike_cadence','RQ':'RQ','Right calf EMG':'right_calf_emg',
'Left lower back EMG':'left_lower_back_emg','Right hamstring EMG':'right_hamstring_emg','VE':'VE','RPE at 19 min':'rpe_min19',
'Right quad inner EMG':'right_quad_inner_emg','VO2 slope':'vo2_slope_ml_min_per_min','Left quad inner EMG':'left_quad_inner_emg',
'Right shin EMG':'right_shin_emg','Bike power':'bike_power','Left shin EMG':'left_shin_emg'}
T17 = [('Left hamstring EMG',.0956,.0441),('Left calf EMG',.0686,.0569),('VO2/kg',.0675,.0353),('Right glute EMG',.0580,.0321),
('Right quad outer EMG',.0568,.0537),('Right lat EMG',.0555,.0369),('Right lower back EMG',.0520,.0714),('Left quad outer EMG',.0488,.0511),
('Left lat EMG',.0448,.0375),('Bike cadence',.0438,.0442),('RQ',.0436,.0504),('Right calf EMG',.0420,.0485),('Left lower back EMG',.0370,.0378),
('Right hamstring EMG',.0370,.0390),('VE',.0360,.0419),('RPE at 19 min',.0359,.0409),('Right quad inner EMG',.0344,.0363),('VO2 slope',.0310,.0639),
('Left quad inner EMG',.0304,.0421),('Right shin EMG',.0289,.0446),('Bike power',.0286,.0308),('Left shin EMG',.0238,.0605)]
t17 = []
for lab, f_, m_ in T17:
    r = rf.loc[fm[lab]]
    t17.append(dict(feature=lab, F_diss=f_, F_rerun=r.importance_Female, M_diss=m_, M_rerun=r.importance_Male))
    add('T17 RF importance', lab, 'Female', f_, r.importance_Female); add('T17 RF importance', lab, 'Male', m_, r.importance_Male)
t17 = pd.DataFrame(t17)
t17['rankF_diss'] = t17.F_diss.rank(ascending=False).astype(int); t17['rankF_rerun'] = t17.F_rerun.rank(ascending=False).astype(int)
t17['rankM_diss'] = t17.M_diss.rank(ascending=False).astype(int); t17['rankM_rerun'] = t17.M_rerun.rank(ascending=False).astype(int)

long = pd.DataFrame(rows)
num = lambda s: pd.to_numeric(s, errors='coerce')
long['difference (rerun - diss)'] = num(long.rerun) - num(long.dissertation)

readme = pd.DataFrame({'About this workbook': [
'Dissertation (May 2026) vs the same eight notebooks re-run on the corrected data (26 Nov 2026).',
'Dissertation values: transcribed from Matthew_Pearson_Dissertation.pdf; each sheet is named after the dissertation table.',
'Re-run values: read from results/rerun_2026-11-26/stats/*.csv on branch paper-v2 (group-level files).',
'Same methods as the dissertation (last-5-min windows, z-scored EMG, Wilcoxon/Mann-Whitney, BH-FDR). NOT the paper analysis.',
'Do not quote dissertation numbers in the paper (settled decision 14). This is a check of how much the data fixes moved things.',
'p-values reported as "<.001" in the dissertation are kept as text.',
f'H1 variables in the re-run that are not in Table 13: {missing_h1 if missing_h1 else "none"}',
'Paired n rose from 36 to 46-48 in the re-run (more session-3 rides recovered). EE, VE/VO2 and VE/VCO2 stay at n=36 because the 13 COSMED files rebuilt from XML do not carry those columns.',
'CHECK: in the re-run bootstrap_cis.csv the SmO2 male-female mean (-2.579) equals the VO2/kg one exactly while the CIs differ. Probably a bug in notebook 06; not investigated yet.',
'Inside-leg length (Table 9) is not in the re-run stats tables.',
]})
with pd.ExcelWriter(OUT) as xw:
    readme.to_excel(xw, 'README', index=False)
    h1_wide.to_excel(xw, 'T13_H1_paired', index=False)
    t3.to_excel(xw, 'T3_within_sex', index=False)
    t14.to_excel(xw, 'T14_mixed_ANOVA', index=False)
    t11.to_excel(xw, 'T11_bootstrap', index=False)
    t5.to_excel(xw, 'T5_saddle_strain', index=False)
    t9.to_excel(xw, 'T9_demographics', index=False)
    t12.to_excel(xw, 'T12_CCI', index=False)
    t16.to_excel(xw, 'T16_crossmodal', index=False)
    t17.to_excel(xw, 'T17_RF', index=False)
    long.to_excel(xw, 'all_long', index=False)
long.to_csv(OUT.replace('.xlsx', '_long.csv'), index=False)
print('rows long:', len(long), '| unmatched rerun values:', int(num(long.rerun).isna().sum()))
print('H1 FDR survivors diss:', list(h1_wide.loc[h1_wide['FDR<.05 diss'], 'variable']), '| rerun:', list(h1_wide.loc[h1_wide['FDR<.05 rerun'] == True, 'variable']))
print('H1 direction flips:', list(h1_wide.loc[h1_wide['direction same'] == False, 'variable']))
