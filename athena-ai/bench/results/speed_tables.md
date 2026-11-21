| Machine | Model | Situation | Version | Runs | Re-read per request (s), p50 / p95 | First token (s), p50 / p95 | First visible (s), p50 / p95 | Writing speed (tok/s) |
|---|---|---|---|---|---|---|---|---|
| NUC | qwen3.5:2b | followup | after (num_thread=10, num_batch=128) | 20 | 1.9 / 2.1 | 2.0 / 2.3 | 2.0 / 6.9 | 9.8 |
| NUC | qwen3.5:2b | newchat | after (num_thread=10, num_batch=128) | 20 | 2.3 / 2.7 | 2.4 / 2.8 | 2.4 / 7.5 | 9.8 |
| NUC | qwen3.5:9b | followup | after (num_thread=10, num_batch=128) | 20 | 5.0 / 5.7 | 5.2 / 6.0 | 12.6 / 17.7 | 3.8 |
| NUC | qwen3.5:9b | followup | before | 20 | 71.7 / 77.1 | 72.0 / 77.4 | 80.9 / 89.2 | 3.5 |
| NUC | qwen3.5:9b | newchat | after (num_thread=10, num_batch=128) | 20 | 6.5 / 7.0 | 6.8 / 7.2 | 13.5 / 19.1 | 3.9 |
| NUC | qwen3.5:9b | newchat | before | 20 | 66.0 / 73.8 | 66.3 / 74.1 | 75.8 / 87.4 | 3.5 |
| PC | qwen3.5:35b-a3b | followup | after | 20 | 0.3 / 0.3 | 0.3 / 0.3 | 1.0 / 1.2 | 56.6 |
| PC | qwen3.5:35b-a3b | followup | before | 20 | 0.6 / 0.9 | 0.7 / 0.9 | 1.3 / 1.7 | 56.6 |
| PC | qwen3.5:35b-a3b | newchat | after | 20 | 0.4 / 0.5 | 0.5 / 0.5 | 1.1 / 1.3 | 56.9 |
| PC | qwen3.5:35b-a3b | newchat | before | 20 | 0.4 / 0.6 | 0.5 / 0.6 | 1.2 / 1.4 | 57.0 |
