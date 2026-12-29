from input_format import NotificationMeta, combine_title_body, format_notification_input, metadata_tags
from synth_notifications import generate_synthetic_notifications


def test_combine_title_body_deduplicates():
    assert combine_title_body("标题", "正文") == "标题\n正文"
    assert combine_title_body("标题", "标题") == "标题"
    assert combine_title_body("标题", "标题\n正文") == "标题\n正文"
    assert combine_title_body("", "仅正文") == "仅正文"


def test_metadata_tags_and_format():
    meta = NotificationMeta(template="BigPictureStyle", category="promo", channel_id="marketing_push")
    assert metadata_tags(meta) == ["[大图通知]", "[推广分类]", "[推广渠道]"]
    assert format_notification_input("双11", "全场1折", meta) == "[大图通知][推广分类][推广渠道] 双11\n全场1折"
    assert format_notification_input("妈妈", "回家吃饭", None) == "妈妈\n回家吃饭"


def test_synthetic_dataset_balanced_and_diverse():
    samples = generate_synthetic_notifications(seed=42, scale=0.2)
    assert len(samples) > 1000
    spam = sum(1 for s in samples if s.label == 1)
    ham = len(samples) - spam
    assert 0.35 <= spam / len(samples) <= 0.65
    assert ham > 400
