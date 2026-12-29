"""生成高质量、多样化的现代中英文 App 通知训练与评估数据集。

重点覆盖两类真实痛点：
1. 现代手机端高频骚扰/营销推送（电商大促、降价催单、优惠券过期、直播开播、资讯热搜震惊体、
   签到领金币/裂变拉新、会员续费/借贷/保险推销、外卖/咖啡/出行营销、英文 App 促销等）。
2. 强干扰正常通知（Hard Negatives）：含「红包/优惠/订单/到账/余额/直播/会员/积分」等敏感词的
   真实聊天、快递取件、外卖配送、打车到达、航班铁路、银行收支、支付账单、安全登录、日程工作、
   智能家居、系统预警与英文正常通知，防止模型误杀。
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from input_format import NotificationMeta, format_notification_input


@dataclass(frozen=True)
class SynthSample:
    text: str
    label: int  # 1 = spam/promo, 0 = ham/normal
    category: str
    meta: NotificationMeta | None = None

    def formatted(self, with_meta: bool = True) -> str:
        return format_notification_input(raw_text=self.text, meta=self.meta if with_meta else None)


# --- 词槽库 ---
ECOM_APPS = [
    "淘宝", "京东", "拼多多", "抖音商城", "唯品会", "得物", "小红书商城",
    "天猫超市", "盒马", "苏宁易购", "京东到家", "山姆会员商店", "网易严选",
    "小米有品", "考拉海购", "亚马逊购物",
]
DELIVERY_APPS = ["美团", "饿了么", "美团外卖", "瑞幸咖啡", "库迪咖啡", "肯德基", "麦当劳", "霸王茶姬", "星巴克", "大众点评"]
TRAVEL_APPS = ["携程旅行", "飞猪旅行", "去哪儿旅行", "同程旅行", "滴滴出行", "高德打车", "哈啰出行", "美团打车"]
LIVE_APPS = ["抖音", "快手", "哔哩哔哩", "小红书", "淘宝直播", "虎牙直播", "斗鱼直播", "微信视频号", "微博直播"]
NEWS_APPS = ["今日头条", "百度", "微博", "知乎", "UC浏览器", "QQ浏览器", "网易新闻", "腾讯新闻", "新浪新闻", "澎湃新闻", "一点资讯"]
FINANCE_APPS = ["度小满", "借呗", "微粒贷", "360借条", "安逸花", "美团借钱", "京东金条", "分期乐", "平安普惠", "招联金融"]
VIDEO_MUSIC_APPS = ["爱奇艺", "腾讯视频", "优酷", "芒果TV", "哔哩哔哩", "网易云音乐", "QQ音乐", "酷狗音乐", "喜马拉雅", "百度网盘", "夸克网盘"]
GAME_APPS = ["王者荣耀", "和平精英", "原神", "崩坏：星穹铁道", "金铲铲之战", "英雄联盟手游", "蛋仔派对", "逆水寒", "梦幻西游"]

FESTIVALS = [
    "双11", "618", "年货节", "女神节", "开学季", "暑期大促", "周年庆", "超级品牌日",
    "品类狂欢日", "百亿补贴专场", "周末闪购", "限时秒杀", "换季清仓", "会员日", "疯狂星期四",
    "五一大促", "中秋礼遇", "国庆狂欢", "黑五特卖", "早春焕新", "感恩回馈",
]
PRODUCTS = [
    "蓝牙耳机", "智能手表", "降噪耳机", "机械键盘", "轻薄笔记本", "运动跑鞋", "羽绒服",
    "防晒霜", "精华液", "电动牙刷", "扫地机器人", "空气炸锅", "行李箱", "猫粮", "纸巾整箱",
    "洗衣液", "牛奶礼盒", "坚果大礼包", "咖啡豆", "显示器", "充电宝", "手机壳", "冲锋衣",
]
ANCHORS = [
    "李佳琦", "小杨哥", "董宇辉", "交个朋友", "穿搭博主小美", "数码君老张", "美食探店阿飞",
    "大牌官方旗舰店", "护肤达人CC", "科技评测室", "宠粉小丸子", "户外探险阿杰", "游戏解说大仙",
    "深夜电台小鱼", "健身教练Leo", "财经观察员",
]
PROMO_EMOJIS = ["🔥", "🎉", "💰", "🎁", "⚡", "💥", "🧧", "👇", "🚀", "✨", "⏰", "🛍️", ""]

PEOPLE = [
    "妈妈", "爸爸", "老婆", "老公", "张三", "李四", "王明", "陈静", "林浩", "周婷",
    "赵总", "刘经理", "班长", "室友小陈", "学姐", "房东", "快递员王师傅", "物业管家",
    "Alex", "Sarah", "David", "产品-小周", "后端-阿强", "设计-小美", "测试-老李",
]
GROUPS = [
    "相亲相爱一家人", "研发一组", "项目冲刺群", "周末羽毛球", "小区业主群",
    "大学宿舍群", "毕业论文交流", "产品需求评审群", "运维告警群", "读书会",
]
COURIERS = ["顺丰速运", "中通快递", "圆通速递", "韵达快递", "申通快递", "京东物流", "邮政EMS", "极兔速递", "菜鸟驿站", "丰巢快递柜"]
BANKS = ["招商银行", "中国工商银行", "中国建设银行", "中国农业银行", "中国银行", "交通银行", "中信银行", "浦发银行", "民生银行", "兴业银行"]


def _promo_meta(rng: random.Random) -> NotificationMeta:
    choice = rng.random()
    if choice < 0.30:
        return NotificationMeta(template="BigPictureStyle", category="promo", channel_id="marketing_push")
    if choice < 0.55:
        return NotificationMeta(template="BigTextStyle", category="promo", channel_id="promo_activity")
    if choice < 0.75:
        return NotificationMeta(template="BigPictureStyle", category="recommendation", channel_id="recommend_feed")
    if choice < 0.90:
        return NotificationMeta(template="", category="", channel_id="push_operate")
    return NotificationMeta(template="", category="promo", channel_id="")


def _ham_chat_meta(rng: random.Random) -> NotificationMeta:
    choice = rng.random()
    if choice < 0.55:
        return NotificationMeta(template="MessagingStyle", category="msg", channel_id="chat_message", has_messages=True)
    if choice < 0.85:
        return NotificationMeta(template="", category="msg", channel_id="im_direct", has_messages=False)
    return NotificationMeta(template="", category="social", channel_id="message_notify")


def _ham_service_meta(rng: random.Random) -> NotificationMeta:
    choice = rng.random()
    if choice < 0.45:
        return NotificationMeta(template="BigTextStyle", category="status", channel_id="order_logistics")
    if choice < 0.75:
        return NotificationMeta(template="", category="event", channel_id="service_reminder")
    return NotificationMeta(template="", category="transport", channel_id="pay_bill_notice")


def _gen_spam_ecommerce(rng: random.Random, n: int) -> list[SynthSample]:
    out: list[SynthSample] = []
    templates = [
        lambda: f"{e}【{app}】{fest}狂欢开启！全场低至{disc}折，满{m1}减{m2}，点击立即抢购",
        lambda: f"{app}{fest}专场\n您有{c}元无门槛神券待领取，今晚24点失效，手慢无！",
        lambda: f"{e}降价提醒：{prod}直降{d}元！\n你收藏的宝贝已开启限时秒杀，到手仅需{p}元",
        lambda: f"购物车提醒{e}\n您加入购物车的{prod}库存告急，叠加满{m1}减{m2}立省{d}元，速抢！",
        lambda: f"{app}百亿补贴\n大牌{prod}补贴后仅{p}元！限量{q}件，先到先得",
        lambda: f"您的{c}元专属红包已到账{e}\n仅限今日有效，下单立减，点击马上使用>>",
        lambda: f"{e}最后{h}小时！{app}{fest}尾款/预售抄底价，错过再等一年",
        lambda: f"为您精选好物\n最近浏览的{prod}降价啦！专属福利价{p}元，领券更划算",
        lambda: f"{app}超级品类日\n爆款{prod}买一送一，跨店每满{m1}减{m2}上不封顶！",
        lambda: f"{e}恭喜获得{c}元大额优惠券\n{app}老客专享补贴，全场通用，戳此一键领取",
        lambda: f"大牌清仓骨折价！\n{prod}原价{p2}现价仅{p}元，包邮送到家，数量有限",
        lambda: f"【限时福利】{app}会员专享{disc}折券即将过期，立即下单别浪费！",
        lambda: f"你关注的店铺上新啦{e}\n新客立减{d}元，前{q}名下单再送精美礼品",
        lambda: f"{e}限时特惠！{fest}全场{disc}折起",
        lambda: f"{app}新品首发！立享早鸟价，点击立抢{c}元券",
        lambda: f"回复TD退订：【{app}】{fest}全场满{m1}减{m2}，点击领取{c}元红包",
        lambda: f"{e}专属福利待查收！{c}元无门槛立减券已放进卡包",
    ]
    for _ in range(n):
        app = rng.choice(ECOM_APPS)
        fest = rng.choice(FESTIVALS)
        prod = rng.choice(PRODUCTS)
        e = rng.choice(PROMO_EMOJIS)
        disc = rng.choice(["1", "2", "3", "4.5", "5", "6.8", "7"])
        m1 = rng.choice([99, 199, 200, 299, 300, 500, 1000])
        m2 = rng.choice([20, 30, 50, 60, 100, 150])
        c = rng.choice([10, 15, 20, 30, 50, 88, 100, 188, 200, 500, 888])
        d = rng.choice([15, 30, 50, 80, 120, 200, 350])
        p = rng.choice([9.9, 19.9, 29.9, 49, 79, 99, 149, 199, 299, 599])
        p2 = int(p * rng.uniform(1.6, 3.0))
        q = rng.choice([50, 100, 200, 500, 1000])
        h = rng.choice([1, 2, 3, 4, 6, 12])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=1, category="spam_ecommerce", meta=_promo_meta(rng)))
    return out


def _gen_spam_live(rng: random.Random, n: int) -> list[SynthSample]:
    out: list[SynthSample] = []
    templates = [
        lambda: f"{anchor}正在直播{e}\n{app}直播间正在抽奖送福利，点击立即围观！",
        lambda: f"开播提醒：{anchor}上线啦！\n今晚{prod}专场低至{disc}折，进直播间领福袋红包",
        lambda: f"{e}你关注的主播{anchor}开播了\n正在发放{c}元大额优惠券，快来抢占前排>>",
        lambda: f"{app}热门直播推荐\n万人在线抢购{prod}！直播间专属补贴价仅{p}元",
        lambda: f"{anchor}喊你进直播间啦{e}\n每10分钟抽一次免单大奖，手慢无！",
        lambda: f"精彩直播不容错过\n「{anchor}」正在直播带货，爆款好物限时秒杀中",
        lambda: f"【直播预告】今晚{h}点，{anchor}携百款大牌福利空降{app}直播间，预约抽大奖",
        lambda: f"好友正在看{anchor}的直播\n点击加入一起互动，新观众领专属见面礼{e}",
    ]
    for _ in range(n):
        app = rng.choice(LIVE_APPS)
        anchor = rng.choice(ANCHORS)
        prod = rng.choice(PRODUCTS)
        e = rng.choice(PROMO_EMOJIS)
        disc = rng.choice(["1", "2", "3", "5"])
        c = rng.choice([10, 20, 50, 100, 200])
        p = rng.choice([9.9, 19.9, 39.9, 69, 99, 199])
        h = rng.choice([7, 8, 9, 20, 21])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=1, category="spam_live", meta=_promo_meta(rng)))
    return out


def _gen_spam_news_feed(rng: random.Random, n: int) -> list[SynthSample]:
    topics = [
        "某顶流明星深夜被拍恋情疑似曝光", "打工人千万别再这样喝水了，医生紧急提醒",
        "40岁以后记住这3件事，越早知道越好", "没想到！这几种常见食物竟然暗藏隐患",
        "太离谱了！男子花30万买车结果发现真相", "全网刷屏！网友看完直接破防了",
        "刚刚官宣！这件事影响每个人钱包", "2026最新政策出炉？真相让人大跌眼镜",
        "为什么越来越多年轻人不愿意做这件事", "女子坚持早睡一个月，身体变化惊呆所有人",
        "冲上热搜第一！当事人最新回应来了", "深度解析：未来五年最赚钱的三个方向",
        "这波操作绝了！评论区直接吵翻了", "剧荒必看！豆瓣9.2分神剧今晚更新",
        "揭秘：月薪过万的人都在偷偷学这个技能", "惊呆！AI居然已经发展到这个程度了",
    ]
    templates = [
        lambda: f"{e}【热搜爆了】{topic}\n点击查看详情，全网{v}万人正在热议>>",
        lambda: f"{app}为你推荐\n{topic}，看完真的长见识了！",
        lambda: f"突发！{topic}\n速看现场画面与最新进展",
        lambda: f"猜你喜欢{e}\n你关注的领域有{k}条热门视频更新，点击立即观看",
        lambda: f"{app}精选早报\n{topic}；还有更多精彩内容等你刷",
        lambda: f"🔥全网热议：{topic}\n戳这里参与话题讨论，看看网友怎么说",
        lambda: f"你在追的精彩内容更新啦\n《{novel}》最新章节已上线，点击免费畅读",
        lambda: f"{app}重磅推送\n震惊！{topic}，赶紧转给身边人看看！",
    ]
    novels = ["都市战神归来", "重生之商业帝国", "豪门甜宠日常", "凡人修仙秘录", "星际机甲纪元", "悬疑档案实录"]
    out: list[SynthSample] = []
    for _ in range(n):
        app = rng.choice(NEWS_APPS + LIVE_APPS)
        topic = rng.choice(topics)
        novel = rng.choice(novels)
        e = rng.choice(PROMO_EMOJIS)
        v = rng.choice([12, 38, 86, 120, 350, 890])
        k = rng.choice([3, 5, 8, 12, 20])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=1, category="spam_news", meta=_promo_meta(rng)))
    return out


def _gen_spam_checkin_recall(rng: random.Random, n: int) -> list[SynthSample]:
    apps = ECOM_APPS + LIVE_APPS + NEWS_APPS + GAME_APPS
    templates = [
        lambda: f"{e}今日签到提醒\n连续签到第{d}天可领{c}金币，今日未签马上断签！",
        lambda: f"{app}天天领现金\n您的微信零钱还差0.0{cent}元即可提现{cash}元，快来加速！",
        lambda: f"邀请好友赚大钱{e}\n每邀请1位新用户立得{cash}元现金，可随时提现到微信",
        lambda: f"好久不见！{app}送你一份专属回归大礼包\n登录即领{c}元红包+限定好礼，仅限今天",
        lambda: f"您的小树/小鸡饿啦{e}\n快回{app}领免费饲料和化肥，马上就能兑换实物水果！",
        lambda: f"今日步数可兑换现金啦！\n您今天走了{steps}步，点击一键领取{c}金币红包",
        lambda: f"砍一刀免费拿{prod}！\n已有{k}位好友帮你助力，再邀1人马上免费包邮带走",
        lambda: f"【{game}】新赛季福利来袭！\n限定皮肤限时{disc}折上线，登录即送十连抽与回归礼包",
        lambda: f"你的{c}积分月底即将清零{e}\n快来{app}积分商城免费兑换好物或抵扣现金",
        lambda: f"拆开今日幸运盲盒{e}\n恭喜抽中超级惊喜奖励，点击立即领取>>",
    ]
    out: list[SynthSample] = []
    for _ in range(n):
        app = rng.choice(apps)
        game = rng.choice(GAME_APPS)
        prod = rng.choice(PRODUCTS)
        e = rng.choice(PROMO_EMOJIS)
        d = rng.choice([2, 3, 5, 7, 14])
        c = rng.choice([50, 100, 300, 500, 888, 1000, 2000, 5000])
        cent = rng.choice([1, 2, 3, 5, 8])
        cash = rng.choice([10, 20, 50, 88, 100, 200])
        steps = rng.choice([2500, 4800, 6200, 8800, 10500])
        k = rng.choice([3, 5, 8, 12])
        disc = rng.choice(["5", "6", "7", "8"])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=1, category="spam_checkin", meta=_promo_meta(rng)))
    return out


def _gen_spam_vip_finance(rng: random.Random, n: int) -> list[SynthSample]:
    templates = [
        lambda: f"{e}{vm} VIP 限时特惠\n年卡低至{disc}折！首月仅需{p}元，立即开通享免广告特权",
        lambda: f"您的{vm}会员专属续费福利\n连续包月立减{d}元，再加赠{m}个月，活动即将结束",
        lambda: f"{fin}额度通知\n恭喜！您的最高可借额度已提升至{amt}元，日利率低至0.0{r}%，随时可借",
        lambda: f"低息贷款，无抵押当天放款\n凭信用最高可借{amt}元，最快3分钟到账，点击测额度",
        lambda: f"首月仅需{p}元享百万医疗险！\n大病住院全报销，限时投保再送健康体检套餐",
        lambda: f"【理财优选】近期稳健理财年化收益高达{y}%，{p}元起购，点击查看产品详情",
        lambda: f"流量告急？限时特惠流量包上线！\n{p}元享{gb}GB全国通用流量，叠加赠送{vm}月卡",
        lambda: f"升级超级会员，享极速下载与超大空间\n限时买一年送半年，每天不到几毛钱！",
        lambda: f"恭喜您被抽中为幸运用户！\n加微信领新款旗舰手机/现金大奖，名额仅剩最后{k}个",
        lambda: f"兼职日结300-800元，在家一部手机即可操作，无需经验，详询客服",
        lambda: f"信用卡账单分期限时手续费{disc}折！一键办理缓解还款压力，立即体验",
    ]
    out: list[SynthSample] = []
    for _ in range(n):
        vm = rng.choice(VIDEO_MUSIC_APPS)
        fin = rng.choice(FINANCE_APPS)
        e = rng.choice(PROMO_EMOJIS)
        disc = rng.choice(["3", "4", "5", "6"])
        p = rng.choice([1, 4.9, 6, 9.9, 12, 15, 19.9, 29])
        d = rng.choice([10, 15, 20, 30, 50])
        m = rng.choice([1, 2, 3])
        amt = rng.choice(["50,000", "100,000", "200,000", "300,000", "80,000"])
        r = rng.choice([2, 3, 4])
        y = rng.choice(["3.8", "4.2", "4.6", "5.1"])
        gb = rng.choice([10, 20, 30, 50, 100])
        k = rng.choice([3, 5, 8, 10])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=1, category="spam_vip_finance", meta=_promo_meta(rng)))
    return out


def _gen_spam_local_travel(rng: random.Random, n: int) -> list[SynthSample]:
    templates = [
        lambda: f"{e}午饭/晚饭吃什么？{dlv}送你{c}元外卖神券！\n满{m1}减{m2}，点击马上点餐",
        lambda: f"{dlv}周四狂欢{e}\n爆款套餐低至{p}元，买一送一限时抢购，门店通用！",
        lambda: f"9.9元喝大牌咖啡！\n{dlv}专属饮品券已发放到您的账户，快来下单提神吧",
        lambda: f"{trv}出行大促\n特价机票低至{disc}折，酒店连住立减{c}元，周末说走就走！",
        lambda: f"您的{c}元打车立减券已到账\n上下班通勤用{trv}更省钱，3天内有效，立即领券",
        lambda: f"周边游特惠推荐{e}\n热门景点门票买一送一，亲子度假酒店仅需{p2}元起！",
        lambda: f"夜宵红包来啦！{dlv}满{m1}减{m2}宵夜神券限量抢，烧烤炸鸡奶茶全都有",
    ]
    out: list[SynthSample] = []
    for _ in range(n):
        dlv = rng.choice(DELIVERY_APPS)
        trv = rng.choice(TRAVEL_APPS)
        e = rng.choice(PROMO_EMOJIS)
        c = rng.choice([8, 10, 15, 18, 20, 30, 50, 100])
        m1 = rng.choice([20, 25, 30, 39, 50])
        m2 = rng.choice([8, 10, 12, 15, 18, 20])
        p = rng.choice([9.9, 14.9, 19.9, 29.9, 39.9])
        p2 = rng.choice([199, 299, 399, 499])
        disc = rng.choice(["1.5", "2", "3", "4"])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=1, category="spam_local_travel", meta=_promo_meta(rng)))
    return out


def _gen_spam_english(rng: random.Random, n: int) -> list[SynthSample]:
    brands = ["Amazon", "Temu", "SHEIN", "Shopee", "AliExpress", "Uber Eats", "DoorDash", "Spotify", "Netflix", "TikTok", "Booking.com"]
    templates = [
        lambda: f"{e}Flash Sale on {b}! Up to {pct}% OFF everything today only. Shop now!",
        lambda: f"Your ${c} coupon is expiring tonight! Claim your exclusive discount on {b} before midnight.",
        lambda: f"Don't miss out! Price drop alert on items in your cart. Save ${c} right now!",
        lambda: f"We miss you! Come back to {b} and unlock {pct}% off your next order.",
        lambda: f"{e}Going LIVE now! Watch exclusive product drops and win free giveaways!",
        lambda: f"Upgrade to Premium for just $0.99/month! Limited time offer ends in {h} hours.",
        lambda: f"Trending stories for you: You won't believe what happened next! Tap to read.",
        lambda: f"Free spins & daily bonus waiting! Claim your {pts} reward points before they expire!",
        lambda: f"Congratulations! You've been selected for a ${c} gift card. Tap here to claim!",
        lambda: f"Craving dinner? Get ${c} off your {b} delivery order with code SAVE{c}!",
    ]
    out: list[SynthSample] = []
    for _ in range(n):
        b = rng.choice(brands)
        e = rng.choice(PROMO_EMOJIS)
        pct = rng.choice([30, 40, 50, 60, 70, 80])
        c = rng.choice([5, 10, 15, 20, 25, 50, 100])
        h = rng.choice([2, 4, 6, 12, 24])
        pts = rng.choice([500, 1000, 2000, 5000])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=1, category="spam_english", meta=_promo_meta(rng)))
    return out


# --- Normal / Ham + Hard Negatives ---

def _gen_ham_chat(rng: random.Random, n: int) -> list[SynthSample]:
    casual_msgs = [
        "晚上回家吃饭吗？我买了排骨",
        "明天上午10点会议室开会，记得带电脑",
        "文件发你邮箱了，有空帮忙审一下",
        "到家了吗？到了发个消息说一声",
        "周末一起去打羽毛球不？我订好场地了",
        "帮我在楼下带杯冰美式，谢谢！",
        "刚才那个 bug 定位到了，是空指针导致的",
        "收到，我现在马上处理",
        "你在哪呢？我已经到地铁口了",
        "今天加班吗？要不一起吃个晚饭",
        "照片发群里了，你自己保存一下",
        "这个需求下周二上线，来得及吗",
        "刚下飞机，正在等行李",
        "好的没问题，明天见",
        "你发我的链接打不开，能重发一下吗",
        "刚才电话没接到，有什么事呀？",
        "下班顺路买袋牛奶回来",
        "老师通知明天要带体检表",
        "代码已经合进 main 了，可以拉一下",
        "周末天气不错，要不要去公园逛逛",
        # Hard negatives containing promo-like words in genuine human chat!
        "[微信红包] 恭喜发财，大吉大利",
        "发了一个红包，快拆开看看",
        "我给你转了200块钱，记得收一下",
        "刚才看了一下那个优惠券好像用不了，还是直接买吧",
        "这个快递你帮我拿一下，取件码是 4-2-3018",
        "你买的那个耳机到了，我放你桌上了",
        "今晚8点有球赛直播，一起看吗",
        "我们那个会员到期了，下个月还要续费吗",
        "我在超市买东西，你需要带点什么吗",
        "刚才点了外卖，大概半小时送到",
        "发票我已经开好了，发你微信了",
        "这次活动策划案你先看看第二页",
        "群里发了新的通知，大家记得填一下表单",
        "你的密码我没改，应该是大小写输错了",
        "会议改到下午三点，地点不变",
        "妈妈说周末回家吃饭",
        "快递我已经放到门口鞋柜上了",
        "明早八点半出发，别睡过头了",
        "好的，一会儿楼下见",
        "刚才发的报告我又改了两处错别字",
    ]
    out: list[SynthSample] = []
    for _ in range(n):
        msg = rng.choice(casual_msgs)
        if rng.random() < 0.55:
            sender = rng.choice(PEOPLE)
            text = f"{sender}\n{msg}" if rng.random() < 0.7 else f"{sender}: {msg}"
        else:
            grp = rng.choice(GROUPS)
            sender = rng.choice(PEOPLE)
            cnt = rng.choice([2, 3, 5, 8, 12])
            if rng.random() < 0.35:
                text = f"{grp}\n[有人@我] {sender}: {msg}"
            else:
                text = f"{grp} ({cnt}条新消息)\n{sender}: {msg}"
        out.append(SynthSample(text=text, label=0, category="ham_chat", meta=_ham_chat_meta(rng)))
    return out


def _gen_ham_logistics_fulfillment(rng: random.Random, n: int) -> list[SynthSample]:
    templates = [
        lambda: f"{courier}\n您的快件已到达{station}，请凭取件码 {a}-{b}-{code} 及时领取",
        lambda: f"{courier}派送通知\n您的包裹正在由快递员{driver}派送中，联系电话138****{tail}",
        lambda: f"{app}物流更新\n您购买的{prod}已发货，运单号 SF{track}，点击查看物流轨迹",
        lambda: f"{app}订单通知\n您的包裹已签收，签收人：本人/丰巢快递柜。如有疑问请联系客服",
        lambda: f"{app}退款通知\n您申请的订单退款 ¥{amt} 已原路退回，请注意查收",
        lambda: f"美团外卖\n骑手已取餐，距离您{dist}米，预计{t1}:{t2}送达",
        lambda: f"饿了么订单动态\n商家已接单，正在为您用心备餐，预计{mins}分钟后送达",
        lambda: f"外卖已送达\n骑手已将您的餐品放置于门口/外卖柜，请及时取餐，祝用餐愉快",
        lambda: f"滴滴出行\n{plate} 白色轩逸已到达上车点，请尽快前往乘车",
        lambda: f"高德打车\n已为您匹配司机，车辆距您{dist}米，预计{mins}分钟后到达",
        lambda: f"铁路12306\n您购买的G{train}次列车将于{mins}分钟后开始检票，检票口{gate}，{seat}",
        lambda: f"航旅纵横\n您乘坐的CA{flight}航班登机口变更为{gate}，预计{t1}:{t2}开始登机",
        lambda: f"顺丰同城\n您的同城急送物件已由骑士取件，正在配送途中",
        lambda: f"菜鸟\n您有{cnt}个包裹待取，取件码 {a}-{b}-{code}，营业时间至21:30",
        lambda: f"瑞幸咖啡取餐通知\n您的取餐码为 A{code3}，饮品已制作完成，请前往吧台自提",
    ]
    stations = ["小区东门菜鸟驿站", "南门丰巢快递柜", "妈妈驿站", "写字楼一层快递代收点", "兔喜生活超市"]
    plates = ["京A·82910", "沪B·D6182", "粤B·3928A", "浙A·7712K", "川A·5120M", "苏E·9041P"]
    seats = ["05车12F号", "03车08A号", "11车04C号", "07车15D号"]
    gates = ["A12", "B08", "C14", "16B", "3A"]
    out: list[SynthSample] = []
    for _ in range(n):
        courier = rng.choice(COURIERS)
        app = rng.choice(["淘宝", "京东", "拼多多", "得物", "盒马", "山姆会员商店"])
        station = rng.choice(stations)
        driver = rng.choice(["王师傅", "李师傅", "张师傅", "赵师傅"])
        prod = rng.choice(PRODUCTS)
        plate = rng.choice(plates)
        seat = rng.choice(seats)
        gate = rng.choice(gates)
        a, b = rng.randint(1, 9), rng.randint(1, 9)
        code = rng.randint(1000, 9999)
        code3 = rng.randint(100, 999)
        tail = rng.randint(1000, 9999)
        track = rng.randint(1000000000, 9999999999)
        amt = f"{rng.uniform(12, 480):.2f}"
        dist = rng.choice([150, 300, 500, 800, 1200])
        t1 = rng.randint(8, 21)
        t2 = f"{rng.randint(0, 59):02d}"
        mins = rng.choice([3, 5, 8, 12, 15, 25, 30])
        train = rng.randint(101, 2999)
        flight = rng.randint(1100, 9899)
        cnt = rng.choice([1, 2, 3])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=0, category="ham_logistics", meta=_ham_service_meta(rng)))
    return out


def _gen_ham_finance_security(rng: random.Random, n: int) -> list[SynthSample]:
    merchants = ["全家便利店", "盒马鲜生", "地铁出行", "中国石化", "国家电网", "物业管理处", "美团餐饮", "苹果商店", "山姆超市"]
    devices = ["Windows PC", "MacBook Pro", "iPad", "小米手机", "Chrome 浏览器", "上海"]
    templates = [
        lambda: f"微信支付\n微信支付收款 ¥{amt}，来自{person}",
        lambda: f"微信支付\n付款成功：向{merch}支付 ¥{amt}，支付方式：零钱通",
        lambda: f"支付宝\n您向{merch}付款 ¥{amt}，当前余额可在账单查看",
        lambda: f"支付宝\n您的余额宝昨日收益 ¥{small} 已到账",
        lambda: f"支付宝账单提醒\n花呗本月账单已出，应还金额 ¥{bill}，最后还款日为本月10日",
        lambda: f"{bank}\n您尾号{tail}储蓄卡支出人民币{amt}元（{merch}），交易后余额{bal}元",
        lambda: f"{bank}\n您尾号{tail}储蓄卡收入人民币{salary}元（工资/转账），当前余额{bal}元",
        lambda: f"{bank}信用卡\n您尾号{tail}信用卡本期账单应还{bill}元，还款日25日，请按时还款",
        lambda: f"扣款成功通知\n您已自动续费 iCloud+ 50GB 存储空间 ¥6.00",
        lambda: f"账户安全提醒\n您的账号于 {t1}:{t2} 在新设备（{dev}）登录，如非本人操作请立即修改密码",
        lambda: f"【{app}】您的验证码是 {otp}，5分钟内有效，请勿向他人泄露。",
        lambda: f"登录校验码：{otp}（用于身份验证，10分钟内有效，切勿转发他人）",
        lambda: f"水电燃气缴费成功\n您本月电费 ¥{amt} 已缴清，户号 ****{tail}",
        lambda: f"话费余额提醒\n您当前手机话费余额为 {amt} 元，剩余通用流量 {gb}GB",
    ]
    out: list[SynthSample] = []
    for _ in range(n):
        bank = rng.choice(BANKS)
        merch = rng.choice(merchants)
        person = rng.choice(PEOPLE)
        dev = rng.choice(devices)
        app = rng.choice(["支付宝", "微信", "招商银行", "中国移动", "京东", "美团", "GitHub", "Steam"])
        amt = f"{rng.uniform(3.5, 980):.2f}"
        small = f"{rng.uniform(0.15, 18.5):.2f}"
        bill = f"{rng.uniform(300, 6500):.2f}"
        salary = f"{rng.uniform(6000, 28000):.2f}"
        bal = f"{rng.uniform(1200, 85000):.2f}"
        tail = rng.randint(1000, 9999)
        otp = rng.randint(100000, 999999)
        t1, t2 = rng.randint(0, 23), f"{rng.randint(0, 59):02d}"
        gb = rng.choice([2.4, 5.8, 12.1, 24.5])
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=0, category="ham_finance_security", meta=_ham_service_meta(rng)))
    return out


def _gen_ham_work_system_home(rng: random.Random, n: int) -> list[SynthSample]:
    meetings = ["产品周会", "技术方案评审", "需求对齐会", "迭代复盘", "1-on-1沟通", "项目进度同步", "客户答疑会"]
    rooms = ["3楼会议室A", "5楼大会议室", "线上腾讯会议", "飞书会议", "B座204室"]
    templates = [
        lambda: f"日历提醒\n{mins}分钟后开始：{meet}（{room}）",
        lambda: f"飞书\n{person} 给你分配了一条待办任务：完成本周接口联调文档",
        lambda: f"钉钉审批\n你有一条来自{person}的请假/报销申请待审批，请及时处理",
        lambda: f"企业微信\n{person}在文档《Q3排期计划》中提到了你",
        lambda: f"邮件提醒\n来自 {person}：Re: 下周项目发布清单与测试报告",
        lambda: f"GitHub\n[Notice] PR #{pr} merged into main by {person}",
        lambda: f"米家\n智能门锁：{person}的指纹已开锁（{t1}:{t2}）",
        lambda: f"米家\n洗衣机已完成标准洗涤，请及时晾晒衣物",
        lambda: f"米家\n扫地机器人已完成全屋清扫，已返回基站充电",
        lambda: f"天气预警\n市气象台发布{weather}蓝色预警信号，请注意出行安全",
        lambda: f"健康提醒\n您已久坐1小时，起来活动一下并喝杯水吧",
        lambda: f"备份完成\n照片与通讯录已成功备份至云端（本次新增 {cnt} 项）",
        lambda: f"文件下载完成\nreport_2026_final.pdf（{mb} MB）已保存到 Download 目录",
        lambda: f"系统更新\n新版本系统安全补丁已下载完成，点击立即重启安装",
        lambda: f"电池提醒\n电量低于15%，已为您准备开启省电模式",
        lambda: f"医院挂号提醒\n您预约的明日上午{t1}:{t2}皮肤科门诊，请携带医保卡提前30分钟签到",
    ]
    weathers = ["暴雨", "大风", "寒潮", "雷电", "高温", "大雾"]
    out: list[SynthSample] = []
    for _ in range(n):
        meet = rng.choice(meetings)
        room = rng.choice(rooms)
        person = rng.choice(PEOPLE)
        weather = rng.choice(weathers)
        mins = rng.choice([5, 10, 15, 30])
        pr = rng.randint(12, 450)
        t1, t2 = rng.randint(7, 22), f"{rng.randint(0, 59):02d}"
        cnt = rng.randint(3, 180)
        mb = f"{rng.uniform(1.2, 85.4):.1f}"
        text = rng.choice(templates)()
        out.append(SynthSample(text=text, label=0, category="ham_work_system", meta=_ham_service_meta(rng)))
    return out


def _gen_ham_english(rng: random.Random, n: int) -> list[SynthSample]:
    templates = [
        lambda: f"{person}\nHey, are we still on for lunch at {t1}:{t2}?",
        lambda: f"Slack\n#{chan}: {person} mentioned you in thread about deployment fix",
        lambda: f"Calendar\nTeam standup starts in {mins} minutes (Zoom link inside)",
        lambda: f"Amazon\nYour package has been delivered to the front porch.",
        lambda: f"UPS\nYour shipment is out for delivery today between 1:00 PM and 4:00 PM.",
        lambda: f"Uber\nYour driver is arriving now in a silver Toyota Camry.",
        lambda: f"Bank Alert\nA purchase of ${amt} was authorized at Trader Joe's.",
        lambda: f"Security Alert\nNew sign-in to your account from MacBook Pro in San Francisco.",
        lambda: f"Flight Update\nFlight AA{fl} is now boarding at Gate C{gate}.",
        lambda: f"GitHub\nCI build passed on branch main (commit #{pr}).",
        lambda: f"Your verification code is {otp}. Do not share it with anyone.",
        lambda: f"Gmail\n{person}: Attached is the invoice and meeting summary from today.",
    ]
    chans = ["engineering", "general", "incidents", "design", "releases"]
    out: list[SynthSample] = []
    for _ in range(n):
        person = rng.choice(["Alex", "Sarah", "David", "Mom", "Emily", "John", "Chris"])
        chan = rng.choice(chans)
        t1, t2 = rng.randint(9, 19), rng.choice(["00", "15", "30", "45"])
        mins = rng.choice([5, 10, 15])
        amt = f"{rng.uniform(5, 220):.2f}"
        fl = rng.randint(100, 999)
        gate = rng.randint(1, 42)
        pr = rng.randint(10, 999)
        otp = rng.randint(100000, 999999)
        text = rng.choice(templates)()
        meta = _ham_chat_meta(rng) if rng.random() < 0.35 else _ham_service_meta(rng)
        out.append(SynthSample(text=text, label=0, category="ham_english", meta=meta))
    return out


def generate_synthetic_notifications(seed: int = 42, scale: float = 1.0) -> list[SynthSample]:
    """生成均衡的现代中英文 App 通知数据集（约 14,000 条 × scale，去重）。"""
    rng = random.Random(seed)
    raw: list[SynthSample] = []
    # 正样本（骚扰/促销/推广）：~7000 * scale
    raw += _gen_spam_ecommerce(rng, int(1900 * scale))
    raw += _gen_spam_live(rng, int(1100 * scale))
    raw += _gen_spam_news_feed(rng, int(1100 * scale))
    raw += _gen_spam_checkin_recall(rng, int(1100 * scale))
    raw += _gen_spam_vip_finance(rng, int(1000 * scale))
    raw += _gen_spam_local_travel(rng, int(700 * scale))
    raw += _gen_spam_english(rng, int(500 * scale))

    # 负样本（正常 + Hard Negatives）：~7000 * scale
    raw += _gen_ham_chat(rng, int(2100 * scale))
    raw += _gen_ham_logistics_fulfillment(rng, int(1800 * scale))
    raw += _gen_ham_finance_security(rng, int(1600 * scale))
    raw += _gen_ham_work_system_home(rng, int(1400 * scale))
    raw += _gen_ham_english(rng, int(500 * scale))

    # 按原文去重并打乱
    seen: set[str] = set()
    deduped: list[SynthSample] = []
    rng.shuffle(raw)
    for item in raw:
        if item.text in seen:
            continue
        seen.add(item.text)
        deduped.append(item)
    return deduped


if __name__ == "__main__":
    samples = generate_synthetic_notifications()
    spam = sum(1 for s in samples if s.label == 1)
    ham = len(samples) - spam
    print(f"generated unique={len(samples)} spam={spam} ham={ham}")
    from collections import Counter
    print(Counter(s.category for s in samples))
