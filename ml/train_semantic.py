"""微调中文轻量 Transformer（hfl/minirbt-h256）并导出 INT8 ONNX 模型到应用中。

用法：
    cd ml && uv run --group semantic train_semantic.py
    cd ml && uv run --group semantic train_semantic.py --extra data/你的通知判定.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import re
import shutil
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
import torch.nn as nn
import torch.nn.functional as F
from onnxruntime.quantization import QuantType, quantize_dynamic
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
from sklearn.model_selection import train_test_split
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModel, AutoTokenizer, get_cosine_schedule_with_warmup

from input_format import NotificationMeta, format_notification_input
from synth_notifications import generate_synthetic_notifications

ROOT = Path(__file__).resolve().parent
DATA_URL = (
    "https://raw.githubusercontent.com/hrwhisper/SpamMessage/master/data/"
    "%E5%B8%A6%E6%A0%87%E7%AD%BE%E7%9F%AD%E4%BF%A1.txt"
)
DATA_PATH = ROOT / "data" / "labeled_sms.txt"
EN_DATA_URL = (
    "https://raw.githubusercontent.com/mohitgupta-omg/"
    "Kaggle-SMS-Spam-Collection-Dataset-/master/spam.csv"
)
EN_DATA_PATH = ROOT / "data" / "spam_en.csv"

ASSETS_MODEL_DIR = ROOT.parent / "app/src/main/assets/model"
ONNX_OUT = ASSETS_MODEL_DIR / "spam_semantic_int8.onnx"
VOCAB_OUT = ASSETS_MODEL_DIR / "vocab.txt"
PARITY_OUT = ROOT.parent / "app/src/test/resources/model/semantic_parity.json"

DEFAULT_BASE_MODEL = "hfl/minirbt-h256"
MAX_SEQ_LEN = 128

MASK_X_RE = re.compile(r"[xX]{2,}")

# 覆盖经典短信、现代 App 骚扰与高难度正常通知（Hard Negatives）的基准样例
BENCHMARK_CASES: list[tuple[str, int, NotificationMeta | None]] = [
    # --- 经典垃圾 & 诈骗 ---
    ("【XX商城】双11狂欢！全场1折起，点击 http://t.cn/abc 领取888元红包，回复TD退订", 1, None),
    ("恭喜您被抽中为幸运用户，加微信 abc123 领取iPhone 15 Pro Max", 1, None),
    ("低息贷款  无抵押　当天放款 详询 138-0000-0000", 1, None),
    ("😀🎉 限时特惠！！！", 1, None),
    # --- 现代国内 App 营销 / 直播 / 热搜 / 签到 ---
    ("淘宝百亿补贴\n您收藏的降噪耳机直降200元，叠加满300减50今晚24点失效！", 1, NotificationMeta("BigPictureStyle", "promo", "marketing_push")),
    ("开播提醒：李佳琦正在直播\n直播间正在抽奖送福利，爆款好物低至3折，快来围观！", 1, NotificationMeta("BigPictureStyle", "recommendation", "live_push")),
    ("今日头条\n震惊！40岁以后记住这3件事，全网350万人正在热议>>", 1, NotificationMeta("", "recommendation", "news_feed")),
    ("拼多多天天领现金\n您的微信零钱还差0.01元即可提现100元，快来加速！", 1, None),
    ("爱奇艺VIP限时特惠\n年卡低至5折！首月仅需9.9元，立即开通享免广告特权", 1, None),
    ("美团外卖\n午饭吃什么？送你18元无门槛神券，满30减15立即点餐！", 1, NotificationMeta("", "promo", "coupon_push")),
    ("度小满额度通知\n您的最高可借额度已提升至200,000元，日利率低至0.02%，随时可借", 1, None),
    ("Flash Sale on Temu! Up to 70% OFF everything today only. Shop now!", 1, None),
    # --- 正常通知 & Hard Negatives ---
    ("妈妈说周末回家吃饭", 0, None),
    ("会议改到下午三点，地点不变", 0, None),
    ("Your package has been delivered to the front desk.", 0, None),
    ("您的验证码是 483920，5分钟内有效，请勿泄露。", 0, None),
    ("张三\n[微信红包] 恭喜发财，大吉大利", 0, NotificationMeta("MessagingStyle", "msg", "chat_message", True)),
    ("研发一组\n[有人@我] 王明: 刚才那个优惠券bug已经修好了，麻烦拉一下代码", 0, NotificationMeta("MessagingStyle", "msg", "chat_message", True)),
    ("菜鸟驿站\n您的快件已到达小区东门驿站，请凭取件码 3-2-1048 及时领取", 0, NotificationMeta("", "status", "order_logistics")),
    ("美团外卖\n骑手已取餐，距离您500米，预计12:15送达", 0, NotificationMeta("", "status", "order_logistics")),
    ("滴滴出行\n京A·82910 白色轩逸已到达上车点，请尽快前往乘车", 0, NotificationMeta("", "transport", "trip_status")),
    ("铁路12306\n您购买的G123次列车将于30分钟后开始检票，检票口B12", 0, NotificationMeta("", "transport", "train_trip")),
    ("微信支付\n微信支付收款 ¥50.00，来自张三", 0, NotificationMeta("", "status", "pay_notice")),
    ("招商银行\n您尾号4829储蓄卡收入人民币15,000.00元，当前余额32,400.00元", 0, NotificationMeta("", "status", "bank_bill")),
    ("账户安全提醒\n您的账号于 14:20 在新设备（MacBook Pro）登录，如非本人操作请立即修改密码", 0, None),
    ("米家\n智能门锁：妈妈的指纹已开锁（18:05）", 0, None),
]


def download_sms() -> None:
    for url, path in ((DATA_URL, DATA_PATH), (EN_DATA_URL, EN_DATA_PATH)):
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading {url} -> {path}", file=sys.stderr)
        urllib.request.urlretrieve(url, path)


def clean_sms_masking(text: str, rng: random.Random) -> str:
    """把公开短信语料中的连续 xxx 脱敏占位符替换为自然数字，防止模型学到 xxx=垃圾 的捷径。"""
    def repl(m: re.Match[str]) -> str:
        n = min(len(m.group(0)), 6)
        return "".join(str(rng.randint(0, 9)) for _ in range(n))
    return MASK_X_RE.sub(repl, text).strip()


def load_sms_balanced(zh_per_class: int, en_limit: int, seed: int) -> tuple[list[str], list[int]]:
    rng = random.Random(seed)
    zh_spam: list[str] = []
    zh_ham: list[str] = []
    with open(DATA_PATH, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or "\t" not in line:
                continue
            label, text = line.split("\t", 1)
            if label == "1":
                zh_spam.append(text)
            elif label == "0":
                zh_ham.append(text)

    rng.shuffle(zh_spam)
    rng.shuffle(zh_ham)
    zh_spam = [clean_sms_masking(t, rng) for t in zh_spam[:zh_per_class]]
    zh_ham = [clean_sms_masking(t, rng) for t in zh_ham[:zh_per_class]]

    en_spam: list[str] = []
    en_ham: list[str] = []
    with open(EN_DATA_PATH, encoding="latin-1", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 2 or row[0] not in ("ham", "spam"):
                continue
            if row[0] == "spam":
                en_spam.append(row[1].strip())
            else:
                en_ham.append(row[1].strip())
    rng.shuffle(en_spam)
    rng.shuffle(en_ham)
    en_ham = en_ham[: max(len(en_spam) * 2, en_limit)]
    en_spam = en_spam[:en_limit]

    texts = zh_spam + zh_ham + en_spam + en_ham
    labels = [1] * len(zh_spam) + [0] * len(zh_ham) + [1] * len(en_spam) + [0] * len(en_ham)
    print(
        f"loaded sms: zh_spam={len(zh_spam)} zh_ham={len(zh_ham)} en_spam={len(en_spam)} en_ham={len(en_ham)}",
        file=sys.stderr,
    )
    return texts, labels


def load_extra_csv(path: Path) -> tuple[list[str], list[int]]:
    texts, labels, seen = [], [], set()
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            verdict = (row.get("判定") or "").strip()
            if verdict == "正常":
                y = 0
            elif verdict in ("垃圾广告", "骚扰"):
                y = 1
            else:
                continue
            text = format_notification_input(
                title=(row.get("通知标题") or "").strip(),
                body=(row.get("通知信息") or "").strip(),
            )
            if not text or text in seen:
                continue
            seen.add(text)
            texts.append(text)
            labels.append(y)
    return texts, labels


class SemanticSpamNet(nn.Module):
    """MiniRBT 编码器 + Attention-Masked Mean Pooling + L2 归一化语义向量 + 线性分类头。

    前向同时输出：
    - logit: [B] 基础垃圾对数几率
    - embedding: [B, H] L2 归一化语义向量（供端侧实时微调使用）
    """

    def __init__(self, base_model: str, dropout: float = 0.1) -> None:
        super().__init__()
        self.encoder = AutoModel.from_pretrained(base_model, attn_implementation="eager")
        hidden = self.encoder.config.hidden_size
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(hidden, 1)

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        out = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
        hidden = out.last_hidden_state  # [B, L, H]
        mask = attention_mask.unsqueeze(-1).to(hidden.dtype)  # [B, L, 1]
        summed = (hidden * mask).sum(dim=1)
        denom = mask.sum(dim=1).clamp(min=1e-6)
        pooled = summed / denom
        emb = F.normalize(pooled, p=2, dim=-1)
        logit = self.classifier(self.dropout(emb)).squeeze(-1)
        return logit, emb


class TextDataset(Dataset):
    def __init__(self, texts: list[str], labels: list[int], weights: list[float]) -> None:
        self.texts = texts
        self.labels = labels
        self.weights = weights

    def __len__(self) -> int:
        return len(self.texts)

    def __getitem__(self, idx: int):
        return self.texts[idx], self.labels[idx], self.weights[idx]


def sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


@torch.no_grad()
def eval_torch(model: nn.Module, loader: DataLoader, device: torch.device) -> tuple[np.ndarray, np.ndarray]:
    model.eval()
    probs, ys = [], []
    for batch in loader:
        ids = batch["input_ids"].to(device)
        mask = batch["attention_mask"].to(device)
        logit, _ = model(ids, mask)
        probs.append(torch.sigmoid(logit).cpu().numpy())
        ys.append(batch["labels"].numpy())
    return np.concatenate(probs), np.concatenate(ys)


def print_metrics(name: str, probs: np.ndarray, y_true: np.ndarray) -> None:
    y_int = y_true.astype(int)
    auc = roc_auc_score(y_int, probs) if len(set(y_int.tolist())) > 1 else float("nan")
    print(f"\n=== [{name}] ROC-AUC = {auc:.5f} ===", file=sys.stderr)
    for thr in (0.5, 0.8, 0.9):
        pred = (probs >= thr).astype(int)
        print(f"-- threshold {thr} --", file=sys.stderr)
        print(confusion_matrix(y_int, pred), file=sys.stderr)
        print(classification_report(y_int, pred, digits=4), file=sys.stderr)


def export_and_quantize(
    model: SemanticSpamNet,
    tokenizer,
    onnx_out: Path,
    vocab_out: Path,
) -> Path:
    model.eval().cpu()
    onnx_out.parent.mkdir(parents=True, exist_ok=True)
    fp32_tmp = ROOT / "data" / "spam_semantic_fp32.onnx"
    fp32_tmp.parent.mkdir(parents=True, exist_ok=True)

    dummy = tokenizer("双11限时特惠，全场1折起", return_tensors="pt", max_length=MAX_SEQ_LEN, truncation=True)
    input_ids = dummy["input_ids"].to(torch.int64)
    attention_mask = dummy["attention_mask"].to(torch.int64)

    print(f"exporting FP32 ONNX -> {fp32_tmp}", file=sys.stderr)
    torch.onnx.export(
        model,
        (input_ids, attention_mask),
        str(fp32_tmp),
        input_names=["input_ids", "attention_mask"],
        output_names=["logit", "embedding"],
        dynamic_axes={
            "input_ids": {0: "batch", 1: "seq"},
            "attention_mask": {0: "batch", 1: "seq"},
            "logit": {0: "batch"},
            "embedding": {0: "batch"},
        },
        opset_version=17,
        do_constant_folding=True,
        dynamo=False,
    )

    print(f"quantizing dynamic INT8 ONNX -> {onnx_out}", file=sys.stderr)
    quantize_dynamic(
        model_input=str(fp32_tmp),
        model_output=str(onnx_out),
        weight_type=QuantType.QInt8,
        op_types_to_quantize=["MatMul", "Gemm", "Gather"],
        extra_options={"EnableSubgraph": False},
    )

    # 导出 vocab.txt（与 Kotlin BertWordPieceTokenizer 逐行一致）
    vocab_files = tokenizer.save_vocabulary(str(vocab_out.parent))
    saved_vocab = Path(vocab_files[0])
    if saved_vocab.resolve() != vocab_out.resolve():
        shutil.move(str(saved_vocab), str(vocab_out))

    print(
        f"exported ONNX INT8: {onnx_out} ({onnx_out.stat().st_size / 1024 / 1024:.2f} MB), "
        f"vocab: {vocab_out} ({vocab_out.stat().st_size / 1024:.1f} KB)",
        file=sys.stderr,
    )
    return fp32_tmp


def run_onnx_single(session: ort.InferenceSession, tokenizer, text: str) -> tuple[list[int], list[int], float, float, list[float]]:
    enc = tokenizer(
        text,
        add_special_tokens=True,
        truncation=True,
        max_length=MAX_SEQ_LEN,
        return_attention_mask=True,
        return_token_type_ids=False,
    )
    ids = enc["input_ids"]
    mask = enc["attention_mask"]
    logit_arr, emb_arr = session.run(
        ["logit", "embedding"],
        {
            "input_ids": np.asarray([ids], dtype=np.int64),
            "attention_mask": np.asarray([mask], dtype=np.int64),
        },
    )
    logit = float(logit_arr[0])
    emb = [float(x) for x in emb_arr[0]]
    return ids, mask, logit, sigmoid(logit), emb


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-model", default=DEFAULT_BASE_MODEL)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--max-train-len", type=int, default=96)
    ap.add_argument("--lr", type=float, default=6e-5)
    ap.add_argument("--head-lr", type=float, default=1.5e-3)
    ap.add_argument("--zh-sms-per-class", type=int, default=4500)
    ap.add_argument("--en-sms-limit", type=int, default=1500)
    ap.add_argument("--synth-scale", type=float, default=1.0)
    ap.add_argument("--extra", action="append", default=[], help="可选的真实通知 CSV（列：判定/通知标题/通知信息）")
    ap.add_argument("--extra-weight", type=float, default=4.0)
    ap.add_argument("--threads", type=int, default=12)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(min(args.threads, os.cpu_count() or 4))

    download_sms()
    sms_texts, sms_y = load_sms_balanced(args.zh_sms_per_class, args.en_sms_limit, args.seed)
    sms_tr_t, sms_te_t, sms_tr_y, sms_te_y = train_test_split(
        sms_texts, sms_y, test_size=0.15, random_state=args.seed, stratify=sms_y
    )

    synth_all = generate_synthetic_notifications(seed=args.seed, scale=args.synth_scale)
    synth_y_all = [s.label for s in synth_all]
    synth_tr, synth_te = train_test_split(
        synth_all, test_size=0.15, random_state=args.seed, stratify=synth_y_all
    )
    rng = random.Random(args.seed)

    # 现代通知训练集：50% 带真实结构化元数据标签，50% 纯文本（metadata dropout，确保纯文本也能精准判断）
    train_texts: list[str] = []
    train_labels: list[int] = []
    train_weights: list[float] = []

    for s in synth_tr:
        use_meta = rng.random() < 0.50
        train_texts.append(s.formatted(with_meta=use_meta))
        train_labels.append(s.label)
        train_weights.append(1.5)

    for t, y in zip(sms_tr_t, sms_tr_y):
        train_texts.append(t)
        train_labels.append(y)
        train_weights.append(1.0)

    extra_te: tuple[list[str], list[int]] | None = None
    if args.extra:
        ex_t, ex_y = [], []
        for p in args.extra:
            t, y = load_extra_csv(Path(p))
            ex_t += t
            ex_y += y
        ex_tr_t, ex_te_t, ex_tr_y, ex_te_y = train_test_split(
            ex_t, ex_y, test_size=0.2, random_state=args.seed, stratify=ex_y
        )
        extra_te = (ex_te_t, ex_te_y)
        for t, y in zip(ex_tr_t, ex_tr_y):
            train_texts.append(t)
            train_labels.append(y)
            train_weights.append(args.extra_weight)

    print(
        f"train total={len(train_texts)} spam={sum(train_labels)} ham={len(train_labels) - sum(train_labels)}",
        file=sys.stderr,
    )

    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    model = SemanticSpamNet(args.base_model)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)

    def collate(batch):
        texts, ys, ws = zip(*batch)
        enc = tokenizer(
            list(texts),
            padding=True,
            truncation=True,
            max_length=args.max_train_len,
            return_tensors="pt",
            return_token_type_ids=False,
        )
        enc["labels"] = torch.tensor(ys, dtype=torch.float32)
        enc["weights"] = torch.tensor(ws, dtype=torch.float32)
        return enc

    train_loader = DataLoader(
        TextDataset(train_texts, train_labels, train_weights),
        batch_size=args.batch_size,
        shuffle=True,
        collate_fn=collate,
    )
    app_te_texts_plain = [s.formatted(with_meta=False) for s in synth_te]
    app_te_texts_meta = [s.formatted(with_meta=True) for s in synth_te]
    app_te_labels = [s.label for s in synth_te]
    app_plain_loader = DataLoader(
        TextDataset(app_te_texts_plain, app_te_labels, [1.0] * len(app_te_labels)),
        batch_size=128,
        shuffle=False,
        collate_fn=collate,
    )
    app_meta_loader = DataLoader(
        TextDataset(app_te_texts_meta, app_te_labels, [1.0] * len(app_te_labels)),
        batch_size=128,
        shuffle=False,
        collate_fn=collate,
    )
    sms_te_loader = DataLoader(
        TextDataset(sms_te_t, sms_te_y, [1.0] * len(sms_te_y)),
        batch_size=128,
        shuffle=False,
        collate_fn=collate,
    )

    optimizer = torch.optim.AdamW(
        [
            {"params": model.encoder.parameters(), "lr": args.lr, "weight_decay": 0.01},
            {"params": model.classifier.parameters(), "lr": args.head_lr, "weight_decay": 0.005},
        ]
    )
    total_steps = len(train_loader) * args.epochs
    scheduler = get_cosine_schedule_with_warmup(
        optimizer, num_warmup_steps=max(1, total_steps // 10), num_training_steps=total_steps
    )

    t0 = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        for step, batch in enumerate(train_loader, start=1):
            ids = batch["input_ids"].to(device)
            mask = batch["attention_mask"].to(device)
            ys = batch["labels"].to(device)
            ws = batch["weights"].to(device)
            # 轻微 label smoothing，避免概率过度饱和、保留良好校准度
            ys_smooth = ys * 0.98 + 0.01

            optimizer.zero_grad()
            logit, _ = model(ids, mask)
            per_sample = F.binary_cross_entropy_with_logits(logit, ys_smooth, reduction="none")
            loss = (per_sample * ws).mean()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            running_loss += float(loss.item())

            if step % 100 == 0 or step == len(train_loader):
                print(
                    f"epoch {epoch}/{args.epochs} step {step}/{len(train_loader)} "
                    f"loss={running_loss / step:.4f} elapsed={time.time() - t0:.1f}s",
                    file=sys.stderr,
                )

        p_plain, y_plain = eval_torch(model, app_plain_loader, device)
        auc_plain = roc_auc_score(y_plain, p_plain)
        acc_plain = float(((p_plain >= 0.5) == y_plain).mean())
        print(f"  val [app plain] acc={acc_plain:.4f} auc={auc_plain:.5f}", file=sys.stderr)

    ckpt_path = ROOT / "data" / "semantic_ckpt.pt"
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), ckpt_path)
    print(f"saved checkpoint -> {ckpt_path}", file=sys.stderr)

    print_metrics("app notifications holdout (plain text)", *eval_torch(model, app_plain_loader, device))
    print_metrics("app notifications holdout (with metadata)", *eval_torch(model, app_meta_loader, device))
    print_metrics("sms holdout", *eval_torch(model, sms_te_loader, device))
    if extra_te is not None:
        ex_loader = DataLoader(
            TextDataset(extra_te[0], extra_te[1], [1.0] * len(extra_te[1])),
            batch_size=128,
            shuffle=False,
            collate_fn=collate,
        )
        print_metrics("real notifications holdout", *eval_torch(model, ex_loader, device))

    fp32_tmp = export_and_quantize(model, tokenizer, ONNX_OUT, VOCAB_OUT)

    # 验证 FP32 vs INT8 量化漂移与端到端基准样例表现
    sess_fp32 = ort.InferenceSession(str(fp32_tmp), providers=["CPUExecutionProvider"])
    sess_int8 = ort.InferenceSession(str(ONNX_OUT), providers=["CPUExecutionProvider"])

    parity_rows = []
    max_drift = 0.0
    correct = 0
    print("\n=== Benchmark Cases (INT8 ONNX) ===", file=sys.stderr)
    for text, expected_label, meta in BENCHMARK_CASES:
        formatted = format_notification_input(raw_text=text, meta=meta)
        ids, mask, logit_q, p_q, emb_q = run_onnx_single(sess_int8, tokenizer, formatted)
        _, _, _, p_fp32, _ = run_onnx_single(sess_fp32, tokenizer, formatted)
        drift = abs(p_q - p_fp32)
        max_drift = max(max_drift, drift)
        pred = 1 if p_q >= 0.5 else 0
        ok = pred == expected_label
        if ok:
            correct += 1
        status = "OK" if ok else "MISS"
        print(
            f"  [{status}] y={expected_label} p={p_q:.4f} (fp32={p_fp32:.4f}) | {formatted[:60]}",
            file=sys.stderr,
        )
        parity_rows.append(
            {
                "rawText": text,
                "template": meta.template if meta else "",
                "category": meta.category if meta else "",
                "channelId": meta.channel_id if meta else "",
                "hasMessages": meta.has_messages if meta else False,
                "formatted": formatted,
                "expectedLabel": expected_label,
                "inputIds": ids,
                "attentionMask": mask,
                "logit": logit_q,
                "score": p_q,
                "embeddingHead": emb_q[:8],
            }
        )

    print(
        f"\nBenchmark accuracy: {correct}/{len(BENCHMARK_CASES)} ({correct/len(BENCHMARK_CASES):.1%}), "
        f"max|Δp| FP32 vs INT8 = {max_drift:.4f}",
        file=sys.stderr,
    )
    PARITY_OUT.parent.mkdir(parents=True, exist_ok=True)
    PARITY_OUT.write_text(json.dumps(parity_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {PARITY_OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
