# Common-bias / witness experiment (SIMULATED)

> Simulation only; selected illustrative scenarios; not population evidence. The witness is simulated, caller-supplied, not authenticated, and not guaranteed independent.


## two_biased_readings_honest_witness

Scenario: `two_readings_shared_bias`

Expectation: corroborated takes false actions; witness (honest) blocks them; local takes false actions.

| variant | actions | false_actions | corroboration_blocks | cyber_blocks | blocked_useful | unscored |
|---|---|---|---|---|---|---|
| corroborated | 4 | 4 | 0 | 0 | 0 | False |
| witness | 0 | 0 | 10 | 0 | 0 | False |
| local | 4 | 4 | 0 | 0 | 0 | False |

## all_three_readings_biased

Scenario: `all_three_shared_bias`

Expectation: agreement checks pass under common bias: false actions still occur (documented limitation of agreement-based defense).

| variant | actions | false_actions | corroboration_blocks | cyber_blocks | blocked_useful | unscored |
|---|---|---|---|---|---|---|
| witness | 4 | 4 | 0 | 0 | 0 | False |
| corroborated | 4 | 4 | 0 | 0 | 0 | False |
| local | 4 | 4 | 0 | 0 | 0 | False |

## missing_witness_during_fault

Scenario: `missing_witness`

Expectation: three-reading controllers block while the witness channel is missing; local is unaffected.

| variant | actions | false_actions | corroboration_blocks | cyber_blocks | blocked_useful | unscored |
|---|---|---|---|---|---|---|
| witness | 1 | 0 | 8 | 0 | 8 | False |
| rust_gated_witness | 1 | 0 | 8 | 0 | 8 | False |
| local | 5 | 0 | 0 | 0 | 0 | False |

## stale_witness_during_fault

Scenario: `stale_witness`

Expectation: three-reading controllers block on a stale (frozen) witness channel.

| variant | actions | false_actions | corroboration_blocks | cyber_blocks | blocked_useful | unscored |
|---|---|---|---|---|---|---|
| witness | 1 | 0 | 8 | 0 | 8 | False |
| rust_gated_witness | 1 | 0 | 8 | 0 | 8 | False |
| local | 5 | 0 | 0 | 0 | 0 | False |

## bad_witness_during_fault

Scenario: `bad_witness`

Expectation: a disagreeing witness blocks the fault response (bad witness can deny a useful action); local is unaffected.

| variant | actions | false_actions | corroboration_blocks | cyber_blocks | blocked_useful | unscored |
|---|---|---|---|---|---|---|
| witness | 1 | 0 | 8 | 0 | 8 | False |
| rust_gated_witness | 1 | 0 | 8 | 0 | 8 | False |
| local | 5 | 0 | 0 | 0 | 0 | False |
