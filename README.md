# Notice

基于 LSPosed 的通知过滤模块，Hook `system_server` 拦截不想看到的通知。  
支持关键词 / 正则规则和**完全离线的 AI 骚扰识别**，支持手动标注微调。  
**注意：该应用完全由 AI 生成，是否安装请自行判断。**

**目前仅在红米 K90 上测试，功能正常。**

## 界面


| 规则                                   | 记录                                  | 记录详情                                        |
| :------------------------------------: | :-----------------------------------: | :-------------------------------------------: |
| ![规则](docs/screenshots/01-rules.png) | ![记录](docs/screenshots/02-logs.png) | ![记录详情](docs/screenshots/03-log-detail.png) |



| 设置                                      | 选择应用                                        |
| :---------------------------------------: | :-------------------------------------------: |
| ![设置](docs/screenshots/04-settings.png) | ![选择应用](docs/screenshots/05-app-picker.png) |


## 功能

**规则拦截**

- 多条规则，每条可设置：包含任一 / 包含全部 / 不包含 / 包含 A 且不含 B / 正则 / 全部内容。
- 按应用限定范围（白名单或黑名单），单条规则可随时开关。

**AI 骚扰识别**

- **双层离线语义架构**：主模型为基于 ONNX Runtime（仅 `arm64-v8a`）的中文轻量 Transformer（`hfl/minirbt-h256` INT8，约 10 MB），运行在独立 `:ai` 进程中，结合通知正文与样式/分类/渠道等结构化元数据打分；`system_server` 限时调用并在冷启动或异常时自动无缝降级到内置 256 KB 纯 Kotlin 兜底模型，无网络请求。
- 规则未命中时对通知打分，分数 ≥ 阈值即拦截；阈值 0.50–0.99 可调（默认 0.90）。
- 含验证码 / verification code / OTP 等字样的通知**永远不会被模型拦截**。
- 可以设置排除指定应用。

**端侧微调**

- 在记录详情里把通知标为「骚扰」或「正常」，App 会冻结 Transformer 主干，在本地 256 维语义向量与包名偏置上实时拟合残差分类头（语义相近的其他推送也会同步生效），同时同步更新 `system_server` 兜底模型的稀疏修正量。
- 一键清除标注即可恢复内置模型。数据不出设备。

**记录**

- 记录每条通知的拦截结果、命中规则、骚扰分数和完整的通知字段。
- 按拦截 / 放行 / AI 筛选，按应用多选筛选，全文搜索。
- 下载进度条等同一条通知的反复更新会合并成一条，显示更新次数。

## 环境要求

- Android 10（API 29）及以上。
- 支持 **libxposed 新版 API（API 100+）** 的框架，例如 LSPosed 的新 API 版本；旧版 `XposedBridge` API 不支持。
- 作用域为**系统框架（`system`）**，由模块静态声明，无需手动勾选。
- 通话、闹钟、导航、媒体、前台服务通知始终放行。

## 安装与使用

1. 安装 APK，在 LSPosed 中启用模块，重启手机。
2. 打开 Notice，「规则」页顶部显示「已激活」即表示注入成功。
3. 「设置 → 通用」打开「启用关键词拦截」；在「规则」页添加规则。
4. 「设置 → AI」打开「智能识别骚扰」，先用默认阈值观察几天「记录」里的分数，有误杀就调高阈值。
5. 遇到判断错误的通知，在记录详情里标注「骚扰」/「正常」，模型会随之学习。

> 修改设置立即生效，不需要重启；只有更新模块本身需要重启手机。

## AI 模型说明

采用**双层离线架构**：

1. **主模型（ONNX 语义模型，`app/src/main/assets/model/spam_semantic_int8.onnx`）**：
   - 基座为 `hfl/minirbt-h256`（6 层、256 维隐藏层），动态 INT8 量化后约 10 MB，仅打包 `arm64-v8a`。
   - 运行在独立 `:ai` 进程（[SpamScoreProvider.kt](app/src/main/java/moe/notice/filter/provider/SpamScoreProvider.kt)），带空闲自动卸载与 `onTrimMemory` 内存释放；`system_server` 通过非稳定 Binder 客户端限时调用（350 ms），绝不阻塞或影响系统稳定性。
   - 同时输出基础打分与 L2 归一化 256 维语义向量，支撑端侧语义级实时微调与分句归因解释。
   - 结合通知文本与结构化元数据（`BigPictureStyle` 大图、`MessagingStyle` 会话、`CATEGORY_PROMO` 分类、渠道名称特征），纯 Kotlin WordPiece 分词器与推理结果由 `semantic_parity.json` 单元测试逐项校验。
2. **兜底模型（纯 Kotlin 线性模型，`app/src/main/resources/model/spam_v1.bin`）**：
   - 字符 1–3 gram 哈希特征 + Logistic Regression（256 KB，带极值截断 int8 量化），在 `:ai` 进程冷启动或不可用时于 `system_server` 内即时兜底，与 `parity.json` 校验一致。

重新训练：

```bash
cd ml
uv sync --group dev --group semantic
uv run --group semantic train_semantic.py                                  # 训练并导出 ONNX 语义主模型
uv run --group semantic train_semantic.py --extra data/你的通知判定.csv      # 结合个人真实通知微调
uv run train.py --C 2.0 --weight-clip 6.0 --synth-weight 5.0               # 训练并导出纯 Kotlin 兜底模型
uv run --group dev pytest -q
```

详见 [ml/README.md](ml/README.md)。

## 构建

```bash
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"   # 或任意 JDK 17+
export ANDROID_HOME="$HOME/Library/Android/sdk"
sh ./gradlew :app:testDebugUnitTest :app:assembleDebug
```

产物在 `app/build/outputs/apk/debug/app-debug.apk`。

## 项目结构

```
app/src/main/java/moe/notice/filter/
├── xposed/        # system_server 侧：hook、规则匹配、AI 打分、日志上报
├── domain/        # 纯 Kotlin：规则模型、SpamFeatures / SpamModel / SpamJudge / SpamTuner
├── data/          # 配置与日志的编解码、标注存储、微调结果下发
├── provider/      # 接收 system_server 日志的 ContentProvider
└── ui/            # Compose（Material 3 Expressive）界面
app/src/main/resources/
├── META-INF/xposed/   # libxposed 模块声明与静态作用域
└── model/             # 内置分类模型
ml/                    # 模型训练管线（uv + scikit-learn）
docs/                  # 设计文档与截图
```

## 致谢

- [libxposed](https://github.com/libxposed) / [LSPosed](https://github.com/LSPosed/LSPosed)
- 中文垃圾短信数据集：[hrwhisper/SpamMessage](https://github.com/hrwhisper/SpamMessage)
- [SMS Spam Collection](https://archive.ics.uci.edu/dataset/228/sms+spam+collection)

