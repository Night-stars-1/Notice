# ml — 骚扰通知分类模型训练

本目录包含双层离线模型的训练与导出管线：

1. **主模型（ONNX Runtime + 中文轻量 Transformer，`train_semantic.py`）**：
   - 基座：`hfl/minirbt-h256`（6 层 / 256 维 / 8 头，哈工大讯飞蒸馏版中文 RoBERTa-wwm-ext）。
   - 同时输出 `logit`（基础打分）与 `embedding`（L2 归一化 256 维语义向量，供 App 端实时语义残差微调）。
   - 导出动态 INT8 量化模型 `app/src/main/assets/model/spam_semantic_int8.onnx`（约 10 MB）、词表 `app/src/main/assets/model/vocab.txt` 与端到端校验文件 `app/src/test/resources/model/semantic_parity.json`。
2. **兜底模型（纯 Kotlin 哈希 n-gram 逻辑回归，`train.py`）**：
   - 运行在 `system_server` 内（约 256 KB），当 `:ai` 进程冷启动超时或不可用时自动无缝降级。
   - 导出 `app/src/main/resources/model/spam_v1.bin` 与 `app/src/test/resources/model/parity.json`。

## 训练语义主模型（推荐）

```bash
cd ml
uv sync --group dev --group semantic
uv run --group semantic train_semantic.py
# 若有自己的真实通知判定 CSV，可追加微调：
uv run --group semantic train_semantic.py --extra data/你的通知判定.csv
```

- 语料组成：公开中英文垃圾短信语料 + `synth_notifications.py` 生成的现代 App 通知语料（电商促销、直播开播、热搜震惊体、签到领金币、会员/借贷推广，以及聊天红包、快递取件、外卖配送、打车/12306、银行收支、登录安全等强干扰正常通知）+ 可选 `--extra` 真实 CSV。
- 结构化元数据：`input_format.py` 与 Kotlin 端 `NotificationInputFormatter.kt` 逐字符一致，支持 `[大图通知]` / `[会话消息]` / `[推广分类]` / `[消息分类]` / `[推广渠道]` / `[业务渠道]`，训练时采用 50% metadata dropout，确保纯文本和带元数据都能精准判定。

## 训练纯 Kotlin 兜底模型

```bash
cd ml
uv run train.py --C 2.0 --weight-clip 6.0 --synth-weight 5.0
uv run train.py --extra data/你的通知判定.csv --C 2.0 --weight-clip 6.0
```

- `--weight-clip 6.0`：int8 量化前截断极值权重，避免单桶极值把全局量化步长拉大导致其余权重归零。
- 标签映射：`垃圾广告`、`骚扰` → 1，`正常` → 0；文本 = 去重后的标题 + 换行 + 正文。
- CSV 里是个人通知内容，放在 `ml/data/`（已被 `.gitignore` 忽略），不要提交。

## 测试

```bash
cd ml && uv run --group dev pytest -q
```
