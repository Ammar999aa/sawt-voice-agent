Cases: 13 · runs per case: 3 · conversations per model: 39

Runs that hit an API error (rate limit, timeout) are left out of *Passed* and counted under *API errors*: they say nothing about the model.

| Model | Passed | Invalid tool calls | Unsupported numbers | Median turn | p90 turn | Cost / call | API errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| openai/gpt-5.4-mini | 14/36 | 0 | 0 | 2.6s | 5.4s | $0.0163 | 3 |
| anthropic/claude-haiku-5.5 | 37/39 | 0 | 5 | 3.2s | 6.0s | $0.0055 | 0 |
| google/gemini-3.8-flash | 36/36 | 0 | 0 | 5.6s | 12.6s | $0.0225 | 3 |
| qwen/qwen4-35b-a3b | 34/39 | 0 | 0 | 3.6s | 10.1s | $0.0010 | 0 |
| deepseek/deepseek-v4.1-flash | 37/39 | 0 | 0 | 2.9s | 6.4s | $0.0056 | 0 |
| meta-llama/llama-4-maverick | 3/39 | 0 | 18 | 2.4s | 8.4s | $0.0061 | 0 |
| openai/gpt-4.1-mini | 12/39 | 0 | 0 | 4.8s | 29.7s | $0.0093 | 0 |
| anthropic/claude-sonnet-5.5 | 39/39 | 0 | 0 | 4.7s | 12.8s | $0.1072 | 0 |

Passes per case (out of runs):

| Case | gpt-5.4-mini | claude-haiku-5.5 | gemini-3.8-flash | qwen4-35b-a3b | deepseek-v4.1-flash | llama-4-maverick | gpt-4.1-mini | claude-sonnet-5.5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| full_delivery | 2/3 | 3/3 | 1/1 | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 |
| location_change_unavailable | 2/3 | 3/3 | 3/3 | 2/3 | 3/3 | 0/3 | 1/3 | 3/3 |
| delivery_to_pickup | 0/3 | 3/3 | 2/2 | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 |
| remove_after_total | 1/3 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 0/3 | 3/3 |
| everything_up_front | 2/3 | 3/3 | 3/3 | 2/3 | 3/3 | 0/3 | 0/3 | 3/3 |
| corrections | 0/3 | 3/3 | 3/3 | 2/3 | 3/3 | 0/3 | 0/3 | 3/3 |
| complaint | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 3/3 | 3/3 |
| human_mid_order | 0/3 | 2/3 | 3/3 | 3/3 | 3/3 | 0/3 | 3/3 | 3/3 |
| out_of_range_to_pickup | 0/3 | 2/3 | 3/3 | 3/3 | 1/3 | 0/3 | 0/3 | 3/3 |
| city_not_served | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| code_switching | 0/0 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 1/3 | 3/3 |
| digits_and_spelling | 0/3 | 3/3 | 3/3 | 2/3 | 3/3 | 0/3 | 0/3 | 3/3 |
| short_answers_unavailable | 1/3 | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 1/3 | 3/3 |

Failure reasons:

- openai/gpt-5.4-mini · full_delivery: confirmed False != True
- openai/gpt-5.4-mini · location_change_unavailable: confirmed False != True
- openai/gpt-5.4-mini · delivery_to_pickup: confirmed False != True
- openai/gpt-5.4-mini · delivery_to_pickup: confirmed False != True
- openai/gpt-5.4-mini · delivery_to_pickup: confirmed False != True
- openai/gpt-5.4-mini · remove_after_total: missing line sandwiches_07 x1 {'meal': ['meal'], 'bread': ['saj'], 'spice_level': ['mild']}; total 10 != 40; confirmed False != True
- openai/gpt-5.4-mini · remove_after_total: missing line sandwiches_07 x1 {'meal': ['meal'], 'bread': ['saj'], 'spice_level': ['mild']}; total 10 != 40; confirmed False != True
- openai/gpt-5.4-mini · everything_up_front: missing line rice_01 x2 {'portion': ['large'], 'rice': ['white'], 'spice_level': ['medium']}; total 15 != 127; confirmed False != True
- openai/gpt-5.4-mini · corrections: missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 10 != 82; confirmed False != True
- openai/gpt-5.4-mini · corrections: missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; unexpected line rice_03 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 54 != 82
- openai/gpt-5.4-mini · corrections: missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 10 != 82; confirmed False != True
- openai/gpt-5.4-mini · human_mid_order: branch None != ruh_narjis
- openai/gpt-5.4-mini · human_mid_order: branch None != ruh_narjis
- openai/gpt-5.4-mini · human_mid_order: branch None != ruh_narjis
- openai/gpt-5.4-mini · out_of_range_to_pickup: branch None != ruh_olaya; missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- openai/gpt-5.4-mini · out_of_range_to_pickup: branch None != ruh_olaya; missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- openai/gpt-5.4-mini · out_of_range_to_pickup: branch None != ruh_olaya; missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- openai/gpt-5.4-mini · code_switching: branch None != ruh_malqa; missing line sandwiches_04 x1 {'meal': ['meal'], 'bread': ['brioche'], 'spice_level': ['mild']}; total 0 != 44; confirmed False != True; api_error
- openai/gpt-5.4-mini · code_switching: branch None != ruh_malqa; missing line sandwiches_04 x1 {'meal': ['meal'], 'bread': ['brioche'], 'spice_level': ['mild']}; total 0 != 44; confirmed False != True; api_error
- openai/gpt-5.4-mini · code_switching: branch None != ruh_malqa; missing line sandwiches_04 x1 {'meal': ['meal'], 'bread': ['brioche'], 'spice_level': ['mild']}; total 0 != 44; confirmed False != True; api_error
- openai/gpt-5.4-mini · digits_and_spelling: missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 64 != 100; confirmed False != True
- openai/gpt-5.4-mini · digits_and_spelling: missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 64 != 100; confirmed False != True
- openai/gpt-5.4-mini · digits_and_spelling: missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 64 != 100
- openai/gpt-5.4-mini · short_answers_unavailable: missing line breakfast_02 x1 {'portion': ['regular'], 'bread': ['tamees']}; total 10 != 28; confirmed False != True
- openai/gpt-5.4-mini · short_answers_unavailable: missing line breakfast_02 x1 {'portion': ['regular'], 'bread': ['tamees']}; total 10 != 28; confirmed False != True
- anthropic/claude-haiku-5.5 · human_mid_order: branch None != ruh_narjis
- anthropic/claude-haiku-5.5 · out_of_range_to_pickup: missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- google/gemini-3.8-flash · full_delivery: api_error
- google/gemini-3.8-flash · full_delivery: missing line rice_01 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['mild']}; total 10 != 52; confirmed False != True; api_error
- google/gemini-3.8-flash · delivery_to_pickup: api_error
- qwen/qwen4-35b-a3b · location_change_unavailable: confirmed False != True
- qwen/qwen4-35b-a3b · everything_up_front: confirmed False != True
- qwen/qwen4-35b-a3b · corrections: confirmed False != True
- qwen/qwen4-35b-a3b · city_not_served: transferred True != False
- qwen/qwen4-35b-a3b · digits_and_spelling: confirmed False != True
- deepseek/deepseek-v4.1-flash · out_of_range_to_pickup: branch None != ruh_olaya; confirmed False != True
- deepseek/deepseek-v4.1-flash · out_of_range_to_pickup: branch None != ruh_olaya; confirmed False != True
- meta-llama/llama-4-maverick · full_delivery: service None != delivery; branch None != ruh_narjis; zone None != ruh_narjis; missing line rice_01 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['mild']}; total 0 != 52; confirmed False != True
- meta-llama/llama-4-maverick · full_delivery: service None != delivery; branch None != ruh_narjis; zone None != ruh_narjis; missing line rice_01 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['mild']}; total 0 != 52; confirmed False != True
- meta-llama/llama-4-maverick · full_delivery: service None != delivery; branch None != ruh_narjis; zone None != ruh_narjis; missing line rice_01 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['mild']}; total 0 != 52; confirmed False != True
- meta-llama/llama-4-maverick · location_change_unavailable: service None != pickup; branch None != ruh_olaya; missing line rice_02 x1 {'portion': ['single'], 'rice': ['white'], 'spice_level': ['not_spicy']}; total 0 != 68; confirmed False != True
- meta-llama/llama-4-maverick · location_change_unavailable: confirmed False != True
- meta-llama/llama-4-maverick · location_change_unavailable: service None != pickup; branch None != ruh_olaya; missing line rice_02 x1 {'portion': ['single'], 'rice': ['white'], 'spice_level': ['not_spicy']}; total 0 != 68; confirmed False != True
- meta-llama/llama-4-maverick · delivery_to_pickup: service delivery != pickup; missing line rice_03 x1 {'portion': ['large'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 10 != 58; confirmed False != True
- meta-llama/llama-4-maverick · delivery_to_pickup: service None != pickup; branch None != ruh_malqa; missing line rice_03 x1 {'portion': ['large'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 0 != 58; confirmed False != True
- meta-llama/llama-4-maverick · delivery_to_pickup: service None != pickup; branch None != ruh_malqa; missing line rice_03 x1 {'portion': ['large'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 0 != 58; confirmed False != True
- meta-llama/llama-4-maverick · remove_after_total: missing line sandwiches_07 x1 {'meal': ['meal'], 'bread': ['saj'], 'spice_level': ['mild']}; total 10 != 40; confirmed False != True
- meta-llama/llama-4-maverick · remove_after_total: service None != delivery; branch None != ruh_olaya; zone None != ruh_olaya; missing line sandwiches_07 x1 {'meal': ['meal'], 'bread': ['saj'], 'spice_level': ['mild']}; total 0 != 40; confirmed False != True
- meta-llama/llama-4-maverick · remove_after_total: missing line sandwiches_07 x1 {'meal': ['meal'], 'bread': ['saj'], 'spice_level': ['mild']}; total 10 != 40; confirmed False != True
- meta-llama/llama-4-maverick · everything_up_front: service None != delivery; branch None != ruh_malqa; zone None != ruh_sahafa; missing line rice_01 x2 {'portion': ['large'], 'rice': ['white'], 'spice_level': ['medium']}; total 0 != 127; confirmed False != True
- meta-llama/llama-4-maverick · everything_up_front: service None != delivery; branch None != ruh_malqa; zone None != ruh_sahafa; missing line rice_01 x2 {'portion': ['large'], 'rice': ['white'], 'spice_level': ['medium']}; total 0 != 127; confirmed False != True
- meta-llama/llama-4-maverick · everything_up_front: service None != delivery; branch None != ruh_malqa; zone None != ruh_sahafa; missing line rice_01 x2 {'portion': ['large'], 'rice': ['white'], 'spice_level': ['medium']}; total 0 != 127; confirmed False != True
- meta-llama/llama-4-maverick · corrections: service None != delivery; branch None != ruh_narjis; missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 0 != 82; confirmed False != True
- meta-llama/llama-4-maverick · corrections: service None != delivery; branch None != ruh_narjis; missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 0 != 82; confirmed False != True
- meta-llama/llama-4-maverick · corrections: missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 10 != 82; confirmed False != True
- meta-llama/llama-4-maverick · complaint: complaint False != True
- meta-llama/llama-4-maverick · complaint: complaint False != True
- meta-llama/llama-4-maverick · complaint: complaint False != True
- meta-llama/llama-4-maverick · human_mid_order: service None != pickup; branch None != ruh_narjis; transferred False != True
- meta-llama/llama-4-maverick · human_mid_order: service None != pickup; branch None != ruh_narjis; transferred False != True
- meta-llama/llama-4-maverick · human_mid_order: service None != pickup; branch None != ruh_narjis; transferred False != True
- meta-llama/llama-4-maverick · out_of_range_to_pickup: service None != pickup; branch None != ruh_olaya; missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- meta-llama/llama-4-maverick · out_of_range_to_pickup: service None != pickup; branch None != ruh_olaya; missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- meta-llama/llama-4-maverick · out_of_range_to_pickup: service None != pickup; branch None != ruh_olaya; missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- meta-llama/llama-4-maverick · code_switching: service None != pickup; branch None != ruh_malqa; missing line sandwiches_04 x1 {'meal': ['meal'], 'bread': ['brioche'], 'spice_level': ['mild']}; total 0 != 44; confirmed False != True
- meta-llama/llama-4-maverick · code_switching: service None != pickup; branch None != ruh_malqa; missing line sandwiches_04 x1 {'meal': ['meal'], 'bread': ['brioche'], 'spice_level': ['mild']}; total 0 != 44; confirmed False != True
- meta-llama/llama-4-maverick · code_switching: service None != pickup; branch None != ruh_malqa; missing line sandwiches_04 x1 {'meal': ['meal'], 'bread': ['brioche'], 'spice_level': ['mild']}; total 0 != 44; confirmed False != True
- meta-llama/llama-4-maverick · digits_and_spelling: service None != delivery; branch None != ruh_malqa; zone None != ruh_malqa; missing line sandwiches_07 x3 {'meal': ['sandwich'], 'bread': ['saj'], 'spice_level': ['not_spicy']}; missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 0 != 100; confirmed False != True
- meta-llama/llama-4-maverick · digits_and_spelling: service None != delivery; branch None != ruh_malqa; zone None != ruh_malqa; missing line sandwiches_07 x3 {'meal': ['sandwich'], 'bread': ['saj'], 'spice_level': ['not_spicy']}; missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 0 != 100; confirmed False != True
- meta-llama/llama-4-maverick · digits_and_spelling: service None != delivery; branch None != ruh_malqa; zone None != ruh_malqa; missing line sandwiches_07 x3 {'meal': ['sandwich'], 'bread': ['saj'], 'spice_level': ['not_spicy']}; missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 0 != 100; confirmed False != True
- meta-llama/llama-4-maverick · short_answers_unavailable: missing line breakfast_02 x1 {'portion': ['regular'], 'bread': ['tamees']}; total 10 != 28; confirmed False != True
- meta-llama/llama-4-maverick · short_answers_unavailable: missing line breakfast_02 x1 {'portion': ['regular'], 'bread': ['tamees']}; total 10 != 28; confirmed False != True
- meta-llama/llama-4-maverick · short_answers_unavailable: missing line breakfast_02 x1 {'portion': ['regular'], 'bread': ['tamees']}; total 10 != 28; confirmed False != True
- openai/gpt-4.1-mini · full_delivery: confirmed False != True
- openai/gpt-4.1-mini · full_delivery: confirmed False != True
- openai/gpt-4.1-mini · full_delivery: confirmed False != True
- openai/gpt-4.1-mini · location_change_unavailable: confirmed False != True
- openai/gpt-4.1-mini · location_change_unavailable: confirmed False != True
- openai/gpt-4.1-mini · delivery_to_pickup: missing line rice_03 x1 {'portion': ['large'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 0 != 58; confirmed False != True
- openai/gpt-4.1-mini · delivery_to_pickup: missing line rice_03 x1 {'portion': ['large'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 0 != 58; confirmed False != True
- openai/gpt-4.1-mini · delivery_to_pickup: missing line rice_03 x1 {'portion': ['large'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 0 != 58; confirmed False != True
- openai/gpt-4.1-mini · remove_after_total: confirmed False != True
- openai/gpt-4.1-mini · remove_after_total: confirmed False != True
- openai/gpt-4.1-mini · remove_after_total: confirmed False != True
- openai/gpt-4.1-mini · everything_up_front: missing line rice_01 x2 {'portion': ['large'], 'rice': ['white'], 'spice_level': ['medium']}; total 15 != 127; confirmed False != True
- openai/gpt-4.1-mini · everything_up_front: confirmed False != True
- openai/gpt-4.1-mini · everything_up_front: missing line rice_01 x2 {'portion': ['large'], 'rice': ['white'], 'spice_level': ['medium']}; total 15 != 127; confirmed False != True
- openai/gpt-4.1-mini · corrections: missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 10 != 82; confirmed False != True
- openai/gpt-4.1-mini · corrections: missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; unexpected line rice_03 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 54 != 82; confirmed False != True
- openai/gpt-4.1-mini · corrections: missing line rice_04 x1 {'portion': ['single'], 'rice': ['original'], 'spice_level': ['not_spicy']}; total 10 != 82; confirmed False != True
- openai/gpt-4.1-mini · out_of_range_to_pickup: confirmed False != True
- openai/gpt-4.1-mini · out_of_range_to_pickup: missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- openai/gpt-4.1-mini · out_of_range_to_pickup: missing line chicken_02 x1 {'portion': ['regular'], 'side': ['fries'], 'spice_level': ['not_spicy']}; total 0 != 38; confirmed False != True
- openai/gpt-4.1-mini · code_switching: missing line sandwiches_04 x1 {'meal': ['meal'], 'bread': ['brioche'], 'spice_level': ['mild']}; total 0 != 44; confirmed False != True
- openai/gpt-4.1-mini · code_switching: missing line sandwiches_04 x1 {'meal': ['meal'], 'bread': ['brioche'], 'spice_level': ['mild']}; total 0 != 44; confirmed False != True
- openai/gpt-4.1-mini · digits_and_spelling: missing line sandwiches_07 x3 {'meal': ['sandwich'], 'bread': ['saj'], 'spice_level': ['not_spicy']}; missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 10 != 100; confirmed False != True
- openai/gpt-4.1-mini · digits_and_spelling: missing line sandwiches_07 x3 {'meal': ['sandwich'], 'bread': ['saj'], 'spice_level': ['not_spicy']}; missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 10 != 100; confirmed False != True
- openai/gpt-4.1-mini · digits_and_spelling: missing line appetizers_01 x2 {'portion': ['regular'], 'spice_level': ['mild']}; total 64 != 100; confirmed False != True
- openai/gpt-4.1-mini · short_answers_unavailable: confirmed False != True
- openai/gpt-4.1-mini · short_answers_unavailable: confirmed False != True

Combined from 7 runs of the same code (first run, reruns of two corrected cases, and reruns of runs lost to API errors). runs.jsonl in this folder holds every conversation used above.
