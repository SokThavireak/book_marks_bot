import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/bookmark_models.dart';
import '../services/external_services.dart';
import '../services/link_preview_service.dart';
import '../utils/url_normalizer.dart';

const String kStorageKey = 'smart_bookmark_mobile_prefs_v5';
const String kUncategorizedFolderId = 'cat_uncategorized';

const List<int> kFolderPalette = [
  0xFF95EAF0, // Aqua
  0xFFD8C0F6, // Lilac
  0xFFDFF7A2, // Lime
  0xFFFFB79D, // Peach
  0xFFFFE29A, // Butter Yellow
  0xFFA7D8FF, // Sky Blue
  0xFFB7F3D0, // Mint Green
  0xFFFFC4DC, // Blossom Pink
  0xFFC5C9FF, // Periwinkle
  0xFFF6D5B0, // Soft Apricot
];

class SaveBookmarkResult {
  const SaveBookmarkResult({
    required this.bookmark,
    required this.created,
  });

  final BookmarkItem bookmark;
  final bool created;
}

class SearchResults {
  const SearchResults({
    required this.folders,
    required this.bookmarks,
  });

  final List<FolderItem> folders;
  final List<BookmarkItem> bookmarks;

  bool get isEmpty => folders.isEmpty && bookmarks.isEmpty;
}

class AskLibraryAnswer {
  const AskLibraryAnswer({
    required this.modeLabel,
    required this.summary,
    required this.matches,
  });

  final String modeLabel;
  final String summary;
  final List<BookmarkItem> matches;
}

class FolderDeleteImpact {
  const FolderDeleteImpact({
    required this.subfolderCount,
    required this.bookmarkCount,
  });

  final int subfolderCount;
  final int bookmarkCount;

  bool get isNonEmpty => subfolderCount > 0 || bookmarkCount > 0;
}

class FolderSuggestion {
  const FolderSuggestion({
    required this.folder,
    required this.reason,
    required this.score,
  });

  final FolderItem folder;
  final String reason;
  final int score;
}

class LinkAnalysisResult {
  const LinkAnalysisResult({
    required this.url,
    required this.domain,
    required this.suggestedTitle,
    required this.summary,
    required this.mediaType,
    required this.suggestedFolders,
    required this.suggestedTags,
    this.previewImageUrl,
  });

  final String url;
  final String domain;
  final String suggestedTitle;
  final String summary;
  final String mediaType;
  final List<FolderSuggestion> suggestedFolders;
  final List<String> suggestedTags;
  final String? previewImageUrl;
}

/// Live backend-connected store for Smart Bookmark.
/// Persists only user preferences and auth session cookies on device;
/// all folders, bookmarks, and reminders load directly from the backend API.
class LibraryStore extends ChangeNotifier {
  LibraryStore({
    ExternalLinkService? linkService,
    ShareSheetService? shareService,
    BackendService? backendService,
    LinkPreviewFetcher? previewFetcher,
    DateTime Function()? clock,
  })  : linkService = linkService ?? const UrlLauncherLinkService(),
        shareService = shareService ?? const SystemShareSheetService(),
        backendService = backendService ?? HttpBackendService(),
        previewFetcher = previewFetcher ?? FastLinkPreviewService(),
        _clock = clock ?? DateTime.now;

  final ExternalLinkService linkService;
  final ShareSheetService shareService;
  final BackendService backendService;
  final LinkPreviewFetcher previewFetcher;
  final DateTime Function() _clock;

  SharedPreferences? _prefs;
  bool _ready = false;
  bool _syncing = false;
  String? _syncError;
  int _nextTempId = 1;

  List<FolderItem> _folders = [];
  List<BookmarkItem> _bookmarks = [];
  List<ReminderItem> _reminders = [];
  AppPreferences _preferences = const AppPreferences();

  bool get isReady => _ready;
  bool get isSyncing => _syncing;
  String? get syncError => _syncError;
  bool get isAuthenticated =>
      backendService.hasSession || _preferences.accountUsername != null;

  List<FolderItem> get folders => List.unmodifiable(_folders);
  List<BookmarkItem> get bookmarks => List.unmodifiable(_bookmarks);
  List<ReminderItem> get reminders => List.unmodifiable(_reminders);
  AppPreferences get preferences => _preferences;

  DateTime now() => _clock();

  static int? _parseBackendIntId(String id, String prefix) {
    if (!id.startsWith(prefix)) return null;
    return int.tryParse(id.substring(prefix.length));
  }

  Future<void> load() async {
    _prefs = await SharedPreferences.getInstance();
    await _prefs!.remove('smart_bookmark_mobile_state_v3');
    await _prefs!.remove('smart_bookmark_mobile_state_v2');
    await _prefs!.remove('smart_bookmark_mobile_state_v1');

    final String? raw = _prefs!.getString(kStorageKey);
    if (raw != null && raw.isNotEmpty) {
      try {
        final Map<String, dynamic> decoded =
            jsonDecode(raw) as Map<String, dynamic>;
        if (decoded['preferences'] is Map<String, dynamic>) {
          _preferences = AppPreferences.fromJson(
            decoded['preferences'] as Map<String, dynamic>,
          );
        }
        backendService.restoreSession(
          cookieHeader: decoded['sessionCookie'] as String?,
          csrfToken: decoded['csrfToken'] as String?,
        );
      } catch (_) {
        _preferences = const AppPreferences();
      }
    }

    _folders = [];
    _bookmarks = [];
    _reminders = [];
    _ready = true;
    notifyListeners();

    if (backendService.hasSession) {
      await refreshBackendStatus();
      if (backendService.hasSession) {
        await syncFromBackend();
      }
    }
  }

  Future<void> _persistSessionAndPrefs() async {
    final SharedPreferences? prefs = _prefs;
    if (prefs == null) return;
    final String encoded = jsonEncode({
      'preferences': _preferences.toJson(),
      'sessionCookie': backendService.cookieHeader,
      'csrfToken': backendService.csrfToken,
    });
    await prefs.setString(kStorageKey, encoded);
  }

  String _allocTempId(String prefix) {
    _nextTempId += 1;
    return '${prefix}_tmp_$_nextTempId';
  }

  /// Pulls live categories, bookmarks, and upcoming reminders from the backend.
  Future<bool> syncFromBackend() async {
    if (!backendService.hasSession) {
      _folders = [];
      _bookmarks = [];
      _reminders = [];
      _syncError = null;
      notifyListeners();
      return false;
    }

    _syncing = true;
    _syncError = null;
    notifyListeners();

    final BackendLibrarySnapshot snap =
        await backendService.fetchLibrary(_preferences.backendUrl);

    if (!snap.authenticated) {
      _folders = [];
      _bookmarks = [];
      _reminders = [];
      _syncing = false;
      _syncError = snap.errorMessage;
      _preferences = _preferences.copyWith(
        accountUsername: null,
        telegramConnected: false,
        telegramUsername: null,
        telegramStatusMessage:
            snap.errorMessage ?? 'Session expired. Sign in again.',
      );
      await _persistSessionAndPrefs();
      notifyListeners();
      return false;
    }

    if (!snap.ok) {
      _syncing = false;
      _syncError = snap.errorMessage;
      notifyListeners();
      return false;
    }

    final Map<String, BookmarkItem> prevByUrl = {
      for (final BookmarkItem b in _bookmarks)
        if (b.previewFetched) b.normalizedUrl: b,
    };

    final Map<String, String> pathToFolderId = {};
    for (final Map<String, dynamic> row in snap.categories) {
      final int? id = (row['id'] as num?)?.toInt();
      final String name = (row['name'] as String? ?? '').trim();
      if (id == null || name.isEmpty) continue;
      pathToFolderId[name.toLowerCase()] = 'cat_$id';
    }

    final List<FolderItem> loadedFolders = [];
    final Map<String, int> rootColorById = {};
    int rootPaletteIdx = 0;

    for (final Map<String, dynamic> row in snap.categories) {
      final int? id = (row['id'] as num?)?.toInt();
      final String rawName = (row['name'] as String? ?? '').trim();
      if (id == null || rawName.isEmpty) continue;

      final String folderId = 'cat_$id';
      String displayName = rawName;
      String? parentId;

      if (rawName.contains(' / ')) {
        final List<String> parts = rawName.split(' / ');
        final String parentPath =
            parts.sublist(0, parts.length - 1).join(' / ').trim().toLowerCase();
        final String? resolvedParent = pathToFolderId[parentPath];
        if (resolvedParent != null && resolvedParent != folderId) {
          parentId = resolvedParent;
          displayName = parts.last.trim();
        }
      }

      int colorValue;
      if (parentId != null && rootColorById.containsKey(parentId)) {
        colorValue = rootColorById[parentId]!;
      } else {
        colorValue = kFolderPalette[rootPaletteIdx % kFolderPalette.length];
        if (parentId == null) {
          rootPaletteIdx += 1;
          rootColorById[folderId] = colorValue;
        }
      }

      loadedFolders.add(
        FolderItem(
          id: folderId,
          name: displayName,
          parentId: parentId,
          colorValue: colorValue,
          isPinned: false,
          createdAt: now(),
        ),
      );
    }

    final Map<String, FolderItem> folderMap = {
      for (final FolderItem f in loadedFolders) f.id: f,
    };
    for (int i = 0; i < loadedFolders.length; i++) {
      final FolderItem f = loadedFolders[i];
      if (f.parentId != null) {
        FolderItem? cur = folderMap[f.parentId];
        int guard = 0;
        while (cur != null && cur.parentId != null && guard < 10) {
          cur = folderMap[cur.parentId];
          guard += 1;
        }
        if (cur != null && cur.colorValue != f.colorValue) {
          loadedFolders[i] = f.copyWith(colorValue: cur.colorValue);
        }
      }
    }

    final List<BookmarkItem> loadedBookmarks = [];
    bool hasUncategorized = false;

    for (final Map<String, dynamic> row in snap.bookmarks) {
      final int? id = (row['id'] as num?)?.toInt();
      final String rawUrl = (row['url'] as String? ?? '').trim();
      if (id == null || rawUrl.isEmpty) continue;

      String normalized = rawUrl;
      String domain = (row['domain'] as String? ?? '').trim();
      try {
        final NormalizedUrl parsed = normalizeBookmarkUrl(rawUrl);
        normalized = parsed.normalized;
        if (domain.isEmpty) domain = parsed.domain;
      } catch (_) {}

      final int? catId = (row['category_id'] as num?)?.toInt();
      final String folderId =
          (catId != null && folderMap.containsKey('cat_$catId'))
              ? 'cat_$catId'
              : kUncategorizedFolderId;
      if (folderId == kUncategorizedFolderId) {
        hasUncategorized = true;
      }

      final List<String> tags = ((row['tags'] as List?) ?? const [])
          .map((e) {
            if (e is Map) return (e['name'] as String? ?? '').trim();
            return e.toString().trim();
          })
          .where((t) => t.isNotEmpty)
          .toList();

      DateTime createdAt = now();
      final String? rawCreated = row['created_at'] as String?;
      if (rawCreated != null && rawCreated.isNotEmpty) {
        createdAt = DateTime.tryParse(rawCreated)?.toLocal() ?? now();
      }

      final BookmarkItem? cached = prevByUrl[normalized];
      loadedBookmarks.add(
        BookmarkItem(
          id: 'bm_$id',
          url: rawUrl,
          normalizedUrl: normalized,
          title: (row['title'] as String? ?? '').trim().isNotEmpty
              ? (row['title'] as String).trim()
              : fallbackTitleForDomain(domain),
          domain: domain,
          folderId: folderId,
          tags: tags,
          note: (row['description'] as String? ?? '').trim(),
          isPinned: (row['is_favorite'] as bool?) ?? false,
          createdAt: createdAt,
          previewTitle: cached?.previewTitle,
          previewDescription: cached?.previewDescription,
          previewImageUrl: cached?.previewImageUrl,
          previewFetched: cached?.previewFetched ?? false,
        ),
      );
    }

    if (hasUncategorized) {
      loadedFolders.add(
        FolderItem(
          id: kUncategorizedFolderId,
          name: 'Uncategorized',
          parentId: null,
          colorValue: kFolderPalette[rootPaletteIdx % kFolderPalette.length],
          isPinned: false,
          createdAt: now(),
        ),
      );
    }

    final List<ReminderItem> loadedReminders = [];
    for (final Map<String, dynamic> row in snap.reminders) {
      final int? id = (row['id'] as num?)?.toInt();
      final int? bmId = (row['bookmark_id'] as num?)?.toInt();
      final String? remindAtRaw = row['remind_at'] as String?;
      if (id == null || bmId == null || remindAtRaw == null) continue;
      final DateTime? remindAt = DateTime.tryParse(remindAtRaw)?.toLocal();
      if (remindAt == null) continue;
      loadedReminders.add(
        ReminderItem(
          id: 'rem_$id',
          bookmarkId: 'bm_$bmId',
          remindAt: remindAt,
          status: ReminderStatus.upcoming,
          channel: _preferences.telegramConnected
              ? ReminderChannel.telegram
              : ReminderChannel.local,
          deliveryAccepted: _preferences.telegramConnected,
          createdAt: now(),
        ),
      );
    }

    _folders = loadedFolders;
    _bookmarks = loadedBookmarks;
    _reminders = loadedReminders;
    if (snap.timezone != null && snap.timezone!.isNotEmpty) {
      _preferences = _preferences.copyWith(timezone: snap.timezone);
      await _persistSessionAndPrefs();
    }
    _syncing = false;
    _syncError = null;
    notifyListeners();
    return true;
  }

  // ---- Folder Queries ----

  List<FolderItem> get rootFolders =>
      _folders.where((f) => f.parentId == null).toList(growable: false);

  List<FolderItem> childFolders(String? parentId) =>
      _folders.where((f) => f.parentId == parentId).toList(growable: false);

  FolderItem? folderById(String? id) {
    if (id == null) return null;
    for (final FolderItem f in _folders) {
      if (f.id == id) return f;
    }
    return null;
  }

  BookmarkItem? bookmarkById(String id) {
    for (final BookmarkItem b in _bookmarks) {
      if (b.id == id) return b;
    }
    return null;
  }

  Set<String> subtreeFolderIds(String folderId) {
    final Set<String> ids = {folderId};
    bool added = true;
    while (added) {
      added = false;
      for (final FolderItem f in _folders) {
        if (f.parentId != null &&
            ids.contains(f.parentId) &&
            !ids.contains(f.id)) {
          ids.add(f.id);
          added = true;
        }
      }
    }
    return ids;
  }

  int subtreeBookmarkCount(String folderId) {
    final Set<String> ids = subtreeFolderIds(folderId);
    return _bookmarks.where((b) => ids.contains(b.folderId)).length;
  }

  int immediateSubfolderCount(String folderId) {
    return _folders.where((f) => f.parentId == folderId).length;
  }

  String folderPath(String folderId) {
    final List<String> parts = [];
    String? cur = folderId;
    final Set<String> guard = {};
    while (cur != null && !guard.contains(cur)) {
      guard.add(cur);
      final FolderItem? f = folderById(cur);
      if (f == null) break;
      parts.add(f.name);
      cur = f.parentId;
    }
    return parts.reversed.join(' / ');
  }

  List<BookmarkItem> bookmarksInFolder(
    String folderId, {
    bool includeSubtree = false,
  }) {
    final Set<String> ids =
        includeSubtree ? subtreeFolderIds(folderId) : {folderId};
    final List<BookmarkItem> list =
        _bookmarks.where((b) => ids.contains(b.folderId)).toList();
    list.sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return list;
  }

  List<BookmarkItem> get recentBookmarks {
    final List<BookmarkItem> list = List<BookmarkItem>.from(_bookmarks);
    list.sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return list;
  }

  List<FolderItem> get pinnedFolders =>
      _folders.where((f) => f.isPinned).toList(growable: false);

  List<BookmarkItem> get pinnedBookmarks {
    final List<BookmarkItem> list =
        _bookmarks.where((b) => b.isPinned).toList();
    list.sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return list;
  }

  // ---- Folder Mutations (Synced to Backend) ----

  FolderItem createFolder({
    required String name,
    String? parentId,
    int? colorValue,
  }) {
    final String cleaned = name.trim();
    if (cleaned.isEmpty) {
      throw const FormatException('Enter a folder name.');
    }
    final bool duplicateSibling = _folders.any(
      (f) =>
          f.parentId == parentId &&
          f.name.toLowerCase() == cleaned.toLowerCase(),
    );
    if (duplicateSibling) {
      throw const FormatException(
        'A folder with that name already exists here.',
      );
    }
    final FolderItem? parent = folderById(parentId);
    final int chosenColor = colorValue ??
        parent?.colorValue ??
        kFolderPalette[_folders.length % kFolderPalette.length];
    final String tempId = _allocTempId('cat');
    final FolderItem folder = FolderItem(
      id: tempId,
      name: cleaned,
      parentId: parentId,
      colorValue: chosenColor,
      isPinned: false,
      createdAt: now(),
    );
    _folders.add(folder);
    notifyListeners();

    if (backendService.hasSession) {
      final String? parentPath =
          (parentId != null && parentId != kUncategorizedFolderId)
              ? folderPath(parentId)
              : null;
      unawaited(
        backendService
            .createCategory(
              _preferences.backendUrl,
              name: cleaned,
              parentName: parentPath,
            )
            .then((Map<String, dynamic>? created) {
          if (created != null && created['id'] != null) {
            final String realId = 'cat_${created['id']}';
            final int idx = _folders.indexWhere((f) => f.id == tempId);
            if (idx >= 0) {
              _folders[idx] = FolderItem(
                id: realId,
                name: cleaned,
                parentId: parentId,
                colorValue: chosenColor,
                isPinned: false,
                createdAt: folder.createdAt,
              );
              notifyListeners();
            }
          } else {
            unawaited(syncFromBackend());
          }
        }),
      );
    }
    return folder;
  }

  void renameFolder(String folderId, String newName) {
    final String cleaned = newName.trim();
    if (cleaned.isEmpty) {
      throw const FormatException('Enter a folder name.');
    }
    final int idx = _folders.indexWhere((f) => f.id == folderId);
    if (idx < 0) return;
    final FolderItem current = _folders[idx];
    final bool duplicate = _folders.any(
      (f) =>
          f.id != folderId &&
          f.parentId == current.parentId &&
          f.name.toLowerCase() == cleaned.toLowerCase(),
    );
    if (duplicate) {
      throw const FormatException(
        'A folder with that name already exists here.',
      );
    }
    _folders[idx] = current.copyWith(name: cleaned);
    notifyListeners();

    final int? backendId = _parseBackendIntId(folderId, 'cat_');
    if (backendId != null && backendService.hasSession) {
      final String? parentPath =
          current.parentId != null ? folderPath(current.parentId!) : null;
      unawaited(
        backendService.updateCategory(
          _preferences.backendUrl,
          backendId,
          name: cleaned,
          parentName: parentPath,
        ),
      );
    }
  }

  bool canMoveFolder(String folderId, String? newParentId) {
    if (newParentId == null) return true;
    final Set<String> forbidden = subtreeFolderIds(folderId);
    return !forbidden.contains(newParentId);
  }

  void moveFolder(String folderId, String? newParentId) {
    if (!canMoveFolder(folderId, newParentId)) {
      throw const FormatException(
        'Cannot move a folder into itself or one of its subfolders.',
      );
    }
    final int idx = _folders.indexWhere((f) => f.id == folderId);
    if (idx < 0) return;
    final FolderItem current = _folders[idx];
    final FolderItem? nextParent = folderById(newParentId);
    _folders[idx] = current.copyWith(
      parentId: newParentId,
      colorValue: nextParent?.colorValue ?? current.colorValue,
    );
    notifyListeners();

    final int? backendId = _parseBackendIntId(folderId, 'cat_');
    if (backendId != null && backendService.hasSession) {
      final String parentPath =
          newParentId != null ? folderPath(newParentId) : '';
      unawaited(
        backendService.updateCategory(
          _preferences.backendUrl,
          backendId,
          name: current.name,
          parentName: parentPath,
        ),
      );
    }
  }

  void togglePinFolder(String folderId) {
    final int idx = _folders.indexWhere((f) => f.id == folderId);
    if (idx < 0) return;
    _folders[idx] = _folders[idx].copyWith(isPinned: !_folders[idx].isPinned);
    notifyListeners();
  }

  FolderDeleteImpact deleteImpact(String folderId) {
    final Set<String> subtree = subtreeFolderIds(folderId);
    return FolderDeleteImpact(
      subfolderCount: subtree.length - 1,
      bookmarkCount:
          _bookmarks.where((b) => subtree.contains(b.folderId)).length,
    );
  }

  void deleteFolder(String folderId) {
    final Set<String> subtree = subtreeFolderIds(folderId);
    final Set<String> removedBookmarkIds = _bookmarks
        .where((b) => subtree.contains(b.folderId))
        .map((b) => b.id)
        .toSet();
    _folders.removeWhere((f) => subtree.contains(f.id));
    _bookmarks.removeWhere((b) => subtree.contains(b.folderId));
    _reminders.removeWhere((r) => removedBookmarkIds.contains(r.bookmarkId));
    notifyListeners();

    final int? backendId = _parseBackendIntId(folderId, 'cat_');
    if (backendId != null && backendService.hasSession) {
      unawaited(
        backendService
            .deleteCategory(_preferences.backendUrl, backendId)
            .then((_) => syncFromBackend()),
      );
    }
  }

  // ---- Bookmark Mutations & Search (Synced to Backend) ----

  BookmarkItem? findDuplicateByUrl(String rawUrl) {
    try {
      final NormalizedUrl norm = normalizeBookmarkUrl(rawUrl);
      for (final BookmarkItem b in _bookmarks) {
        if (b.normalizedUrl == norm.normalized) return b;
      }
      return null;
    } on FormatException {
      return null;
    }
  }

  SaveBookmarkResult saveBookmark({
    required String url,
    required String folderId,
    String title = '',
    List<String> tags = const [],
    String note = '',
  }) {
    final NormalizedUrl norm = normalizeBookmarkUrl(url);
    for (final BookmarkItem existing in _bookmarks) {
      if (existing.normalizedUrl == norm.normalized) {
        return SaveBookmarkResult(bookmark: existing, created: false);
      }
    }
    final String cleanTitle = title.trim().isEmpty
        ? fallbackTitleForDomain(norm.domain)
        : title.trim();
    final List<String> cleanTags = tags
        .map((t) => t.trim().replaceFirst(RegExp(r'^#'), ''))
        .where((t) => t.isNotEmpty)
        .toSet()
        .toList();
    final String tempId = _allocTempId('bm');
    final BookmarkItem item = BookmarkItem(
      id: tempId,
      url: url.trim(),
      normalizedUrl: norm.normalized,
      title: cleanTitle,
      domain: norm.domain,
      folderId: folderId,
      tags: cleanTags,
      note: note.trim(),
      isPinned: false,
      createdAt: now(),
    );
    _bookmarks.insert(0, item);
    notifyListeners();
    unawaited(fetchAndCachePreview(item.id));

    if (backendService.hasSession) {
      final int? catId = _parseBackendIntId(folderId, 'cat_');
      unawaited(
        backendService
            .createBookmark(
              _preferences.backendUrl,
              url: url.trim(),
              title: title.trim().isEmpty ? null : cleanTitle,
              description: note.trim(),
              categoryId: catId,
              tags: cleanTags,
            )
            .then((Map<String, dynamic>? created) {
          if (created != null && created['id'] != null) {
            final String realId = 'bm_${created['id']}';
            final int idx = _bookmarks.indexWhere((b) => b.id == tempId);
            if (idx >= 0) {
              final BookmarkItem cur = _bookmarks[idx];
              _bookmarks[idx] = BookmarkItem(
                id: realId,
                url: cur.url,
                normalizedUrl: cur.normalizedUrl,
                title: (created['title'] as String?)?.trim().isNotEmpty == true
                    ? (created['title'] as String).trim()
                    : cur.title,
                domain: cur.domain,
                folderId: created['category_id'] != null
                    ? 'cat_${created['category_id']}'
                    : cur.folderId,
                tags: cur.tags,
                note: cur.note,
                isPinned: cur.isPinned,
                createdAt: cur.createdAt,
                previewTitle: cur.previewTitle,
                previewDescription: cur.previewDescription,
                previewImageUrl: cur.previewImageUrl,
                previewFetched: cur.previewFetched,
              );
              notifyListeners();
            }
          } else {
            unawaited(syncFromBackend());
          }
        }),
      );
    }
    return SaveBookmarkResult(bookmark: item, created: true);
  }

  /// Fetches `<head>`-only OpenGraph metadata once and caches it in memory.
  Future<LinkPreviewData?> fetchAndCachePreview(String bookmarkId) async {
    final int idx = _bookmarks.indexWhere((b) => b.id == bookmarkId);
    if (idx < 0) return null;
    final BookmarkItem current = _bookmarks[idx];
    if (current.previewFetched) {
      return LinkPreviewData(
        title: current.previewTitle,
        description: current.previewDescription,
        imageUrl: current.previewImageUrl,
      );
    }
    final LinkPreviewData? fetched = await previewFetcher.fetch(current.url);
    final int latestIdx = _bookmarks.indexWhere((b) => b.id == bookmarkId);
    if (latestIdx < 0) return fetched;
    _bookmarks[latestIdx] = _bookmarks[latestIdx].copyWith(
      previewTitle: fetched?.title,
      previewDescription: fetched?.description,
      previewImageUrl: fetched?.imageUrl,
      previewFetched: true,
    );
    notifyListeners();
    return fetched;
  }

  static const Map<String, List<String>> _topicKeywords = {
    'flutter': ['flutter', 'dart', 'widget', 'pub.dev', 'sliver', 'clipper'],
    'programming': [
      'code', 'coding', 'programming', 'github', 'python', 'fastapi',
      'postgres', 'sql', 'javascript', 'typescript', 'react', 'api', 'dev',
      'backend', 'frontend', 'algorithm', 'git', 'docker',
    ],
    'ai': [
      'ai', 'llm', 'gpt', 'claude', 'gemini', 'arxiv', 'machine', 'neural',
      'model', 'prompt', 'artificial', 'intelligence',
    ],
    'design': [
      'design', 'figma', 'ux', 'ui', 'typography', 'color', 'layout', 'css',
      'dribbble', 'mobbin',
    ],
    'recipes': [
      'recipe', 'cooking', 'cook', 'food', 'kitchen', 'dinner', 'noodle',
      'pasta', 'baking', 'cake', 'coffee', 'tea', 'chicken', 'khmer', 'meal',
    ],
    'travel': [
      'travel', 'trip', 'hotel', 'flight', 'tokyo', 'kyoto', 'siem', 'reap',
      'angkor', 'kampot', 'island', 'beach', 'guide', 'cambodia', 'japan',
    ],
    'finance': [
      'finance', 'money', 'stock', 'invest', 'budget', 'tax', 'bank', 'crypto',
    ],
    'education': [
      'course', 'learn', 'tutorial', 'study', 'school', 'university', 'lesson',
    ],
    'business': ['business', 'startup', 'marketing', 'sales', 'company'],
    'technology': ['tech', 'technology', 'software', 'hardware', 'cloud'],
    'productivity': ['productivity', 'notes', 'workflow', 'notion', 'calendar'],
    'shopping': ['shop', 'shopping', 'amazon', 'store', 'deal', 'price', 'buy'],
  };

  Future<LinkAnalysisResult> analyzeLink(
    String rawUrl, {
    String currentTitle = '',
    String currentNote = '',
  }) async {
    final NormalizedUrl norm = normalizeBookmarkUrl(rawUrl);
    final LinkPreviewData? fetched = await previewFetcher.fetch(rawUrl.trim());

    final String suggestedTitle = (fetched?.title != null &&
            fetched!.title!.trim().isNotEmpty)
        ? fetched.title!.trim()
        : (currentTitle.trim().isNotEmpty
            ? currentTitle.trim()
            : fallbackTitleForDomain(norm.domain));

    final String summary = (fetched?.description != null &&
            fetched!.description!.trim().isNotEmpty)
        ? fetched.description!.trim()
        : (currentNote.trim().isNotEmpty
            ? currentNote.trim()
            : 'Analyzed from ${norm.domain}');

    final String lowerUrl = rawUrl.toLowerCase();
    final bool isVideo = (fetched?.isVideo ?? false) ||
        norm.domain.contains('youtube.com') ||
        norm.domain.contains('youtu.be') ||
        norm.domain.contains('tiktok.com') ||
        norm.domain.contains('vimeo.com') ||
        lowerUrl.contains('/reel/') ||
        lowerUrl.contains('/video/');
    final bool isImage = (fetched?.isImage ?? false) ||
        lowerUrl.split('?').first.endsWith('.png') ||
        lowerUrl.split('?').first.endsWith('.jpg') ||
        lowerUrl.split('?').first.endsWith('.jpeg') ||
        lowerUrl.split('?').first.endsWith('.webp');
    final String mediaType = isVideo
        ? 'Video'
        : isImage
            ? 'Image'
            : 'Website';

    final String corpus = [
      rawUrl,
      norm.domain,
      suggestedTitle,
      summary,
      currentTitle,
      currentNote,
    ].join(' ').toLowerCase();

    final Set<String> tokens = corpus
        .split(RegExp(r'[^a-z0-9]+'))
        .where((t) => t.length >= 2 && !_stopwords.contains(t))
        .toSet();

    final Set<String> matchedTopics = {};
    final List<String> tagCandidates = [];
    if (isVideo) tagCandidates.add('video');
    if (isImage) tagCandidates.add('image');
    for (final MapEntry<String, List<String>> entry in _topicKeywords.entries) {
      int hits = 0;
      for (final String kw in entry.value) {
        if (corpus.contains(kw)) hits += 1;
      }
      if (hits > 0) {
        matchedTopics.add(entry.key);
        tagCandidates.add(entry.key);
      }
    }

    final List<FolderSuggestion> scoredFolders = [];
    for (final FolderItem folder in _folders) {
      if (folder.id == kUncategorizedFolderId) continue;
      int score = 0;
      String? reason;
      final String pathLower = folderPath(folder.id).toLowerCase();
      final String nameLower = folder.name.toLowerCase();

      for (final String token in tokens) {
        if (token.length >= 3 && nameLower.contains(token)) {
          score += 8;
          reason ??= 'Matches folder name "${folder.name}"';
        } else if (token.length >= 3 && pathLower.contains(token)) {
          score += 5;
          reason ??= 'Matches folder path "${folderPath(folder.id)}"';
        }
      }

      for (final String topic in matchedTopics) {
        if (nameLower.contains(topic) || pathLower.contains(topic)) {
          score += 9;
          reason ??= 'Matches #$topic topic';
        }
        final List<String> kws = _topicKeywords[topic] ?? const [];
        for (final String kw in kws) {
          if (kw.length >= 3 && nameLower.contains(kw)) {
            score += 6;
            reason ??= 'Matches #$topic keywords in "${folder.name}"';
            break;
          }
        }
      }

      final List<BookmarkItem> folderItems =
          bookmarksInFolder(folder.id, includeSubtree: false);
      int historyHits = 0;
      for (final BookmarkItem bm in folderItems) {
        if (bm.domain == norm.domain) historyHits += 3;
        for (final String tag in bm.tags) {
          final String tl = tag.toLowerCase();
          if (tokens.contains(tl) || matchedTopics.contains(tl)) {
            historyHits += 2;
            if (!tagCandidates.contains(tl)) tagCandidates.add(tl);
          }
        }
      }
      if (historyHits > 0) {
        score += historyHits.clamp(1, 10);
        reason ??= 'Similar to bookmarks you saved in "${folder.name}"';
      }

      if (score > 0) {
        scoredFolders.add(
          FolderSuggestion(
            folder: folder,
            reason: reason ?? 'Relevant to "${folder.name}"',
            score: score,
          ),
        );
      }
    }

    scoredFolders.sort((a, b) => b.score.compareTo(a.score));

    final List<String> cleanTags = [];
    for (final String t in tagCandidates) {
      final String clean = t.trim().toLowerCase();
      if (clean.length >= 2 && !cleanTags.contains(clean)) {
        cleanTags.add(clean);
      }
      if (cleanTags.length >= 5) break;
    }
    if (cleanTags.isEmpty) {
      final String hostLabel =
          norm.domain.replaceFirst(RegExp(r'^www\.'), '').split('.').first;
      if (hostLabel.length >= 2) cleanTags.add(hostLabel);
    }

    return LinkAnalysisResult(
      url: rawUrl.trim(),
      domain: norm.domain,
      suggestedTitle: suggestedTitle,
      summary: summary,
      mediaType: mediaType,
      suggestedFolders: scoredFolders.take(3).toList(growable: false),
      suggestedTags: cleanTags,
      previewImageUrl: fetched?.imageUrl,
    );
  }

  void updateBookmark(
    String bookmarkId, {
    required String url,
    required String title,
    required String folderId,
    required List<String> tags,
    required String note,
  }) {
    final int idx = _bookmarks.indexWhere((b) => b.id == bookmarkId);
    if (idx < 0) return;
    final NormalizedUrl norm = normalizeBookmarkUrl(url);
    final bool conflict = _bookmarks.any(
      (b) => b.id != bookmarkId && b.normalizedUrl == norm.normalized,
    );
    if (conflict) {
      throw const FormatException(
        'Another bookmark with this URL already exists.',
      );
    }
    final String cleanTitle = title.trim().isEmpty
        ? fallbackTitleForDomain(norm.domain)
        : title.trim();
    final List<String> cleanTags = tags
        .map((t) => t.trim().replaceFirst(RegExp(r'^#'), ''))
        .where((t) => t.isNotEmpty)
        .toSet()
        .toList();
    _bookmarks[idx] = _bookmarks[idx].copyWith(
      url: url.trim(),
      normalizedUrl: norm.normalized,
      title: cleanTitle,
      domain: norm.domain,
      folderId: folderId,
      tags: cleanTags,
      note: note.trim(),
      previewFetched: _bookmarks[idx].url == url.trim()
          ? _bookmarks[idx].previewFetched
          : false,
    );
    notifyListeners();
    if (!_bookmarks[idx].previewFetched) {
      unawaited(fetchAndCachePreview(bookmarkId));
    }

    final int? backendId = _parseBackendIntId(bookmarkId, 'bm_');
    if (backendId != null && backendService.hasSession) {
      final int? catId = _parseBackendIntId(folderId, 'cat_');
      unawaited(
        backendService.updateBookmark(
          _preferences.backendUrl,
          backendId,
          url: url.trim(),
          title: cleanTitle,
          description: note.trim(),
          categoryId: catId,
          tags: cleanTags,
        ),
      );
    }
  }

  void moveBookmark(String bookmarkId, String folderId) {
    final int idx = _bookmarks.indexWhere((b) => b.id == bookmarkId);
    if (idx < 0) return;
    _bookmarks[idx] = _bookmarks[idx].copyWith(folderId: folderId);
    notifyListeners();

    final int? backendId = _parseBackendIntId(bookmarkId, 'bm_');
    final int? catId = _parseBackendIntId(folderId, 'cat_');
    if (backendId != null && catId != null && backendService.hasSession) {
      unawaited(
        backendService.updateBookmark(
          _preferences.backendUrl,
          backendId,
          categoryId: catId,
        ),
      );
    }
  }

  void togglePinBookmark(String bookmarkId) {
    final int idx = _bookmarks.indexWhere((b) => b.id == bookmarkId);
    if (idx < 0) return;
    final bool nextPinned = !_bookmarks[idx].isPinned;
    _bookmarks[idx] = _bookmarks[idx].copyWith(isPinned: nextPinned);
    notifyListeners();

    final int? backendId = _parseBackendIntId(bookmarkId, 'bm_');
    if (backendId != null && backendService.hasSession) {
      unawaited(
        backendService.updateBookmark(
          _preferences.backendUrl,
          backendId,
          isFavorite: nextPinned,
        ),
      );
    }
  }

  void recordBookmarkOpened(String bookmarkId) {
    final int idx = _bookmarks.indexWhere((b) => b.id == bookmarkId);
    if (idx < 0) return;
    _bookmarks[idx] = _bookmarks[idx].copyWith(lastOpenedAt: now());
    notifyListeners();
  }

  void deleteBookmark(String bookmarkId) {
    _bookmarks.removeWhere((b) => b.id == bookmarkId);
    _reminders.removeWhere((r) => r.bookmarkId == bookmarkId);
    notifyListeners();

    final int? backendId = _parseBackendIntId(bookmarkId, 'bm_');
    if (backendId != null && backendService.hasSession) {
      unawaited(
        backendService.deleteBookmark(_preferences.backendUrl, backendId),
      );
    }
  }

  SearchResults search(String query) {
    final String q = query.trim().toLowerCase();
    if (q.isEmpty) {
      return const SearchResults(folders: [], bookmarks: []);
    }
    final List<FolderItem> matchingFolders = _folders
        .where((f) => f.name.toLowerCase().contains(q))
        .toList(growable: false);
    final List<BookmarkItem> matchingBookmarks = _bookmarks.where((b) {
      if (b.title.toLowerCase().contains(q)) return true;
      if (b.domain.toLowerCase().contains(q)) return true;
      if (b.note.toLowerCase().contains(q)) return true;
      if (b.tags.any((t) => t.toLowerCase().contains(q))) return true;
      if (folderPath(b.folderId).toLowerCase().contains(q)) return true;
      return false;
    }).toList();
    matchingBookmarks.sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return SearchResults(
      folders: matchingFolders,
      bookmarks: matchingBookmarks,
    );
  }

  // ---- Batch Save ----

  List<BatchPreviewItem> previewBatch(String rawInput) {
    final List<String> extracted = extractRawUrls(rawInput);
    final List<String> candidates = List<String>.from(extracted);
    for (final String line in rawInput.split('\n')) {
      final String trimmed = line.trim();
      if (trimmed.isEmpty) continue;
      if (!trimmed.contains(' ') &&
          !trimmed.toLowerCase().startsWith('http://') &&
          !trimmed.toLowerCase().startsWith('https://') &&
          (trimmed.contains('.') || trimmed.contains('://'))) {
        candidates.add(trimmed);
      }
    }

    final Set<String> seenInBatch = {};
    final List<BatchPreviewItem> items = [];
    for (final String raw in candidates) {
      try {
        final NormalizedUrl norm = normalizeBookmarkUrl(raw);
        if (seenInBatch.contains(norm.normalized)) continue;
        seenInBatch.add(norm.normalized);
        final BookmarkItem? existing = _bookmarks
            .cast<BookmarkItem?>()
            .firstWhere(
              (b) => b?.normalizedUrl == norm.normalized,
              orElse: () => null,
            );
        items.add(
          BatchPreviewItem(
            rawUrl: raw,
            normalizedUrl: norm.normalized,
            domain: norm.domain,
            existingBookmark: existing,
          ),
        );
      } on FormatException catch (e) {
        items.add(BatchPreviewItem(rawUrl: raw, error: e.message));
      }
    }
    return items;
  }

  BatchSaveSummary commitBatch(String rawInput, {required String folderId}) {
    final List<BatchPreviewItem> preview = previewBatch(rawInput);
    int saved = 0;
    int existing = 0;
    int invalid = 0;
    final List<String> newUrls = [];
    for (final BatchPreviewItem item in preview) {
      if (item.isInvalid) {
        invalid += 1;
        continue;
      }
      if (item.isDuplicate) {
        existing += 1;
        continue;
      }
      newUrls.add(item.rawUrl);
      final NormalizedUrl norm = normalizeBookmarkUrl(item.rawUrl);
      final BookmarkItem localItem = BookmarkItem(
        id: _allocTempId('bm'),
        url: item.rawUrl.trim(),
        normalizedUrl: norm.normalized,
        title: fallbackTitleForDomain(norm.domain),
        domain: norm.domain,
        folderId: folderId,
        tags: const [],
        note: '',
        isPinned: false,
        createdAt: now(),
      );
      _bookmarks.insert(0, localItem);
      saved += 1;
    }
    notifyListeners();

    if (newUrls.isNotEmpty && backendService.hasSession) {
      final int? catId = _parseBackendIntId(folderId, 'cat_');
      unawaited(
        backendService
            .batchCreateBookmarks(
              _preferences.backendUrl,
              text: newUrls.join('\n'),
              categoryId: catId,
            )
            .then((_) => syncFromBackend()),
      );
    }

    return BatchSaveSummary(
      savedCount: saved,
      existingCount: existing,
      invalidCount: invalid,
    );
  }

  // ---- Reminders (Synced to Backend) ----

  List<ReminderItem> get upcomingReminders {
    final List<ReminderItem> list = _reminders
        .where((r) => r.status == ReminderStatus.upcoming)
        .toList();
    list.sort((a, b) => a.remindAt.compareTo(b.remindAt));
    return list;
  }

  ReminderItem? activeReminderFor(String bookmarkId) {
    for (final ReminderItem r in _reminders) {
      if (r.bookmarkId == bookmarkId && r.status == ReminderStatus.upcoming) {
        return r;
      }
    }
    return null;
  }

  ReminderItem scheduleReminder({
    required String bookmarkId,
    required DateTime remindAt,
    ReminderChannel? channel,
  }) {
    final ReminderChannel effectiveChannel =
        channel ?? _preferences.preferredChannel;
    final bool acceptedByTelegram =
        effectiveChannel == ReminderChannel.telegram &&
            _preferences.telegramConnected;
    final int existingIdx = _reminders.indexWhere(
      (r) => r.bookmarkId == bookmarkId && r.status == ReminderStatus.upcoming,
    );
    final ReminderItem reminder = ReminderItem(
      id: existingIdx >= 0 ? _reminders[existingIdx].id : _allocTempId('rem'),
      bookmarkId: bookmarkId,
      remindAt: remindAt,
      status: ReminderStatus.upcoming,
      channel: effectiveChannel,
      deliveryAccepted: acceptedByTelegram,
      createdAt: existingIdx >= 0 ? _reminders[existingIdx].createdAt : now(),
    );
    if (existingIdx >= 0) {
      _reminders[existingIdx] = reminder;
    } else {
      _reminders.insert(0, reminder);
    }
    notifyListeners();

    final int? backendBmId = _parseBackendIntId(bookmarkId, 'bm_');
    if (backendBmId != null && backendService.hasSession) {
      final int epoch = remindAt.toUtc().millisecondsSinceEpoch ~/ 1000;
      unawaited(
        backendService
            .scheduleReminder(
              _preferences.backendUrl,
              bookmarkId: backendBmId,
              epoch: epoch,
            )
            .then((_) => syncFromBackend()),
      );
    }
    return reminder;
  }

  void setReminderStatus(String reminderId, ReminderStatus status) {
    final int idx = _reminders.indexWhere((r) => r.id == reminderId);
    if (idx < 0) return;
    final ReminderItem current = _reminders[idx];
    _reminders[idx] = current.copyWith(status: status);
    notifyListeners();

    if (status == ReminderStatus.cancelled) {
      final int? backendBmId = _parseBackendIntId(current.bookmarkId, 'bm_');
      if (backendBmId != null && backendService.hasSession) {
        unawaited(
          backendService.cancelReminder(
            _preferences.backendUrl,
            bookmarkId: backendBmId,
          ),
        );
      }
    }
  }

  void cancelReminderForBookmark(String bookmarkId) {
    bool changed = false;
    for (int i = 0; i < _reminders.length; i++) {
      if (_reminders[i].bookmarkId == bookmarkId &&
          _reminders[i].status == ReminderStatus.upcoming) {
        _reminders[i] =
            _reminders[i].copyWith(status: ReminderStatus.cancelled);
        changed = true;
      }
    }
    if (changed) {
      notifyListeners();
    }
    final int? backendBmId = _parseBackendIntId(bookmarkId, 'bm_');
    if (backendBmId != null && backendService.hasSession) {
      unawaited(
        backendService.cancelReminder(
          _preferences.backendUrl,
          bookmarkId: backendBmId,
        ),
      );
    }
  }

  // ---- Share Message Builder ----

  String buildShareMessage(
    List<BookmarkItem> items, {
    bool includeNotes = false,
  }) {
    final List<String> blocks = [];
    for (int i = 0; i < items.length; i++) {
      final BookmarkItem b = items[i];
      final StringBuffer buf = StringBuffer('${i + 1}. ${b.title}\n${b.url}');
      if (includeNotes && b.note.isNotEmpty) {
        buf.write('\nNote: ${b.note}');
      }
      blocks.add(buf.toString());
    }
    return blocks.join('\n\n');
  }

  Future<String?> createBackendShareLink(
    List<BookmarkItem> items, {
    bool includeNotes = false,
  }) async {
    if (!backendService.hasSession) return null;
    final List<int> ids = items
        .map((b) => _parseBackendIntId(b.id, 'bm_'))
        .whereType<int>()
        .toList();
    if (ids.isEmpty) return null;
    return backendService.createShareLink(
      _preferences.backendUrl,
      bookmarkIds: ids,
      includeNotes: includeNotes,
    );
  }

  // ---- Ask My Library ----

  static const Set<String> _stopwords = {
    'a', 'an', 'and', 'are', 'about', 'did', 'do', 'for', 'from', 'have',
    'how', 'i', 'in', 'is', 'it', 'me', 'my', 'of', 'on', 'or', 'save',
    'saved', 'show', 'that', 'the', 'to', 'what', 'where', 'which', 'with',
  };

  AskLibraryAnswer askLibrary(String question) {
    final List<String> rawTokens = question
        .toLowerCase()
        .split(RegExp(r'[^a-z0-9]+'))
        .where((t) => t.isNotEmpty)
        .toList();
    final List<String> tokens = rawTokens
        .where((t) => t.length > 1 && !_stopwords.contains(t))
        .toList();
    final List<String> terms = tokens.isNotEmpty ? tokens : rawTokens;
    if (terms.isEmpty) {
      return const AskLibraryAnswer(
        modeLabel: 'Library search',
        summary: 'Ask about a topic, tag, folder, or website you saved.',
        matches: [],
      );
    }

    final List<(BookmarkItem, int)> scored = [];
    for (final BookmarkItem b in _bookmarks) {
      int score = 0;
      final String title = b.title.toLowerCase();
      final String domain = b.domain.toLowerCase();
      final String note = b.note.toLowerCase();
      final String path = folderPath(b.folderId).toLowerCase();
      final String tagText = b.tags.join(' ').toLowerCase();
      for (final String term in terms) {
        final String stem = term.endsWith('s') && term.length > 3
            ? term.substring(0, term.length - 1)
            : term;
        if (title.contains(term) || title.contains(stem)) score += 4;
        if (tagText.contains(term) || tagText.contains(stem)) score += 4;
        if (path.contains(term) || path.contains(stem)) score += 3;
        if (note.contains(term) || note.contains(stem)) score += 2;
        if (domain.contains(term) || domain.contains(stem)) score += 2;
      }
      if (score > 0) scored.add((b, score));
    }
    scored.sort((a, b) {
      final int cmp = b.$2.compareTo(a.$2);
      return cmp != 0 ? cmp : b.$1.createdAt.compareTo(a.$1.createdAt);
    });
    final List<BookmarkItem> matches =
        scored.take(8).map((e) => e.$1).toList(growable: false);
    if (matches.isEmpty) {
      return AskLibraryAnswer(
        modeLabel: 'Library search',
        summary: 'No saved bookmarks matched "${question.trim()}".',
        matches: const [],
      );
    }
    return AskLibraryAnswer(
      modeLabel: 'Library search',
      summary:
          'Found ${matches.length} saved bookmark${matches.length == 1 ? '' : 's'} matching your library search:',
      matches: matches,
    );
  }

  // ---- Recommendations ----

  List<RecommendationEntry> recommendations({int limit = 10}) {
    final Set<String> hidden = _preferences.hiddenRecommendationIds.toSet();
    final List<BookmarkItem> candidates =
        _bookmarks.where((b) => !hidden.contains(b.id)).toList();

    if (!_preferences.personalizationEnabled) {
      candidates.sort((a, b) => b.createdAt.compareTo(a.createdAt));
      return candidates
          .take(limit)
          .map(
            (b) => RecommendationEntry(
              bookmark: b,
              reason: 'Recently saved in ${folderPath(b.folderId)}',
              score: 1,
            ),
          )
          .toList(growable: false);
    }

    final Map<String, int> pinnedTagCounts = {};
    final Set<String> pinnedFolderIds =
        _folders.where((f) => f.isPinned).map((f) => f.id).toSet();
    for (final BookmarkItem b in _bookmarks) {
      if (b.isPinned) {
        for (final String tag in b.tags) {
          final String key = tag.toLowerCase();
          pinnedTagCounts[key] = (pinnedTagCounts[key] ?? 0) + 1;
        }
      }
    }

    final List<RecommendationEntry> ranked = [];
    for (final BookmarkItem b in candidates) {
      int score = 0;
      String? topReason;
      for (final String tag in b.tags) {
        final String key = tag.toLowerCase();
        final int boost = _preferences.boostedTags[key] ?? 0;
        if (boost > 0) {
          score += boost * 5;
          topReason ??= 'Because you asked for more #$tag links';
        }
      }
      final int fBoost = _preferences.boostedFolderIds[b.folderId] ?? 0;
      if (fBoost > 0) {
        score += fBoost * 4;
        topReason ??= 'Because you liked links in ${folderPath(b.folderId)}';
      }
      for (final String tag in b.tags) {
        final String key = tag.toLowerCase();
        final int pinCount = pinnedTagCounts[key] ?? 0;
        if (pinCount > 0 && !b.isPinned) {
          score += pinCount * 4;
          topReason ??= pinCount >= 2
              ? 'Because you pinned $pinCount $tag links'
              : 'Because you pinned a $tag link';
        }
      }
      if (pinnedFolderIds.contains(b.folderId) && !b.isPinned) {
        score += 3;
        topReason ??= 'From your pinned folder ${folderPath(b.folderId)}';
      }
      if (b.lastOpenedAt != null) {
        score += 2;
        topReason ??= 'Because you recently revisited this link';
      }
      if (score == 0) {
        score = 1;
        topReason = 'Saved in ${folderPath(b.folderId)}';
      }
      ranked.add(
        RecommendationEntry(
          bookmark: b,
          reason: topReason ?? 'Saved in ${folderPath(b.folderId)}',
          score: score,
        ),
      );
    }
    ranked.sort((a, b) {
      final int cmp = b.score.compareTo(a.score);
      return cmp != 0
          ? cmp
          : b.bookmark.createdAt.compareTo(a.bookmark.createdAt);
    });
    return ranked.take(limit).toList(growable: false);
  }

  void hideRecommendation(String bookmarkId) {
    if (_preferences.hiddenRecommendationIds.contains(bookmarkId)) return;
    _preferences = _preferences.copyWith(
      hiddenRecommendationIds: [
        ..._preferences.hiddenRecommendationIds,
        bookmarkId,
      ],
    );
    _persistSessionAndPrefs();
    notifyListeners();
  }

  void boostRecommendation(BookmarkItem bookmark) {
    final Map<String, int> nextTags =
        Map<String, int>.from(_preferences.boostedTags);
    for (final String tag in bookmark.tags) {
      final String key = tag.toLowerCase();
      nextTags[key] = (nextTags[key] ?? 0) + 1;
    }
    final Map<String, int> nextFolders =
        Map<String, int>.from(_preferences.boostedFolderIds);
    nextFolders[bookmark.folderId] = (nextFolders[bookmark.folderId] ?? 0) + 1;
    _preferences = _preferences.copyWith(
      boostedTags: nextTags,
      boostedFolderIds: nextFolders,
    );
    _persistSessionAndPrefs();
    notifyListeners();
  }

  void resetRecommendationFeedback() {
    _preferences = _preferences.copyWith(
      hiddenRecommendationIds: const [],
      boostedTags: const {},
      boostedFolderIds: const {},
    );
    _persistSessionAndPrefs();
    notifyListeners();
  }

  // ---- Preferences & Auth / Backend Status ----

  void updatePreferences({
    String? timezone,
    ReminderChannel? preferredChannel,
    bool? personalizationEnabled,
    String? backendUrl,
  }) {
    _preferences = _preferences.copyWith(
      timezone: timezone,
      preferredChannel: preferredChannel,
      personalizationEnabled: personalizationEnabled,
      backendUrl: backendUrl,
    );
    _persistSessionAndPrefs();
    notifyListeners();

    if (timezone != null && timezone.isNotEmpty && backendService.hasSession) {
      unawaited(
        backendService.updateTimezone(_preferences.backendUrl, timezone),
      );
    }
  }

  Future<BackendStatusResult> refreshBackendStatus() async {
    final BackendStatusResult result =
        await backendService.checkStatus(_preferences.backendUrl);
    _preferences = _preferences.copyWith(
      accountUsername: result.authenticated ? result.username : null,
      telegramConnected: result.telegramConnected,
      telegramUsername: result.telegramUsername,
      telegramStatusMessage: result.message,
    );
    await _persistSessionAndPrefs();
    notifyListeners();
    return result;
  }

  Future<BackendStatusResult> signInBackend({
    required String username,
    required String password,
  }) async {
    final BackendStatusResult result = await backendService.signIn(
      _preferences.backendUrl,
      username: username,
      password: password,
    );
    _preferences = _preferences.copyWith(
      accountUsername: result.authenticated ? result.username : null,
      telegramConnected: result.telegramConnected,
      telegramUsername: result.telegramUsername,
      telegramStatusMessage: result.message,
      authWelcomeDismissed:
          result.authenticated ? true : _preferences.authWelcomeDismissed,
    );
    await _persistSessionAndPrefs();
    notifyListeners();
    if (result.authenticated) {
      await syncFromBackend();
    }
    return result;
  }

  Future<EmailSignupChallenge> startEmailSignup({
    required String email,
    required String password,
  }) {
    return backendService.startEmailSignup(
      _preferences.backendUrl,
      email: email,
      password: password,
    );
  }

  Future<EmailSignupChallenge> resendEmailSignup(String attemptToken) {
    return backendService.resendEmailSignup(
      _preferences.backendUrl,
      attemptToken: attemptToken,
    );
  }

  Future<BackendStatusResult> verifyEmailSignup({
    required String attemptToken,
    required String code,
  }) async {
    final BackendStatusResult result = await backendService.verifyEmailSignup(
      _preferences.backendUrl,
      attemptToken: attemptToken,
      code: code,
    );
    if (result.authenticated) {
      _preferences = _preferences.copyWith(
        accountUsername: result.username,
        telegramConnected: result.telegramConnected,
        telegramUsername: result.telegramUsername,
        telegramStatusMessage: result.message,
        authWelcomeDismissed: true,
      );
      await _persistSessionAndPrefs();
      notifyListeners();
      await syncFromBackend();
    }
    return result;
  }

  void setAuthWelcomeDismissed(bool dismissed) {
    _preferences = _preferences.copyWith(authWelcomeDismissed: dismissed);
    _persistSessionAndPrefs();
    notifyListeners();
  }

  void setOnboardingCompleted(bool completed) {
    _preferences = _preferences.copyWith(hasCompletedOnboarding: completed);
    _persistSessionAndPrefs();
    notifyListeners();
  }

  void saveOnboardingProfile({
    String? role,
    List<String> purposes = const [],
    List<String> hobbies = const [],
    List<String> favorites = const [],
  }) {
    final Map<String, int> nextTags =
        Map<String, int>.from(_preferences.boostedTags);
    for (final String item in [...hobbies, ...favorites, ...purposes]) {
      final String key = item.trim().toLowerCase().split(' ').first;
      if (key.isNotEmpty) {
        nextTags[key] = (nextTags[key] ?? 0) + 1;
      }
    }
    _preferences = _preferences.copyWith(
      hasCompletedOnboarding: true,
      userRole: role,
      usagePurposes: List<String>.from(purposes),
      userHobbies: List<String>.from(hobbies),
      userFavorites: List<String>.from(favorites),
      boostedTags: nextTags,
    );
    _persistSessionAndPrefs();
    notifyListeners();
  }

  Future<TelegramLinkChallenge> requestTelegramLink() {
    return backendService.requestTelegramLink(_preferences.backendUrl);
  }

  Future<void> disconnectBackendAndTelegram({
    bool returnToWelcome = false,
  }) async {
    await backendService.signOut(_preferences.backendUrl);
    _folders = [];
    _bookmarks = [];
    _reminders = [];
    _syncError = null;
    _preferences = _preferences.copyWith(
      accountUsername: null,
      telegramConnected: false,
      telegramUsername: null,
      telegramStatusMessage: 'Sign in to sync your Smart Bookmark library',
      preferredChannel: ReminderChannel.local,
      authWelcomeDismissed:
          returnToWelcome ? false : _preferences.authWelcomeDismissed,
    );
    await _persistSessionAndPrefs();
    notifyListeners();
  }
}
