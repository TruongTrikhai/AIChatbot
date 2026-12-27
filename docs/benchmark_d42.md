# Day 42: speed and memory of the service

**A typical question takes 20 seconds on the project PC, and 95% of the 22 test questions finished within 24 seconds.** The service quoted the law here. A written answer needs the rented 14B model and takes longer.

| Intel i5-12500H, 16 GB RAM, RTX 3050 with 4 GB | |
|---|---:|
| Starting the service | 43 s |
| Question answered with a quoted passage, median of 15 | 20 s |
| Question that needs a missing fact, median of 2 | 8 s |
| Highest GPU memory | 3,949 of 4,096 MiB |
| Memory of the 7B server | 6.7 GB |
| Largest Python process | 2.8 GB |

Both search models and Qwen2.5-7B stay loaded together. That leaves room for only 8 of the 7B model's layers on the GPU. On Day 11 the model ran alone with 18 layers and wrote [13.1 tokens per second](local_d11.md); here it writes about 4. The service handles one question at a time.

The questions are the first 22 picked at fixed steps from Dev: 20 that the law answers and 2 that need a fact. Nothing was changed because of their results. A replay of an evaluation used one processor core during part of the measurement, so the times are slightly pessimistic. [Figures](benchmark_d42.json), [program](../src/utils/benchmark_service.py).
