# Method assumptions

Every method runs only when named in the recipe. Effective parameters, provider version,
input/output columns, units, masks, diagnostics, and lineage are retained. No method selection
or parameter tuning is automatic.

## Built-in transforms

| Operation | Contract and caveats |
|---|---|
| missing.handle | Explicit error, flag, drop, or bounded group-local interpolation. Interpolation requires a numeric signal and increasing unique numeric axis; masks retain missing, non-finite, imputed, and excluded source rows. |
| select.crop | Inclusive or exclusive explicit numeric axis bounds. Cropping filters rows without crossing group/replicate boundaries. |
| sort.stable | Stable ordering by declared keys. Ordering is never inferred from an axis. |
| duplicates.handle | Explicit error, flag, keep-first, keep-last, or aggregation over a declared subset. Excluded source identities remain visible. |
| column.rename | Collision-free explicit mapping. Protected group/replicate keys cannot be silently changed. |
| unit.convert | Numeric values convert only between declared Pint-compatible dimensions; source and target units are evidence. |
| smooth.rolling | Explicit window, center, edge, and NaN policy. Short groups and affected edges are reported. Rolling smoothing changes correlation and effective resolution. |
| smooth.savgol | Savitzky-Golay smoothing requires finite data, an increasing regular axis, odd window, valid polynomial order, and compatible sampling interval.[^savitzky] |
| signal.detrend | Constant or linear group-local detrending requires finite numeric input and records removed trend evidence. It can remove a physical low-frequency effect if chosen without experimental justification. |
| filter.butterworth | Explicit order, cutoff, sampling frequency, phase, padding, and NaN policy. Cutoff must be below Nyquist and the axis must be increasing and regular.[^butterworth] |
| normalize.reference | Subtract or divide by an explicit compatible reference. Division requires a finite non-zero denominator and normally produces a unitless result. |
| normalize.range | Explicit output range from a finite, non-constant group range. Reported extrema/denominator make the scaling reviewable. |
| baseline.polynomial | Explicit degree least-squares baseline on an increasing unique axis. Coefficients have derived units; rank, condition, baseline, and residual evidence are retained. Polynomial baselines may absorb broad physical structure. |
| baseline.rolling_quantile | Explicit odd window, quantile, edge, and NaN policy. The estimated baseline and residual are retained; window and quantile encode a scientific assumption. |

Missing and non-finite values are never repaired unless missing.handle is declared. All
transforms execute independently inside group and replicate partitions and publish a new
named immutable stage.

## Built-in analyses

| Operation | Contract and caveats |
|---|---|
| summary | Count, location, spread, quantiles, extrema, trapezoidal area, and gradient with explicit missing/gap policy. Area and gradient segment at excluded rows and acquisition gaps instead of bridging them. Replicate-then-group aggregation weights experimental units equally. |
| distribution | Explicit variable and bins/range with exact included source rows. Histograms describe the observed sample and do not establish a population distribution. |
| scatter | Explicit variable pair with pairwise-valid source identities. It does not search undeclared pairs. |
| correlation | Pearson or Spearman on explicit pairs with pairwise sample count, assumptions, and multiplicity context.[^pearson][^spearman] Correlation is not causation; repeated or time-dependent rows may not be independent experimental units. |
| robust_outlier | Median/MAD-based robust scores with explicit threshold and sensitivity context.[^mad] Zero-MAD and insufficient samples are diagnosed. Results are candidates, not automatic exclusions or physical anomalies. |
| robust_change_candidate | Conservative offline score on increasing segmented axes with explicit window/threshold and sensitivity.[^changepoint] Scores never bridge excluded rows and are labeled candidate_not_conclusion. |

Every metric identifies its source stage, lineage, columns, units, exclusion policy, effective
sample count, source-row identities, and group/replicate aggregation.

## Built-in figures

| Operation | Contract and caveats |
|---|---|
| trace_overlay | Named raw/processed stages on common axes with optional missing, imputed, excluded, edge, and gap context. |
| distribution | Renders the exact distribution analysis table; it cannot recompute bins silently. |
| scatter | Renders the exact pairwise scatter table; it retains analysis and source references. |

Figure recipes specify size, DPI, formats, labels, limits, grouping, and style. Plot
specification and data references are scientific evidence; rendered bytes depend on the
recorded Matplotlib, FreeType, backend, operating system, and font environment.

## References

[^savitzky]: A. Savitzky and M. J. E. Golay, Analytical Chemistry 36 (1964), 1627-1639, DOI 10.1021/ac60214a047.
[^butterworth]: S. Butterworth, Experimental Wireless and the Wireless Engineer 7 (1930), 536-541.
[^pearson]: K. Pearson, Proceedings of the Royal Society of London 58 (1895), 240-242.
[^spearman]: C. Spearman, The American Journal of Psychology 15 (1904), 72-101.
[^mad]: C. Leys et al., Journal of Experimental Social Psychology 49 (2013), 764-766, DOI 10.1016/j.jesp.2013.03.013.
[^changepoint]: C. Truong, L. Oudre, and N. Vayatis, Signal Processing 167 (2020), 107299, DOI 10.1016/j.sigpro.2019.107299.
