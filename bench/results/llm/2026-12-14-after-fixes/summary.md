Cases: 13 · runs per case: 3 · conversations per model: 39

Runs that hit an API error (rate limit, timeout) are left out of *Passed* and counted under *API errors*: they say nothing about the model.

| Model | Passed | Invalid tool calls | Unsupported numbers | Median turn | p90 turn | Cost / call | API errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek/deepseek-v4.1-flash | 37/39 | 0 | 0 | 2.3s | 4.6s | $0.0051 | 0 |
| anthropic/claude-haiku-5.5 | 38/39 | 0 | 0 | 2.7s | 5.7s | $0.0055 | 0 |

Passes per case (out of runs):

| Case | deepseek-v4.1-flash | claude-haiku-5.5 |
|---|---:|---:|
| full_delivery | 3/3 | 3/3 |
| location_change_unavailable | 3/3 | 3/3 |
| delivery_to_pickup | 2/3 | 3/3 |
| remove_after_total | 3/3 | 3/3 |
| everything_up_front | 3/3 | 3/3 |
| corrections | 3/3 | 2/3 |
| complaint | 3/3 | 3/3 |
| human_mid_order | 3/3 | 3/3 |
| out_of_range_to_pickup | 2/3 | 3/3 |
| city_not_served | 3/3 | 3/3 |
| code_switching | 3/3 | 3/3 |
| digits_and_spelling | 3/3 | 3/3 |
| short_answers_unavailable | 3/3 | 3/3 |

Failure reasons:

- deepseek/deepseek-v4.1-flash · delivery_to_pickup: confirmed False != True
- deepseek/deepseek-v4.1-flash · out_of_range_to_pickup: branch None != ruh_olaya; confirmed False != True
- anthropic/claude-haiku-5.5 · corrections: zone ruh_arid != ruh_narjis; total 87 != 82
