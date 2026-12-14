export type Lang = "en" | "km" | "zh";

export const LANGUAGES: { code: Lang; label: string }[] = [
  { code: "en", label: "English" },
  { code: "km", label: "ភាសាខ្មែរ" },
  { code: "zh", label: "中文" },
];

const STRINGS: Record<Lang, Record<string, string>> = {
  en: {
    language: "Language",
    library: "Library",
    topics: "Topics",
    settings: "Settings",
    "All bookmarks": "All bookmarks",
    "Recently added": "Recently added",
    Favorites: "Favorites",
    Uncategorized: "Uncategorized",
    "Total bookmarks": "Total bookmarks",
    Categories: "Categories",
    searchPlaceholder: "Search bookmarks…",
    addBookmark: "Add bookmark",
    signInTitle: "Sign in to Smart Bookmark",
    createAccountTitle: "Create your account",
    username: "Username",
    password: "Password",
    confirmPassword: "Confirm password",
    signIn: "Sign in",
    signingIn: "Signing in…",
    signUp: "Sign up",
    createAccount: "Create account",
    emptyTitle: "Your bookmarks will appear here",
  },
  km: {
    language: "ភាសា",
    library: "បណ្ណាល័យ",
    topics: "ប្រធានបទ",
    settings: "ការកំណត់",
    "All bookmarks": "តំណភ្ជាប់ទាំងអស់",
    "Recently added": "បានបន្ថែមថ្មីៗ",
    Favorites: "ចូលចិត្ត",
    Uncategorized: "មិនទាន់មានប្រភេទ",
    "Total bookmarks": "តំណភ្ជាប់សរុប",
    Categories: "ប្រភេទ",
    searchPlaceholder: "ស្វែងរកតំណភ្ជាប់…",
    addBookmark: "បន្ថែមតំណភ្ជាប់",
    signInTitle: "ចូលទៅកាន់ Smart Bookmark",
    createAccountTitle: "បង្កើតគណនីរបស់អ្នក",
    username: "ឈ្មោះអ្នកប្រើ",
    password: "ពាក្យសម្ងាត់",
    confirmPassword: "បញ្ជាក់ពាក្យសម្ងាត់",
    signIn: "ចូលគណនី",
    signingIn: "កំពុងចូល…",
    signUp: "បង្កើតគណនី",
    createAccount: "បង្កើតគណនី",
    emptyTitle: "តំណភ្ជាប់របស់អ្នកនឹងបង្ហាញនៅទីនេះ",
  },
  zh: {
    language: "语言",
    library: "书签库",
    topics: "主题分类",
    settings: "设置",
    "All bookmarks": "全部书签",
    "Recently added": "最近添加",
    Favorites: "收藏夹",
    Uncategorized: "未分类",
    "Total bookmarks": "书签总数",
    Categories: "分类",
    searchPlaceholder: "搜索书签…",
    addBookmark: "添加书签",
    signInTitle: "登录 Smart Bookmark",
    createAccountTitle: "创建您的账号",
    username: "用户名",
    password: "密码",
    confirmPassword: "确认密码",
    signIn: "登录",
    signingIn: "正在登录…",
    signUp: "注册",
    createAccount: "创建账号",
    emptyTitle: "您的书签将显示在这里",
  },
};

export function getSavedLang(): Lang {
  const saved = typeof localStorage !== "undefined" ? localStorage.getItem("language") : null;
  return saved === "km" || saved === "zh" ? saved : "en";
}

export function saveLang(lang: Lang) {
  if (typeof localStorage !== "undefined") localStorage.setItem("language", lang);
}

export function tr(lang: Lang, key: string): string {
  return STRINGS[lang][key] ?? STRINGS.en[key] ?? key;
}
