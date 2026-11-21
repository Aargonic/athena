# Athena's real prompt, in tokens (qwen3.5 tokenizer via Ollama)

Whole request: **3661 tokens** (sum of parts 3629; the difference is the shared template counted once). System prompt 1300, tool descriptions **2304** (14 tools).

| Part | Section | Tokens | Share | Characters |
|---|---|---|---|---|
| tool | pc_control | 626 | 17% | 2404 |
| system | Your team | 371 | 10% | 1467 |
| system | Rules of engagement | 232 | 6% | 942 |
| tool | shared tool instructions (template) | 197 | 5% | 0 |
| system | Who you are | 185 | 5% | 713 |
| tool | ask_claude | 185 | 5% | 869 |
| system | How you talk | 148 | 4% | 600 |
| system | User Profile | 137 | 4% | 551 |
| tool | user_profile_manage | 137 | 4% | 534 |
| tool | memory_manage | 136 | 4% | 532 |
| tool | ask_all | 124 | 3% | 572 |
| tool | ask_gemini | 111 | 3% | 575 |
| tool | gaming_pc | 111 | 3% | 477 |
| tool | ask_groq | 107 | 3% | 467 |
| tool | ask_openrouter | 106 | 3% | 511 |
| tool | lock_local | 104 | 3% | 452 |
| tool | calculator | 98 | 3% | 376 |
| tool | memory_search | 97 | 3% | 382 |
| tool | web_search | 89 | 2% | 362 |
| system | Current Time | 78 | 2% | 288 |
| tool | think | 76 | 2% | 307 |
| system | Agent Persona | 58 | 2% | 243 |
| system | Agent Memory | 50 | 1% | 185 |
| system | Base system prompt | 41 | 1% | 199 |
| user | the user's message | 25 | 1% | 97 |
