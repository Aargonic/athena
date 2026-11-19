| Config | Settings | GPU layers | Cold: first word (typ/worst s) | Cold: load s | Warm: first word (typ/worst s) | Prompt read (warm, s) | Generation tok/s | VRAM in use (MB) | Model on GPU |
|---|---|---|---|---|---|---|---|---|---|
| baseline | FLASH_ATTENTION=0 | 41/41 | 74.2 / 81.2 | 69.3 | 2.1 / 2.2 | 0.59 | 52 | 15997 (before: 1334) | 18.6 of 27.1 GB |
| flash | FLASH_ATTENTION=1 | 41/41 | 69.5 / 71.0 | 64.9 | 1.9 / 2.0 | 0.43 | 55 | 15537 (before: 955) | 14.1 of 22.2 GB |
| flash_q8 | FLASH_ATTENTION=1, KV_CACHE_TYPE=q8_0 | 41/41 | 69.1 / 72.8 | 64.7 | 1.9 / 2.0 | 0.43 | 55 | 15411 (before: 956) | 14.0 of 22.0 GB |
| ctx_8k | FLASH_ATTENTION=1, KV_CACHE_TYPE=q8_0, num_ctx=8192 | 41/41 | 67.9 / 72.2 | 63.2 | 1.9 / 1.9 | 0.41 | 57 | 15466 (before: 955) | 14.0 of 21.9 GB |
| ctx_32k | FLASH_ATTENTION=1, KV_CACHE_TYPE=q8_0, num_ctx=32768 | 41/41 | 69.0 / 71.1 | 64.4 | 2.0 / 2.0 | 0.43 | 55 | 15453 (before: 955) | 14.0 of 22.3 GB |
| mmap | FLASH_ATTENTION=1, KV_CACHE_TYPE=q8_0, use_mmap=True | 41/41 | 71.8 / 73.5 | 62.7 | 2.3 / 2.4 | 0.83 | 55 | 15459 (before: 1003) | 14.0 of 14.2 GB |
