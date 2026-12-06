# Drift check: FAIL

- baseline `data/real/cicids2017_dev.csv` (n=1,552,414) vs incoming `data/real/cicids2017_holdout.csv` (n=547,557)
- worst feature: **flow_duration** D=0.2404 (warn>0.05, fail>0.1)
| feature | KS D | verdict |
|---|---:|---|
| flow_duration | 0.2404 | FAIL |
| tot_fwd_pkts | 0.2320 | FAIL |
| tot_bwd_pkts | 0.2067 | FAIL |
| flow_pkts_s | 0.2079 | FAIL |
| pkt_len_mean | 0.2339 | FAIL |
| syn_flag_cnt | 0.1924 | FAIL |

score KS D=0.2207 (FAIL)

**Action:** STOP — distribution moved; governance re-review required before operational use (memo i015)
