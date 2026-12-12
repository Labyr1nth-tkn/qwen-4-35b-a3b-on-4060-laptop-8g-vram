# Qwen4-35B-A3B 在 RTX 4060 Laptop 8GB 上跑 128K

> 一台 **32GB 内存、8GB 显存** 的游戏本，本地跑 35B MoE（3B 激活），**131072 上下文**，
> 实测 **86 tok/s（代码）/ 78 tok/s（中文散文）**，100K 文档首字约 57 秒。

本仓库记录我在这台机器上「把 Qwen4-35B-A3B 装进 8GB 显存 + 32GB 内存」所采用的一套**最终方案**：
完整配置、踩坑记录、实测跑分与复现步骤。所有数字都是本机实测，不是厂商宣传值。

## 这是什么，不是什么

**是**：

- 一套在 Windows 上验证可用的 **Strata 引擎 + Qwen4 UD-IQ4_XS 量化 + Q4_0 MTP 草稿 + 128K KV** 配置；
- 一份「为什么选它、为什么否决其它」的选型记录（含失败复测数据）；
- 速度 / 长上下文 / 30 题小基准 三组实测原始数据（`bench/raw/`）与自动生成的汇总（`bench/summary.md`）。

**不是**：

- 官方部署方案，也不是唯一可行解；
- 不含模型权重、不含引擎二进制（体积太大，且各有许可证）；
- 不含预设管理器、剥离代理、QQ/Cherry 等个人环境相关脚本。

## 硬件与系统

| 项目 | 规格 |
|---|---|
| CPU | Intel Core i9-13900HK（14 核 20 线程） |
| 内存 | 32GB DDR5-5200（2 × 16GB） |
| GPU | NVIDIA RTX 4060 Laptop，8GB VRAM（没有独显直连，PCIe Gen4 ×8） |
| 系统盘 | Samsung ME700 1TB SSD |
| 系统 | Windows 11（22631 系列） |
| 驱动 | NVIDIA 617.42（CUDA UMD 13.4） |
| 引擎 | Strata 0.1.77（CUDA13，q4_lite 形状） |
| 模型 | Qwen4-35B-A3B：UD-IQ4_XS 主干 18.55GB + Q4_K_XL PLE 分片 10.73GB + Q4_0 MTP 草稿约 0.7GB |

## 架构

```mermaid
flowchart LR
    A["OpenClaw / 任意 OpenAI SDK"] -->|"HTTP 127.0.0.1:8080/v1"| B["Strata 引擎 q4_lite"]
    B --> C["主干 UD-IQ4_XS 18.55GB<br/>常驻内存，按需上 GPU"]
    B --> D["PLE 分片 Q4_K_XL 10.73GB<br/>懒加载，仅取每层 PLE 张量"]
    B --> E["MTP Q4_0 草稿 700MB<br/>544MiB VRAM，spec=4"]
    B --> F["KV cache int8<br/>131072 cells，常驻 20480"]
```

一句话原理：**35B 总参数里每次只激活 3B**，所以权重不必全部进显存；把主干压到 4bit 放进 32GB 内存、
专家按需从 SSD/内存取，再用 MTP 草稿把解码吞吐拉起来，最后用 int8 KV 把 128K 上下文塞进 8GB 显存。

## 关键结论

1. **主干必须 ≤ 4bit**：8GB 显存 + 32GB 内存的组合下，Q4_K_M（38.6GB）连 page-lock 都过不了；
   UD-IQ4_XS（18.55GB）是能长期稳定跑的上限。
2. **MTP 必须用 Q4_0 原生布局**：Q2 的 legacy `-partial-N` 布局与 Strata 0.1.77 编译期 BLOB 不一致，
   启动即报 `experts.bin size mismatch`；换 Q4_0（`--experts q4_0`）后 700MB 草稿、544MiB VRAM 正常工作。
3. **KV 用 int8 + streaming**：128K 峰值 VRAM 约 6.9GB，剩余给桌面与引擎缓冲；
   常驻 20480 cells 把高频对话留在显存，冷段走 RAM/SSD。
4. **长 prefill 是瓶颈**：4K 约 1.1K tok/s，64K 约 1.77K tok/s，100K 首字 57s；
   追求「首字快」就把上下文限制在 32K 以内，追求「读整本文档」再上 128K。

## 实测跑分（摘要，详见 [bench/summary.md](./bench/summary.md)）

| 配置 | 代码 t/s | 中文散文 t/s | 4K 预填充 t/s | 30 题通过 | 峰值 VRAM |
|---|---|---|---|---|---|
| `6_human_q4 + Q4_0 MTP`（int8 KV） | 69.6 | 55.2 | 1186（客户端） | **29/30（96.7%）** | 6.7GB |
| `turbo128k`（k8v4 + turbo 旋钮） | **86.1** | **78.3** | 1082（客户端） | 28/30（93.3%） | 6.9GB |

长上下文（NIAH）：20K / 64K / 100K 三档均 **25/25**；解码 79.1 / 76.4 / 68.2 tok/s。

## 快速开始

以下路径均用占位符：`<ENGINE_ROOT>` 是 Strata 引擎目录，`<MODELS_ROOT>` 是**同时包含 `models/` 与 `packs/` 两个子目录**的模型根目录。

1. **拿引擎**：从 [Niko1221/Strata](https://github.com/Niko1221/Strata) 的 release 下载
   `strata-engine-0.1.77-...-windows-x86_64-cuda13`，解压到 `<ENGINE_ROOT>/0.1.77`。
2. **拿模型**（ModelScope，国内快）：
   ```bash
   modelscope download --model Qwen/Qwen4-35B-A3B --include "trunk40-UD-IQ4_XS.gguf" \
     "Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf" "expert-profile-40x256.bin" \
     --local_dir <MODELS_ROOT>/models/qwen4-35b-a3b
   ```
   以及预打包的 IQ4_XS 专家包 `<MODELS_ROOT>/packs/qwen4-35b-a3b-ud-iq4_xs`。
3. **准备 MTP**：`mtp_fetch` → `mtp_pack --experts q4_0` → `mtp_rt.py`，产物为
   `dense.bin` + `experts.bin` + `experts.txt` + `draft_vocab.bin`，放进
   `<MODELS_ROOT>/models/qwen4-35b-a3b/mtp-rt-q4-qwen4-1207`。
4. **写配置**：复制 [config/fast-8080.template.json](./config/fast-8080.template.json)，
   把占位符替换成本机路径，保存为 `fast-8080.json`。
5. **启动**：
   ```powershell
   "<ENGINE_ROOT>\0.1.77\strata.exe" serve --config "fast-8080.json" --port 8080
   ```
   首次加载约 15–25 秒，日志出现 `ready` 即可。
6. **验证**：
   ```bash
   curl http://127.0.0.1:8080/health
   curl http://127.0.0.1:8080/v1/models
   ```

接入 OpenClaw / 任意 OpenAI SDK 的片段见 [config/openclaw-provider.example.md](./config/openclaw-provider.example.md)。

## 目录

```
.
├── README.md
├── LICENSE
├── docs/
│   ├── 01-硬件与系统.md
│   ├── 02-方案选型.md
│   ├── 03-配置详解.md
│   ├── 04-部署与运行.md
│   ├── 05-跑分与对比.md
│   └── 06-参考仓库.md
├── config/
│   ├── fast-8080.template.json
│   └── openclaw-provider.example.md
├── tools/
│   └── make_bench_summary.py
└── bench/
    ├── summary.md
    └── raw/*.json
```

## 已知限制

- **显存余量很小**：128K 时峰值 VRAM 约 6.9–7.2GB，桌面/浏览器占一点就可能 OOM；建议关掉硬件加速浏览器或降到 64K。
- **内存同样吃紧**：加载后可用内存只剩 2–5GB，后台别开大型应用。
- **首次加载慢**：15–25 秒；之后有 OS 页缓存会快一些，但重启后重新冷加载。
- **长 prefill 慢**：100K 首字约 57 秒；这是 8GB 显存 + 4060 带宽的物理上限，不是配置问题。
- **只在单台机器验证**：i9-13900HK + 4060 Laptop + Win11；其它 CPU/GPU 可能需要调整 `--pool-workers`、`--resident-budget-gib`、`--vram-reserve-mib`。
- **引擎版本敏感**：Strata 迭代很快，不同版本的参数名/默认值可能变化，以 `strata serve --help` 为准。

## 参考与致谢

- [Niko1221/Strata](https://github.com/Niko1221/Strata)：推理引擎；
- [913688905/Qwen4-8G-32G-Six-Modes](https://github.com/913688905/Qwen4-8G-32G-Six-Modes)：模式预设与基准方法；
- [Sisyphbaous-DT-Project/qwen4-35b-a3b-8gb-vram-512k-146toks](https://github.com/Sisyphbaous-DT-Project/qwen4-35b-a3b-8gb-vram-512k-146toks)：turbo 旋钮与 512K 全池思路；
- [Qwen/Qwen4-35B-A3B](https://modelscope.cn/models/Qwen/Qwen4-35B-A3B)：模型权重；
- [steipete/openclaw](https://github.com/steipete/openclaw)：本地 Agent 接入方式。

## License

本仓库的文档与配置以 [MIT](./LICENSE) 发布。模型权重、推理引擎、上游仓库的代码分别遵循其各自许可证，
使用前请自行核对。
