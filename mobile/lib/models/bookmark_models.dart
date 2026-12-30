import 'package:flutter/material.dart';

import '../services/external_services.dart' show kDefaultBackendUrl;

enum LibraryFilter {
  all('All'),
  recent('Recent'),
  pinned('Pinned');

  const LibraryFilter(this.label);

  final String label;
}

enum ReminderStatus {
  upcoming('Upcoming'),
  completed('Completed'),
  cancelled('Cancelled');

  const ReminderStatus(this.label);

  final String label;

  static ReminderStatus fromName(String? value) {
    return ReminderStatus.values.firstWhere(
      (e) => e.name == value,
      orElse: () => ReminderStatus.upcoming,
    );
  }
}

enum ReminderChannel {
  local('Local reminder'),
  telegram('Telegram bot');

  const ReminderChannel(this.label);

  final String label;

  static ReminderChannel fromName(String? value) {
    return ReminderChannel.values.firstWhere(
      (e) => e.name == value,
      orElse: () => ReminderChannel.local,
    );
  }
}

class FolderItem {
  const FolderItem({
    required this.id,
    required this.name,
    required this.parentId,
    required this.colorValue,
    required this.isPinned,
    required this.createdAt,
  });

  final String id;
  final String name;
  final String? parentId;
  final int colorValue;
  final bool isPinned;
  final DateTime createdAt;

  Color get color => Color(colorValue);

  FolderItem copyWith({
    String? name,
    Object? parentId = _sentinel,
    int? colorValue,
    bool? isPinned,
  }) {
    return FolderItem(
      id: id,
      name: name ?? this.name,
      parentId: identical(parentId, _sentinel)
          ? this.parentId
          : parentId as String?,
      colorValue: colorValue ?? this.colorValue,
      isPinned: isPinned ?? this.isPinned,
      createdAt: createdAt,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'parentId': parentId,
        'colorValue': colorValue,
        'isPinned': isPinned,
        'createdAt': createdAt.toIso8601String(),
      };

  factory FolderItem.fromJson(Map<String, dynamic> json) => FolderItem(
        id: json['id'] as String,
        name: json['name'] as String,
        parentId: json['parentId'] as String?,
        colorValue: json['colorValue'] as int,
        isPinned: (json['isPinned'] as bool?) ?? false,
        createdAt: DateTime.parse(json['createdAt'] as String),
      );
}

class BookmarkItem {
  const BookmarkItem({
    required this.id,
    required this.url,
    required this.normalizedUrl,
    required this.title,
    required this.domain,
    required this.folderId,
    required this.tags,
    required this.note,
    required this.isPinned,
    required this.createdAt,
    this.lastOpenedAt,
    this.previewTitle,
    this.previewDescription,
    this.previewImageUrl,
    this.previewFetched = false,
  });

  final String id;
  final String url;
  final String normalizedUrl;
  final String title;
  final String domain;
  final String folderId;
  final List<String> tags;
  final String note;
  final bool isPinned;
  final DateTime createdAt;
  final DateTime? lastOpenedAt;
  final String? previewTitle;
  final String? previewDescription;
  final String? previewImageUrl;
  final bool previewFetched;

  BookmarkItem copyWith({
    String? url,
    String? normalizedUrl,
    String? title,
    String? domain,
    String? folderId,
    List<String>? tags,
    String? note,
    bool? isPinned,
    DateTime? lastOpenedAt,
    Object? previewTitle = _sentinel,
    Object? previewDescription = _sentinel,
    Object? previewImageUrl = _sentinel,
    bool? previewFetched,
  }) {
    return BookmarkItem(
      id: id,
      url: url ?? this.url,
      normalizedUrl: normalizedUrl ?? this.normalizedUrl,
      title: title ?? this.title,
      domain: domain ?? this.domain,
      folderId: folderId ?? this.folderId,
      tags: tags ?? this.tags,
      note: note ?? this.note,
      isPinned: isPinned ?? this.isPinned,
      createdAt: createdAt,
      lastOpenedAt: lastOpenedAt ?? this.lastOpenedAt,
      previewTitle: identical(previewTitle, _sentinel)
          ? this.previewTitle
          : previewTitle as String?,
      previewDescription: identical(previewDescription, _sentinel)
          ? this.previewDescription
          : previewDescription as String?,
      previewImageUrl: identical(previewImageUrl, _sentinel)
          ? this.previewImageUrl
          : previewImageUrl as String?,
      previewFetched: previewFetched ?? this.previewFetched,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'url': url,
        'normalizedUrl': normalizedUrl,
        'title': title,
        'domain': domain,
        'folderId': folderId,
        'tags': tags,
        'note': note,
        'isPinned': isPinned,
        'createdAt': createdAt.toIso8601String(),
        'lastOpenedAt': lastOpenedAt?.toIso8601String(),
        'previewTitle': previewTitle,
        'previewDescription': previewDescription,
        'previewImageUrl': previewImageUrl,
        'previewFetched': previewFetched,
      };

  factory BookmarkItem.fromJson(Map<String, dynamic> json) => BookmarkItem(
        id: json['id'] as String,
        url: json['url'] as String,
        normalizedUrl: json['normalizedUrl'] as String,
        title: json['title'] as String,
        domain: json['domain'] as String,
        folderId: json['folderId'] as String,
        tags: ((json['tags'] as List?) ?? const []).cast<String>(),
        note: (json['note'] as String?) ?? '',
        isPinned: (json['isPinned'] as bool?) ?? false,
        createdAt: DateTime.parse(json['createdAt'] as String),
        lastOpenedAt: json['lastOpenedAt'] != null
            ? DateTime.parse(json['lastOpenedAt'] as String)
            : null,
        previewTitle: json['previewTitle'] as String?,
        previewDescription: json['previewDescription'] as String?,
        previewImageUrl: json['previewImageUrl'] as String?,
        previewFetched: (json['previewFetched'] as bool?) ?? false,
      );
}

class ReminderItem {
  const ReminderItem({
    required this.id,
    required this.bookmarkId,
    required this.remindAt,
    required this.status,
    required this.channel,
    required this.deliveryAccepted,
    required this.createdAt,
  });

  final String id;
  final String bookmarkId;
  final DateTime remindAt;
  final ReminderStatus status;
  final ReminderChannel channel;
  final bool deliveryAccepted;
  final DateTime createdAt;

  String get deliverySummary {
    if (channel == ReminderChannel.telegram && deliveryAccepted) {
      return 'Telegram bot · accepted for delivery';
    }
    if (channel == ReminderChannel.telegram) {
      return 'Local reminder · Telegram not connected';
    }
    return 'Local reminder · saved on device';
  }

  ReminderItem copyWith({
    DateTime? remindAt,
    ReminderStatus? status,
    ReminderChannel? channel,
    bool? deliveryAccepted,
  }) {
    return ReminderItem(
      id: id,
      bookmarkId: bookmarkId,
      remindAt: remindAt ?? this.remindAt,
      status: status ?? this.status,
      channel: channel ?? this.channel,
      deliveryAccepted: deliveryAccepted ?? this.deliveryAccepted,
      createdAt: createdAt,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'bookmarkId': bookmarkId,
        'remindAt': remindAt.toIso8601String(),
        'status': status.name,
        'channel': channel.name,
        'deliveryAccepted': deliveryAccepted,
        'createdAt': createdAt.toIso8601String(),
      };

  factory ReminderItem.fromJson(Map<String, dynamic> json) => ReminderItem(
        id: json['id'] as String,
        bookmarkId: json['bookmarkId'] as String,
        remindAt: DateTime.parse(json['remindAt'] as String),
        status: ReminderStatus.fromName(json['status'] as String?),
        channel: ReminderChannel.fromName(json['channel'] as String?),
        deliveryAccepted: (json['deliveryAccepted'] as bool?) ?? false,
        createdAt: DateTime.parse(json['createdAt'] as String),
      );
}

class AppPreferences {
  const AppPreferences({
    this.timezone = 'UTC+07:00',
    this.preferredChannel = ReminderChannel.local,
    this.personalizationEnabled = true,
    this.hiddenRecommendationIds = const [],
    this.boostedTags = const {},
    this.boostedFolderIds = const {},
    this.backendUrl = kDefaultBackendUrl,
    this.accountUsername,
    this.telegramConnected = false,
    this.telegramUsername,
    this.telegramStatusMessage = 'Telegram not connected',
    this.authWelcomeDismissed = false,
    this.hasCompletedOnboarding = false,
    this.userRole,
    this.usagePurposes = const [],
    this.userHobbies = const [],
    this.userFavorites = const [],
  });

  final String timezone;
  final ReminderChannel preferredChannel;
  final bool personalizationEnabled;
  final List<String> hiddenRecommendationIds;
  final Map<String, int> boostedTags;
  final Map<String, int> boostedFolderIds;
  final String backendUrl;
  final String? accountUsername;
  final bool telegramConnected;
  final String? telegramUsername;
  final String telegramStatusMessage;
  final bool authWelcomeDismissed;
  final bool hasCompletedOnboarding;
  final String? userRole;
  final List<String> usagePurposes;
  final List<String> userHobbies;
  final List<String> userFavorites;

  AppPreferences copyWith({
    String? timezone,
    ReminderChannel? preferredChannel,
    bool? personalizationEnabled,
    List<String>? hiddenRecommendationIds,
    Map<String, int>? boostedTags,
    Map<String, int>? boostedFolderIds,
    String? backendUrl,
    Object? accountUsername = _sentinel,
    bool? telegramConnected,
    Object? telegramUsername = _sentinel,
    String? telegramStatusMessage,
    bool? authWelcomeDismissed,
    bool? hasCompletedOnboarding,
    Object? userRole = _sentinel,
    List<String>? usagePurposes,
    List<String>? userHobbies,
    List<String>? userFavorites,
  }) {
    return AppPreferences(
      timezone: timezone ?? this.timezone,
      preferredChannel: preferredChannel ?? this.preferredChannel,
      personalizationEnabled:
          personalizationEnabled ?? this.personalizationEnabled,
      hiddenRecommendationIds:
          hiddenRecommendationIds ?? this.hiddenRecommendationIds,
      boostedTags: boostedTags ?? this.boostedTags,
      boostedFolderIds: boostedFolderIds ?? this.boostedFolderIds,
      backendUrl: backendUrl ?? this.backendUrl,
      accountUsername: identical(accountUsername, _sentinel)
          ? this.accountUsername
          : accountUsername as String?,
      telegramConnected: telegramConnected ?? this.telegramConnected,
      telegramUsername: identical(telegramUsername, _sentinel)
          ? this.telegramUsername
          : telegramUsername as String?,
      telegramStatusMessage:
          telegramStatusMessage ?? this.telegramStatusMessage,
      authWelcomeDismissed:
          authWelcomeDismissed ?? this.authWelcomeDismissed,
      hasCompletedOnboarding:
          hasCompletedOnboarding ?? this.hasCompletedOnboarding,
      userRole: identical(userRole, _sentinel)
          ? this.userRole
          : userRole as String?,
      usagePurposes: usagePurposes ?? this.usagePurposes,
      userHobbies: userHobbies ?? this.userHobbies,
      userFavorites: userFavorites ?? this.userFavorites,
    );
  }

  Map<String, dynamic> toJson() => {
        'timezone': timezone,
        'preferredChannel': preferredChannel.name,
        'personalizationEnabled': personalizationEnabled,
        'hiddenRecommendationIds': hiddenRecommendationIds,
        'boostedTags': boostedTags,
        'boostedFolderIds': boostedFolderIds,
        'backendUrl': backendUrl,
        'accountUsername': accountUsername,
        'telegramConnected': telegramConnected,
        'telegramUsername': telegramUsername,
        'telegramStatusMessage': telegramStatusMessage,
        'authWelcomeDismissed': authWelcomeDismissed,
        'hasCompletedOnboarding': hasCompletedOnboarding,
        'userRole': userRole,
        'usagePurposes': usagePurposes,
        'userHobbies': userHobbies,
        'userFavorites': userFavorites,
      };

  factory AppPreferences.fromJson(Map<String, dynamic> json) => AppPreferences(
        timezone: (json['timezone'] as String?) ?? 'UTC+07:00',
        preferredChannel:
            ReminderChannel.fromName(json['preferredChannel'] as String?),
        personalizationEnabled:
            (json['personalizationEnabled'] as bool?) ?? true,
        hiddenRecommendationIds:
            ((json['hiddenRecommendationIds'] as List?) ?? const [])
                .cast<String>(),
        boostedTags: ((json['boostedTags'] as Map?) ?? const {})
            .map((k, v) => MapEntry(k.toString(), (v as num).toInt())),
        boostedFolderIds: ((json['boostedFolderIds'] as Map?) ?? const {})
            .map((k, v) => MapEntry(k.toString(), (v as num).toInt())),
        backendUrl: (json['backendUrl'] as String?) ?? kDefaultBackendUrl,
        accountUsername: json['accountUsername'] as String?,
        telegramConnected: (json['telegramConnected'] as bool?) ?? false,
        telegramUsername: json['telegramUsername'] as String?,
        telegramStatusMessage: (json['telegramStatusMessage'] as String?) ??
            'Telegram not connected',
        authWelcomeDismissed:
            (json['authWelcomeDismissed'] as bool?) ?? false,
        hasCompletedOnboarding:
            (json['hasCompletedOnboarding'] as bool?) ?? false,
        userRole: json['userRole'] as String?,
        usagePurposes:
            ((json['usagePurposes'] as List?) ?? const []).cast<String>(),
        userHobbies:
            ((json['userHobbies'] as List?) ?? const []).cast<String>(),
        userFavorites:
            ((json['userFavorites'] as List?) ?? const []).cast<String>(),
      );
}

class RecommendationEntry {
  const RecommendationEntry({
    required this.bookmark,
    required this.reason,
    required this.score,
  });

  final BookmarkItem bookmark;
  final String reason;
  final int score;
}

class BatchPreviewItem {
  const BatchPreviewItem({
    required this.rawUrl,
    this.normalizedUrl,
    this.domain,
    this.existingBookmark,
    this.error,
  });

  final String rawUrl;
  final String? normalizedUrl;
  final String? domain;
  final BookmarkItem? existingBookmark;
  final String? error;

  bool get isValidNew =>
      error == null && existingBookmark == null && normalizedUrl != null;
  bool get isDuplicate => existingBookmark != null;
  bool get isInvalid => error != null;
}

class BatchSaveSummary {
  const BatchSaveSummary({
    required this.savedCount,
    required this.existingCount,
    required this.invalidCount,
  });

  final int savedCount;
  final int existingCount;
  final int invalidCount;

  String get message {
    final String base =
        '$savedCount saved · $existingCount already in your bookmarks';
    if (invalidCount > 0) {
      return '$base · $invalidCount invalid';
    }
    return base;
  }
}

const Object _sentinel = Object();
