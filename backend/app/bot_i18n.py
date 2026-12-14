"""Localization helpers for English, Khmer, and National Chinese (Simplified) in the Telegram bot."""

LANGUAGES = (
    ("en", "🇬🇧 English"),
    ("km", "🇰🇭 ភាសាខ្មែរ"),
    ("zh", "🇨🇳 中文"),
)
LANGUAGE_CODES = {code for code, _ in LANGUAGES}

MESSAGES = {
    "en": {
        "choose_language": "Choose your language:",
        "language_updated": "Language set to English.",
        "welcome_signed_in": (
            "Welcome to Smart Bookmark!\n\nSend or forward any link to me. "
            "I’ll ask you to approve topics for Facebook, TikTok and Instagram videos. "
            "For other links, I’ll file clear matches automatically."
        ),
        "welcome_signed_out": "Welcome to Smart Bookmark!\n\n",
        "signed_out_notice": "You’re signed out. Sign in to view or save bookmarks.",
        "logged_out": "Signed out of Smart Bookmark in Telegram and the dashboard.",
        "help": (
            "Send up to 20 HTTP or HTTPS links at once. For Facebook, TikTok and Instagram videos, "
            "review the suggested topic and tap Accept folder to file it. "
            "If playback is blocked, send the video with its link in the caption.\n\n"
            "/bookmarks — all bookmarks\n/categories — browse folders\n/newfolder — create a folder\n"
            "/search keyword — find links\n/topics — review saved videos\n/stats — bookmark counts\n"
            "/language — choose language\n/create_account — sign up\n/login — sign in\n/logout — sign out of the bot"
        ),
        "menu_bookmarks": "My Bookmarks",
        "menu_categories": "Categories",
        "menu_help": "Help",
        "menu_language": "🌐 Language",
        "menu_logout": "Sign out",
        "sign_in_button": "🔐 Sign in to dashboard",
        "saved_under": "✅ Saved under {name}.\n\n{title}",
        "invalid_url": "Send or forward a valid HTTP or HTTPS link. You can save up to 20 links per message.",
    },
    "km": {
        "choose_language": "សូមជ្រើសរើសភាសារបស់អ្នក៖",
        "language_updated": "បានកំណត់ភាសាជា ភាសាខ្មែរ។",
        "welcome_signed_in": (
            "សូមស្វាគមន៍មកកាន់ Smart Bookmark!\n\nផ្ញើ ឬបញ្ជូនបន្តតំណភ្ជាប់ណាមួយមកខ្ញុំ។ "
            "ខ្ញុំនឹងសួរអ្នកឱ្យបញ្ជាក់ប្រធានបទសម្រាប់វីដេអូ Facebook, TikTok និង Instagram។ "
            "សម្រាប់តំណភ្ជាប់ផ្សេងទៀត ខ្ញុំនឹងរៀបចំចូលថតដោយស្វ័យប្រវត្តិ។"
        ),
        "welcome_signed_out": "សូមស្វាគមន៍មកកាន់ Smart Bookmark!\n\n",
        "signed_out_notice": "អ្នកបានចាកចេញហើយ។ សូមចូលគណនីដើម្បីមើល ឬរក្សាទុកតំណភ្ជាប់។",
        "logged_out": "បានចាកចេញពី Smart Bookmark ក្នុង Telegram និងផ្ទាំងគ្រប់គ្រងហើយ។",
        "help": (
            "ផ្ញើតំណភ្ជាប់ HTTP ឬ HTTPS រហូតដល់ 20 ក្នុងពេលតែមួយ។ សម្រាប់វីដេអូ Facebook, TikTok និង Instagram "
            "សូមពិនិត្យប្រធានបទដែលបានណែនាំ ហើយចុច Accept folder ដើម្បីរក្សាទុក។\n\n"
            "/bookmarks — តំណភ្ជាប់ទាំងអស់\n/categories — មើលថតប្រភេទ\n/newfolder — បង្កើតថតថ្មី\n"
            "/search keyword — ស្វែងរកតំណភ្ជាប់\n/topics — ពិនិត្យវីដេអូដែលបានរក្សាទុក\n/stats — ចំនួនតំណភ្ជាប់\n"
            "/language — ជ្រើសរើសភាសា\n/create_account — បង្កើតគណនី\n/login — ចូលគណនី\n/logout — ចាកចេញ"
        ),
        "menu_bookmarks": "តំណភ្ជាប់របស់ខ្ញុំ",
        "menu_categories": "ថតប្រភេទ",
        "menu_help": "ជំនួយ",
        "menu_language": "🌐 ភាសា",
        "menu_logout": "ចាកចេញ",
        "sign_in_button": "🔐 ចូលទៅកាន់ផ្ទាំងគ្រប់គ្រង",
        "saved_under": "✅ បានរក្សាទុកក្នុង {name}។\n\n{title}",
        "invalid_url": "សូមផ្ញើតំណភ្ជាប់ HTTP ឬ HTTPS ដែលត្រឹមត្រូវ (រហូតដល់ 20 តំណភ្ជាប់ក្នុងមួយសារ)។",
    },
    "zh": {
        "choose_language": "请选择您的语言：",
        "language_updated": "语言已切换为中文。",
        "welcome_signed_in": (
            "欢迎使用 Smart Bookmark！\n\n请向我发送或转发任意链接。"
            "对于 Facebook、TikTok 和 Instagram 视频，我会请您确认主题分类；"
            "其他链接匹配明确时会自动归档。"
        ),
        "welcome_signed_out": "欢迎使用 Smart Bookmark！\n\n",
        "signed_out_notice": "您当前已退出登录。请先登录以查看或保存书签。",
        "logged_out": "已在 Telegram 和网页控制台退出 Smart Bookmark。",
        "help": (
            "一次最多可发送 20 个 HTTP 或 HTTPS 链接。对于 Facebook、TikTok 和 Instagram 视频，"
            "请查看建议的主题并点击 Accept folder 归档。\n\n"
            "/bookmarks — 全部书签\n/categories — 浏览文件夹\n/newfolder — 新建文件夹\n"
            "/search keyword — 搜索书签\n/topics — 审核已保存视频\n/stats — 书签统计\n"
            "/language — 选择语言\n/create_account — 注册账号\n/login — 登录\n/logout — 退出登录"
        ),
        "menu_bookmarks": "我的书签",
        "menu_categories": "分类文件夹",
        "menu_help": "帮助",
        "menu_language": "🌐 语言",
        "menu_logout": "退出登录",
        "sign_in_button": "🔐 登录控制台",
        "saved_under": "✅ 已保存到 {name}。\n\n{title}",
        "invalid_url": "请发送或转发有效的 HTTP 或 HTTPS 链接（每条消息最多 20 个）。",
    },
}


def normalize_language(code: str | None) -> str:
    return code if code in LANGUAGE_CODES else "en"


def t(lang: str | None, key: str, **kwargs) -> str:
    table = MESSAGES[normalize_language(lang)]
    text = table.get(key, MESSAGES["en"][key])
    return text.format(**kwargs) if kwargs else text
