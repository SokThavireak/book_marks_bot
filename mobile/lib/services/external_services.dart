import 'dart:convert';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:http/http.dart' as http;
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

const String kDefaultBackendUrl = String.fromEnvironment(
  'BACKEND_URL',
  defaultValue: '',
);
const bool kUseSameOriginWebProxy = bool.fromEnvironment(
  'USE_SAME_ORIGIN_PROXY',
  defaultValue: false,
);

/// Interface for opening external URLs in the system browser / Telegram app.
abstract class ExternalLinkService {
  Future<bool> openUrl(String url);
}

class UrlLauncherLinkService implements ExternalLinkService {
  const UrlLauncherLinkService();

  @override
  Future<bool> openUrl(String url) async {
    final Uri? uri = Uri.tryParse(url);
    if (uri == null) return false;
    return launchUrl(uri, mode: LaunchMode.externalApplication);
  }
}

/// Interface for invoking the OS share sheet.
abstract class ShareSheetService {
  Future<void> shareText(String text, {String? subject});
}

class SystemShareSheetService implements ShareSheetService {
  const SystemShareSheetService();

  @override
  Future<void> shareText(String text, {String? subject}) async {
    await SharePlus.instance.share(
      ShareParams(text: text, subject: subject),
    );
  }
}

class BackendStatusResult {
  const BackendStatusResult({
    required this.reachable,
    required this.authenticated,
    required this.telegramConnected,
    this.username,
    this.telegramUsername,
    required this.message,
  });

  final bool reachable;
  final bool authenticated;
  final bool telegramConnected;
  final String? username;
  final String? telegramUsername;
  final String message;
}

class TelegramLinkChallenge {
  const TelegramLinkChallenge({
    required this.botLink,
    required this.botCommand,
    required this.expiresInMinutes,
  });

  final String botLink;
  final String botCommand;
  final int expiresInMinutes;
}

class EmailSignupChallenge {
  const EmailSignupChallenge({
    required this.ok,
    this.attemptToken,
    this.maskedEmail,
    this.resendCooldownSeconds = 60,
    required this.message,
  });

  final bool ok;
  final String? attemptToken;
  final String? maskedEmail;
  final int resendCooldownSeconds;
  final String message;
}

class BackendLibrarySnapshot {
  const BackendLibrarySnapshot({
    required this.ok,
    required this.authenticated,
    this.categories = const [],
    this.bookmarks = const [],
    this.reminders = const [],
    this.timezone,
    this.errorMessage,
  });

  final bool ok;
  final bool authenticated;
  final List<Map<String, dynamic>> categories;
  final List<Map<String, dynamic>> bookmarks;
  final List<Map<String, dynamic>> reminders;
  final String? timezone;
  final String? errorMessage;
}

/// Interface for talking to the Smart Bookmark FastAPI backend.
/// Bot tokens stay strictly on the server.
abstract class BackendService {
  String? get cookieHeader;
  String? get csrfToken;
  bool get hasSession;

  void restoreSession({String? cookieHeader, String? csrfToken});

  Future<BackendStatusResult> checkStatus(String baseUrl);

  Future<BackendStatusResult> signIn(
    String baseUrl, {
    required String username,
    required String password,
  });

  Future<EmailSignupChallenge> startEmailSignup(
    String baseUrl, {
    required String email,
    required String password,
  }) async {
    return const EmailSignupChallenge(
      ok: false,
      message: 'Email verification is unavailable.',
    );
  }

  Future<EmailSignupChallenge> resendEmailSignup(
    String baseUrl, {
    required String attemptToken,
  }) async {
    return const EmailSignupChallenge(
      ok: false,
      message: 'Resend is unavailable.',
    );
  }

  Future<BackendStatusResult> verifyEmailSignup(
    String baseUrl, {
    required String attemptToken,
    required String code,
  }) async {
    return const BackendStatusResult(
      reachable: false,
      authenticated: false,
      telegramConnected: false,
      message: 'Email verification is unavailable.',
    );
  }

  Future<TelegramLinkChallenge> requestTelegramLink(String baseUrl);

  Future<void> signOut(String baseUrl);

  // ---- Library CRUD & Sync ----

  Future<BackendLibrarySnapshot> fetchLibrary(String baseUrl);

  Future<Map<String, dynamic>?> createCategory(
    String baseUrl, {
    required String name,
    String? parentName,
  });

  Future<Map<String, dynamic>?> updateCategory(
    String baseUrl,
    int categoryId, {
    String? name,
    String? parentName,
  });

  Future<bool> deleteCategory(String baseUrl, int categoryId);

  Future<Map<String, dynamic>?> createBookmark(
    String baseUrl, {
    required String url,
    String? title,
    String? description,
    int? categoryId,
    List<String>? tags,
  });

  Future<Map<String, dynamic>?> updateBookmark(
    String baseUrl,
    int bookmarkId, {
    String? url,
    String? title,
    String? description,
    int? categoryId,
    bool? isFavorite,
    List<String>? tags,
  });

  Future<bool> deleteBookmark(String baseUrl, int bookmarkId);

  Future<Map<String, dynamic>?> batchCreateBookmarks(
    String baseUrl, {
    required String text,
    int? categoryId,
  });

  Future<Map<String, dynamic>?> scheduleReminder(
    String baseUrl, {
    required int bookmarkId,
    required int epoch,
  });

  Future<bool> cancelReminder(String baseUrl, {required int bookmarkId});

  Future<bool> updateTimezone(String baseUrl, String timezone);

  Future<String?> createShareLink(
    String baseUrl, {
    required List<int> bookmarkIds,
    bool includeNotes = false,
  });
}

class HttpBackendService implements BackendService {
  HttpBackendService({http.Client? client}) : _client = client ?? http.Client();

  static const String _webCookieSentinel = '__web_browser_session__';

  final http.Client _client;
  String? _cookieHeader;
  String? _csrfToken;
  bool _webSessionActive = false;

  @override
  String? get cookieHeader =>
      _cookieHeader ?? (kIsWeb && _webSessionActive ? _webCookieSentinel : null);

  @override
  String? get csrfToken => _csrfToken;

  @override
  bool get hasSession =>
      (_cookieHeader != null && _cookieHeader!.trim().isNotEmpty) ||
      (kIsWeb && _webSessionActive);

  void _clearSession() {
    _cookieHeader = null;
    _csrfToken = null;
    _webSessionActive = false;
  }

  @override
  void restoreSession({String? cookieHeader, String? csrfToken}) {
    if (kIsWeb &&
        (cookieHeader == _webCookieSentinel ||
            (csrfToken != null && csrfToken.trim().isNotEmpty))) {
      _webSessionActive = true;
      _cookieHeader = null;
    } else {
      _webSessionActive = false;
      _cookieHeader =
          (cookieHeader != null && cookieHeader.trim().isNotEmpty)
              ? cookieHeader.trim()
              : null;
    }
    _csrfToken =
        (csrfToken != null && csrfToken.trim().isNotEmpty)
            ? csrfToken.trim()
            : null;
  }

  String _cleanBase(String baseUrl) {
    final String defaultClean =
        kDefaultBackendUrl.trim().replaceAll(RegExp(r'/+$'), '');
    final String clean = baseUrl.trim().replaceAll(RegExp(r'/+$'), '');
    final String effective = clean.isEmpty ? defaultClean : clean;
    if (kIsWeb && kUseSameOriginWebProxy && effective == defaultClean) {
      return Uri.base.origin;
    }
    return effective;
  }

  Map<String, String> _headers({bool write = false}) {
    final Map<String, String> h = {'Accept': 'application/json'};
    if (!kIsWeb && _cookieHeader != null) {
      h['Cookie'] = _cookieHeader!;
    }
    if (write) {
      h['Content-Type'] = 'application/json';
      if (_csrfToken != null) {
        h['X-CSRF-Token'] = _csrfToken!;
      }
    }
    return h;
  }

  void _captureCookie(http.Response response) {
    if (kIsWeb) {
      _webSessionActive = true;
      return;
    }
    final String? setCookie = response.headers['set-cookie'];
    if (setCookie != null && setCookie.isNotEmpty) {
      final String first = setCookie.split(';').first.trim();
      if (first.contains('=')) {
        _cookieHeader = first;
      }
    }
  }

  @override
  Future<BackendStatusResult> checkStatus(String baseUrl) async {
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response health = await _client
          .get(Uri.parse('$clean/health'))
          .timeout(const Duration(seconds: 8));
      if (health.statusCode >= 400) {
        return BackendStatusResult(
          reachable: false,
          authenticated: false,
          telegramConnected: false,
          message: 'Backend unavailable (HTTP ${health.statusCode})',
        );
      }
      if (!hasSession) {
        return const BackendStatusResult(
          reachable: true,
          authenticated: false,
          telegramConnected: false,
          message: 'Sign in to sync your Smart Bookmark library',
        );
      }
      // Refresh profile & CSRF token from /api/v1/auth/me if needed
      final http.Response meRes = await _client
          .get(Uri.parse('$clean/api/v1/auth/me'), headers: _headers())
          .timeout(const Duration(seconds: 8));
      if (meRes.statusCode == 401) {
        _clearSession();
        return const BackendStatusResult(
          reachable: true,
          authenticated: false,
          telegramConnected: false,
          message: 'Session expired. Please sign in again.',
        );
      }
      String? username;
      if (meRes.statusCode < 400) {
        final Map<String, dynamic> me = _tryDecodeJson(meRes.body);
        if (me['csrf_token'] is String) {
          _csrfToken = me['csrf_token'] as String;
        }
        username = (me['username'] as String?) ??
            (me['email'] as String?) ??
            (me['first_name'] as String?);
      }

      final http.Response methods = await _client
          .get(Uri.parse('$clean/api/v1/account/methods'), headers: _headers())
          .timeout(const Duration(seconds: 8));
      if (methods.statusCode == 401) {
        _clearSession();
        return const BackendStatusResult(
          reachable: true,
          authenticated: false,
          telegramConnected: false,
          message: 'Session expired. Please sign in again.',
        );
      }
      final Map<String, dynamic> data = _tryDecodeJson(methods.body);
      final bool tgConnected = (data['telegram_connected'] as bool?) ?? false;
      final String? tgUser = data['telegram_username'] as String?;
      username ??=
          (data['username'] as String?) ?? (data['email'] as String?);
      return BackendStatusResult(
        reachable: true,
        authenticated: true,
        telegramConnected: tgConnected,
        username: username ?? 'Account',
        telegramUsername: tgUser,
        message: tgConnected
            ? 'Connected to Telegram${tgUser != null ? ' (@$tgUser)' : ''}'
            : 'Signed in · Synced with Smart Bookmark',
      );
    } catch (_) {
      return const BackendStatusResult(
        reachable: false,
        authenticated: false,
        telegramConnected: false,
        message: 'Could not reach server. Check your internet connection.',
      );
    }
  }

  @override
  Future<BackendStatusResult> signIn(
    String baseUrl, {
    required String username,
    required String password,
  }) async {
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .post(
            Uri.parse('$clean/api/v1/auth/login'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'username': username, 'password': password}),
          )
          .timeout(const Duration(seconds: 10));
      if (res.statusCode >= 400) {
        final Map<String, dynamic> body = _tryDecodeJson(res.body);
        return BackendStatusResult(
          reachable: true,
          authenticated: false,
          telegramConnected: false,
          message: (body['detail'] as String?) ??
              'Sign-in failed (HTTP ${res.statusCode})',
        );
      }
      _captureCookie(res);
      final Map<String, dynamic> profile = _tryDecodeJson(res.body);
      _csrfToken = profile['csrf_token'] as String?;
      return checkStatus(clean);
    } catch (_) {
      return const BackendStatusResult(
        reachable: false,
        authenticated: false,
        telegramConnected: false,
        message: 'Could not reach server. Check your internet connection.',
      );
    }
  }

  @override
  Future<EmailSignupChallenge> startEmailSignup(
    String baseUrl, {
    required String email,
    required String password,
  }) async {
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .post(
            Uri.parse('$clean/api/v1/auth/email/start'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'email': email.trim(), 'password': password}),
          )
          .timeout(const Duration(seconds: 10));
      final Map<String, dynamic> body = _tryDecodeJson(res.body);
      if (res.statusCode >= 400) {
        return EmailSignupChallenge(
          ok: false,
          message: (body['detail'] as String?) ??
              'Could not send verification code (HTTP ${res.statusCode}).',
        );
      }
      return EmailSignupChallenge(
        ok: true,
        attemptToken: body['attempt_token'] as String?,
        maskedEmail: (body['masked_email'] as String?) ?? maskEmail(email),
        resendCooldownSeconds: (body['resend_cooldown_seconds'] as int?) ?? 60,
        message: 'Verification code sent.',
      );
    } catch (_) {
      return const EmailSignupChallenge(
        ok: false,
        message: 'Could not reach server. Check your connection.',
      );
    }
  }

  @override
  Future<EmailSignupChallenge> resendEmailSignup(
    String baseUrl, {
    required String attemptToken,
  }) async {
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .post(
            Uri.parse('$clean/api/v1/auth/email/resend'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'attempt_token': attemptToken}),
          )
          .timeout(const Duration(seconds: 10));
      final Map<String, dynamic> body = _tryDecodeJson(res.body);
      if (res.statusCode >= 400) {
        return EmailSignupChallenge(
          ok: false,
          message: (body['detail'] as String?) ??
              'Could not resend code (HTTP ${res.statusCode}).',
        );
      }
      return EmailSignupChallenge(
        ok: true,
        attemptToken: (body['attempt_token'] as String?) ?? attemptToken,
        maskedEmail: body['masked_email'] as String?,
        resendCooldownSeconds: (body['resend_cooldown_seconds'] as int?) ?? 60,
        message: 'A new 6-digit code was sent.',
      );
    } catch (_) {
      return const EmailSignupChallenge(
        ok: false,
        message: 'Could not reach server to resend code.',
      );
    }
  }

  @override
  Future<BackendStatusResult> verifyEmailSignup(
    String baseUrl, {
    required String attemptToken,
    required String code,
  }) async {
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .post(
            Uri.parse('$clean/api/v1/auth/email/verify'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({
              'attempt_token': attemptToken,
              'code': code.trim(),
            }),
          )
          .timeout(const Duration(seconds: 10));
      final Map<String, dynamic> body = _tryDecodeJson(res.body);
      if (res.statusCode >= 400) {
        return BackendStatusResult(
          reachable: true,
          authenticated: false,
          telegramConnected: false,
          message: (body['detail'] as String?) ??
              'Verification failed (HTTP ${res.statusCode}).',
        );
      }
      _captureCookie(res);
      _csrfToken = body['csrf_token'] as String?;
      return checkStatus(clean);
    } catch (_) {
      return const BackendStatusResult(
        reachable: false,
        authenticated: false,
        telegramConnected: false,
        message: 'Could not reach server to verify code.',
      );
    }
  }

  @override
  Future<TelegramLinkChallenge> requestTelegramLink(String baseUrl) async {
    final String clean = _cleanBase(baseUrl);
    if (!hasSession || _csrfToken == null) {
      throw StateError('Sign in to your Smart Bookmark account first.');
    }
    final http.Response res = await _client
        .post(
          Uri.parse('$clean/api/v1/account/link/telegram'),
          headers: _headers(write: true),
        )
        .timeout(const Duration(seconds: 10));
    if (res.statusCode >= 400) {
      final Map<String, dynamic> body = _tryDecodeJson(res.body);
      throw StateError(
        (body['detail'] as String?) ??
            'Could not start Telegram link (HTTP ${res.statusCode}).',
      );
    }
    final Map<String, dynamic> data = _tryDecodeJson(res.body);
    return TelegramLinkChallenge(
      botLink: data['bot_link'] as String,
      botCommand: data['bot_command'] as String,
      expiresInMinutes: (data['expires_in_minutes'] as int?) ?? 10,
    );
  }

  @override
  Future<void> signOut(String baseUrl) async {
    final String clean = _cleanBase(baseUrl);
    try {
      if (hasSession && _csrfToken != null) {
        await _client
            .post(
              Uri.parse('$clean/api/v1/auth/logout'),
              headers: _headers(write: true),
            )
            .timeout(const Duration(seconds: 5));
      }
    } catch (_) {
      // Clear local session regardless of network availability.
    } finally {
      _clearSession();
    }
  }

  @override
  Future<BackendLibrarySnapshot> fetchLibrary(String baseUrl) async {
    final String clean = _cleanBase(baseUrl);
    if (!hasSession) {
      return const BackendLibrarySnapshot(
        ok: false,
        authenticated: false,
        errorMessage: 'Sign in to load your library.',
      );
    }
    try {
      final List<http.Response> initial = await Future.wait([
        _client
            .get(Uri.parse('$clean/api/v1/categories'), headers: _headers())
            .timeout(const Duration(seconds: 12)),
        _client
            .get(
              Uri.parse('$clean/api/v1/bookmarks?page=1&page_size=100'),
              headers: _headers(),
            )
            .timeout(const Duration(seconds: 12)),
        _client
            .get(Uri.parse('$clean/api/v1/reminders'), headers: _headers())
            .timeout(const Duration(seconds: 12)),
      ]);

      final http.Response catRes = initial[0];
      final http.Response bmRes = initial[1];
      final http.Response remRes = initial[2];

      if (catRes.statusCode == 401 || bmRes.statusCode == 401) {
        _clearSession();
        return const BackendLibrarySnapshot(
          ok: false,
          authenticated: false,
          errorMessage: 'Session expired. Sign in again.',
        );
      }

      if (catRes.statusCode >= 400 || bmRes.statusCode >= 400) {
        return BackendLibrarySnapshot(
          ok: false,
          authenticated: true,
          errorMessage:
              'Failed to load library (HTTP ${bmRes.statusCode}/${catRes.statusCode}).',
        );
      }

      final List<Map<String, dynamic>> categories =
          (jsonDecode(catRes.body) as List)
              .map((e) => Map<String, dynamic>.from(e as Map))
              .toList();

      final Map<String, dynamic> bmPage1 = _tryDecodeJson(bmRes.body);
      final List<Map<String, dynamic>> bookmarks =
          ((bmPage1['items'] as List?) ?? const [])
              .map((e) => Map<String, dynamic>.from(e as Map))
              .toList();
      final int total = (bmPage1['total'] as int?) ?? bookmarks.length;

      // Load remaining pages if the user has more than 100 bookmarks
      int page = 2;
      while (bookmarks.length < total && page <= 20) {
        final http.Response nextRes = await _client
            .get(
              Uri.parse('$clean/api/v1/bookmarks?page=$page&page_size=100'),
              headers: _headers(),
            )
            .timeout(const Duration(seconds: 12));
        if (nextRes.statusCode >= 400) break;
        final Map<String, dynamic> nextData = _tryDecodeJson(nextRes.body);
        final List<Map<String, dynamic>> nextItems =
            ((nextData['items'] as List?) ?? const [])
                .map((e) => Map<String, dynamic>.from(e as Map))
                .toList();
        if (nextItems.isEmpty) break;
        bookmarks.addAll(nextItems);
        page += 1;
      }

      List<Map<String, dynamic>> reminders = const [];
      String? tz;
      if (remRes.statusCode < 400) {
        final Map<String, dynamic> remData = _tryDecodeJson(remRes.body);
        tz = remData['timezone'] as String?;
        reminders = ((remData['items'] as List?) ?? const [])
            .map((e) => Map<String, dynamic>.from(e as Map))
            .toList();
      }

      return BackendLibrarySnapshot(
        ok: true,
        authenticated: true,
        categories: categories,
        bookmarks: bookmarks,
        reminders: reminders,
        timezone: tz,
      );
    } catch (_) {
      return const BackendLibrarySnapshot(
        ok: false,
        authenticated: true,
        errorMessage: 'Could not reach server to sync library.',
      );
    }
  }

  @override
  Future<Map<String, dynamic>?> createCategory(
    String baseUrl, {
    required String name,
    String? parentName,
  }) async {
    if (!hasSession) return null;
    final String clean = _cleanBase(baseUrl);
    final Map<String, dynamic> payload = {'name': name};
    if (parentName != null && parentName.isNotEmpty) {
      payload['parent_name'] = parentName;
    }
    try {
      final http.Response res = await _client
          .post(
            Uri.parse('$clean/api/v1/categories'),
            headers: _headers(write: true),
            body: jsonEncode(payload),
          )
          .timeout(const Duration(seconds: 10));
      if (res.statusCode >= 400) return null;
      return _tryDecodeJson(res.body);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<Map<String, dynamic>?> updateCategory(
    String baseUrl,
    int categoryId, {
    String? name,
    String? parentName,
  }) async {
    if (!hasSession) return null;
    final String clean = _cleanBase(baseUrl);
    final Map<String, dynamic> payload = {};
    if (name != null) payload['name'] = name;
    if (parentName != null) payload['parent_name'] = parentName;
    try {
      final http.Response res = await _client
          .patch(
            Uri.parse('$clean/api/v1/categories/$categoryId'),
            headers: _headers(write: true),
            body: jsonEncode(payload),
          )
          .timeout(const Duration(seconds: 10));
      if (res.statusCode >= 400) return null;
      return _tryDecodeJson(res.body);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<bool> deleteCategory(String baseUrl, int categoryId) async {
    if (!hasSession) return false;
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .delete(
            Uri.parse('$clean/api/v1/categories/$categoryId'),
            headers: _headers(write: true),
          )
          .timeout(const Duration(seconds: 10));
      return res.statusCode < 400;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<Map<String, dynamic>?> createBookmark(
    String baseUrl, {
    required String url,
    String? title,
    String? description,
    int? categoryId,
    List<String>? tags,
  }) async {
    if (!hasSession) return null;
    final String clean = _cleanBase(baseUrl);
    final Map<String, dynamic> payload = {'url': url};
    if (title != null && title.isNotEmpty) payload['title'] = title;
    if (description != null) payload['description'] = description;
    if (categoryId != null && categoryId > 0) payload['category_id'] = categoryId;
    if (tags != null) payload['tags'] = tags;
    try {
      final http.Response res = await _client
          .post(
            Uri.parse('$clean/api/v1/bookmarks'),
            headers: _headers(write: true),
            body: jsonEncode(payload),
          )
          .timeout(const Duration(seconds: 12));
      if (res.statusCode >= 400) return null;
      return _tryDecodeJson(res.body);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<Map<String, dynamic>?> updateBookmark(
    String baseUrl,
    int bookmarkId, {
    String? url,
    String? title,
    String? description,
    int? categoryId,
    bool? isFavorite,
    List<String>? tags,
  }) async {
    if (!hasSession) return null;
    final String clean = _cleanBase(baseUrl);
    final Map<String, dynamic> payload = {};
    if (url != null) payload['url'] = url;
    if (title != null) payload['title'] = title;
    if (description != null) payload['description'] = description;
    if (categoryId != null && categoryId > 0) payload['category_id'] = categoryId;
    if (isFavorite != null) payload['is_favorite'] = isFavorite;
    if (tags != null) payload['tags'] = tags;
    try {
      final http.Response res = await _client
          .patch(
            Uri.parse('$clean/api/v1/bookmarks/$bookmarkId'),
            headers: _headers(write: true),
            body: jsonEncode(payload),
          )
          .timeout(const Duration(seconds: 10));
      if (res.statusCode >= 400) return null;
      return _tryDecodeJson(res.body);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<bool> deleteBookmark(String baseUrl, int bookmarkId) async {
    if (!hasSession) return false;
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .delete(
            Uri.parse('$clean/api/v1/bookmarks/$bookmarkId'),
            headers: _headers(write: true),
          )
          .timeout(const Duration(seconds: 10));
      return res.statusCode < 400;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<Map<String, dynamic>?> batchCreateBookmarks(
    String baseUrl, {
    required String text,
    int? categoryId,
  }) async {
    if (!hasSession) return null;
    final String clean = _cleanBase(baseUrl);
    final Map<String, dynamic> payload = {'text': text};
    if (categoryId != null && categoryId > 0) payload['category_id'] = categoryId;
    try {
      final http.Response res = await _client
          .post(
            Uri.parse('$clean/api/v1/bookmarks/batch'),
            headers: _headers(write: true),
            body: jsonEncode(payload),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode >= 400) return null;
      return _tryDecodeJson(res.body);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<Map<String, dynamic>?> scheduleReminder(
    String baseUrl, {
    required int bookmarkId,
    required int epoch,
  }) async {
    if (!hasSession) return null;
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .post(
            Uri.parse('$clean/api/v1/reminders'),
            headers: _headers(write: true),
            body: jsonEncode({'bookmark_id': bookmarkId, 'epoch': epoch}),
          )
          .timeout(const Duration(seconds: 10));
      if (res.statusCode >= 400) return null;
      return _tryDecodeJson(res.body);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<bool> cancelReminder(String baseUrl, {required int bookmarkId}) async {
    if (!hasSession) return false;
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .delete(
            Uri.parse('$clean/api/v1/reminders/$bookmarkId'),
            headers: _headers(write: true),
          )
          .timeout(const Duration(seconds: 10));
      return res.statusCode < 400;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<bool> updateTimezone(String baseUrl, String timezone) async {
    if (!hasSession) return false;
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response res = await _client
          .patch(
            Uri.parse('$clean/api/v1/account/timezone'),
            headers: _headers(write: true),
            body: jsonEncode({'timezone': timezone}),
          )
          .timeout(const Duration(seconds: 10));
      return res.statusCode < 400;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<String?> createShareLink(
    String baseUrl, {
    required List<int> bookmarkIds,
    bool includeNotes = false,
  }) async {
    if (!hasSession || bookmarkIds.isEmpty) return null;
    final String clean = _cleanBase(baseUrl);
    try {
      final http.Response prevRes = await _client
          .post(
            Uri.parse('$clean/api/v1/shares/preview'),
            headers: _headers(write: true),
            body: jsonEncode({
              'bookmark_ids': bookmarkIds,
              'include_notes': includeNotes,
            }),
          )
          .timeout(const Duration(seconds: 10));
      if (prevRes.statusCode >= 400) return null;
      final Map<String, dynamic> prev = _tryDecodeJson(prevRes.body);
      final String? hash = prev['preview_hash'] as String?;
      if (hash == null || hash.isEmpty) return null;

      final http.Response createRes = await _client
          .post(
            Uri.parse('$clean/api/v1/shares'),
            headers: _headers(write: true),
            body: jsonEncode({
              'bookmark_ids': bookmarkIds,
              'include_notes': includeNotes,
              'preview_hash': hash,
            }),
          )
          .timeout(const Duration(seconds: 10));
      if (createRes.statusCode >= 400) return null;
      final Map<String, dynamic> created = _tryDecodeJson(createRes.body);
      final String? url = created['url'] as String?;
      if (url != null && url.isNotEmpty) return url;
      final String? token = created['token'] as String?;
      final String rawBase = baseUrl.trim().replaceAll(RegExp(r'/+$'), '');
      final String publicBase =
          rawBase.isEmpty ? kDefaultBackendUrl : rawBase;
      return token != null ? '$publicBase/share#$token' : null;
    } catch (_) {
      return null;
    }
  }

  Map<String, dynamic> _tryDecodeJson(String raw) {
    try {
      final dynamic decoded = jsonDecode(raw);
      if (decoded is Map<String, dynamic>) return decoded;
    } catch (_) {}
    return const {};
  }

  static String maskEmail(String email) {
    final String trimmed = email.trim();
    final int at = trimmed.indexOf('@');
    if (at <= 0) return trimmed;
    final String local = trimmed.substring(0, at);
    final String domain = trimmed.substring(at);
    if (local.length <= 2) {
      return '${'*' * local.length}$domain';
    }
    final String tail = local.substring(local.length - 2);
    return '${'*' * (local.length - 2)}$tail$domain';
  }
}
