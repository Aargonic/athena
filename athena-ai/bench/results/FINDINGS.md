# Why Athena's first reply is slow: findings (2026-11-19)

Data: `brain_bench.md` (5 cold + 5 warm runs per setting, replaying one real captured
request: 3,660 prompt tokens, 14 tools, 16k context), Ollama's debug server log and
`nvidia-smi dmon` traces (raw/, not in git), Athena's request times from both traces.db files.
PC: RTX 4070 Ti SUPER 16 GB, Ryzen 7 5700X, 32 GB RAM; Ollama 0.40.16; qwen3.5:35b-a3b Q4_K_M.

## What the raw data shows
- **Cold (model not loaded): about 68 s to the first word, in every configuration.** Of that,
  about 64 s is Ollama's model load (`load_duration`) and about 3 s is reading the prompt.
- **Warm: about 2 s** to the first word, then about 55 tokens/s.
- **The load isn't the disk.** The 19.7 GB model file reads in 2.3 s (8.7 GB/s, from Windows'
  file cache).
- **The server log** says `disabling mmap for llama-server load by default reason=windows_cuda`
  and `CUDA0 model buffer 12,538 MiB, CUDA_Host 7,638 MiB` (the expert weights stay in pinned
  system RAM). `llama-server started in 67.23 seconds`.
- **The dmon trace:** graphics memory fills to 13.7 GB within about 5 s, then the GPU sits at
  its idle level for about 50 s while the loader prepares the weights on the CPU, then warms up.
  So the time is spent in Ollama's loader on the CPU side, not in the GPU, the disk or the
  context size.
- **Asking for mmap back** (`use_mmap: true`) doesn't help: 72 s cold, and warm prompt reading
  gets slower (0.83 s vs 0.43 s).

## Settings
| Setting | Effect (measured) | Decision |
|---|---|---|
| Flash attention on | Prompt read 0.59 → 0.43 s; generation 52 → 55 tok/s; model 27.1 → 22.2 GB total, 18.6 → 14.1 GB on GPU | **On** |
| q8_0 conversation memory | Slightly less graphics memory (15,537 → 15,411 MB in use); same speed | **On** |
| Context 8k / 16k / 32k | No measurable difference in load time or speed at this prompt size | **Keep 16k fixed.** A different size forces a reload, so the app's pre-warm uses 16k too. |
| mmap | No gain cold, slower warm | Off (Ollama's default) |
| GPU layers | Ollama already puts 41/41 layers on the GPU, with experts in RAM | Default |

## Graphics-memory headroom
With the brain loaded: about **15.4 GB of 16.4 GB in use**. Before loading: about 1.0 GB
(desktop, Wallpaper Engine, ComfyUI idle). That leaves **under 1 GB** for a game or
ComfyUI while the brain is loaded. If either needs more, Ollama's request fails with a GPU
error, and the router now falls back to the NUC's brain.

## Keep-alive, from your real usage
31 real requests (16–18 Nov; partly testing, so a small sample). Assuming cold = 68 s and warm = 2 s:

| Keep-alive | Replies cold | Average wait | Graphics memory held |
|---|---|---|---|
| 5 min (Ollama default) | 42% | 30 s | 3% of the time |
| **30 min** | **23%** | **17 s** | **11%** |
| 2 h | 13% | 11 s | 23% |

**Recommendation: 30 minutes.** It roughly halves the cold replies of the 5-minute default.
Going to 2 hours saves about 6 s more on average but doubles how often a game or ComfyUI
would find the GPU full.

**Plus pre-warm.** The Athena app now asks the PC to load the brain the moment it opens, so
the 65 s pass while you're typing your first message.

Applied to the PC (user environment variables, confirmed in Ollama's server log):
`OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_KEEP_ALIVE=30m`.
To change the keep-alive: `setx OLLAMA_KEEP_ALIVE 2h`, then restart Ollama.
