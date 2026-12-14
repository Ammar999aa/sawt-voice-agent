Cases: 17 · runs per case: 3 · conversations per model: 51

Runs that hit an API error (rate limit, timeout) are left out of *Passed* and counted under *API errors*: they say nothing about the model.

| Model | Passed | Invalid tool calls | Unsupported numbers | Median turn | p90 turn | Cost / call | API errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| deepseek/deepseek-v4.1-flash | 50/51 | 0 | 0 | 2.0s | 4.0s | $0.0022 | 0 |

Passes per case (out of runs):

| Case | deepseek-v4.1-flash |
|---|---:|
| full_delivery | 3/3 |
| location_change_unavailable | 3/3 |
| delivery_to_pickup | 3/3 |
| remove_after_total | 2/3 |
| everything_up_front | 3/3 |
| corrections | 3/3 |
| complaint | 3/3 |
| human_mid_order | 3/3 |
| out_of_range_to_pickup | 3/3 |
| city_not_served | 3/3 |
| code_switching | 3/3 |
| digits_and_spelling | 3/3 |
| short_answers_unavailable | 3/3 |
| stutters_and_fillers | 3/3 |
| change_of_mind_mid_sentence | 3/3 |
| saudi_words | 3/3 |
| quantity_corrected_mid_sentence | 3/3 |

Failure reasons:

- deepseek/deepseek-v4.1-flash · remove_after_total: confirmed False != True
