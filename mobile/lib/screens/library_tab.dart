import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/animated_folder_stack.dart';
import '../widgets/app_motion.dart';
import '../widgets/folder_front.dart';
import '../widgets/folder_paper_route.dart';
import '../widgets/paginated_bookmark_grid.dart';
import '../widgets/skeleton_loading.dart';
import '../widgets/ui_kit.dart';
import 'auth_screens.dart';
import 'bookmark_detail_screen.dart';
import 'folder_detail_screen.dart';

class LibraryTab extends StatefulWidget {
  const LibraryTab({
    super.key,
    required this.store,
    this.folderScrollController,
  });

  final LibraryStore store;
  final ScrollController? folderScrollController;

  @override
  State<LibraryTab> createState() => _LibraryTabState();
}

class _LibraryTabState extends State<LibraryTab> {
  final TextEditingController _searchController = TextEditingController();
  late final ScrollController _drawerScrollController;
  late final bool _ownsScrollController;
  LibraryFilter _activeFilter = LibraryFilter.all;
  bool _filterForward = true;
  String _query = '';

  @override
  void initState() {
    super.initState();
    if (widget.folderScrollController != null) {
      _drawerScrollController = widget.folderScrollController!;
      _ownsScrollController = false;
    } else {
      _drawerScrollController = ScrollController();
      _ownsScrollController = true;
    }
  }

  @override
  void dispose() {
    _searchController.dispose();
    if (_ownsScrollController) {
      _drawerScrollController.dispose();
    }
    super.dispose();
  }

  void _resetDrawerScroll() {
    if (_drawerScrollController.hasClients) {
      _drawerScrollController.jumpTo(0);
    }
  }

  void _openFolder(FolderItem folder, [Rect? sourceRect]) {
    Navigator.of(context).push(
      FolderPaperPageRoute<void>(
        folderColor: folder.color,
        sourceRect: sourceRect,
        builder: (_) => FolderDetailScreen(
          store: widget.store,
          folderId: folder.id,
        ),
      ),
    );
  }

  void _openBookmark(BookmarkItem bookmark) {
    widget.store.recordBookmarkOpened(bookmark.id);
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => BookmarkDetailScreen(
          store: widget.store,
          bookmarkId: bookmark.id,
        ),
      ),
    );
  }

  Widget _buildFolderStack(List<FolderItem> folders) {
    if (widget.store.isSyncing && folders.isEmpty) {
      return Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 108),
        child: Column(
          children: [
            for (int i = 0; i < 5; i++) ...[
              const ShimmerBox(
                width: double.infinity,
                height: 76,
                borderRadius: BorderRadius.all(Radius.circular(22)),
              ),
              const SizedBox(height: 10),
            ],
          ],
        ),
      );
    }
    if (folders.isEmpty) {
      final bool signedIn = widget.store.isAuthenticated;
      return SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 12, 20, 108),
        child: Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: Colors.white.withValues(alpha: 0.90),
            borderRadius: BorderRadius.circular(20),
            border: Border.all(
              color: Colors.black.withValues(alpha: 0.06),
            ),
            boxShadow: const [
              BoxShadow(
                color: Color(0x0E000000),
                blurRadius: 14,
                offset: Offset(0, 4),
              ),
            ],
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                signedIn
                    ? (widget.store.syncError ?? 'Your library is empty')
                    : 'Sign in to sync your library',
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w700,
                  color: kNearBlack,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                signedIn
                    ? 'Save links from the Add tab or @ThavireakBookmarkBot, then tap Sync.'
                    : 'Log in with your Smart Bookmark account to load your real folders, bookmarks, and reminders.',
                style: const TextStyle(
                  fontSize: 13.5,
                  height: 1.4,
                  color: kMutedInk,
                ),
              ),
              const SizedBox(height: 14),
              AppActionButton(
                label: signedIn ? 'Sync now' : 'Sign in',
                primary: true,
                compact: true,
                onPressed: () {
                  if (signedIn) {
                    widget.store.syncFromBackend();
                  } else {
                    Navigator.of(context).push(
                      smoothPageRoute<void>(
                        AuthWelcomeScreen(
                          store: widget.store,
                          isModalRoute: true,
                        ),
                      ),
                    );
                  }
                },
              ),
            ],
          ),
        ),
      );
    }
    return AnimatedFolderStack(
      folders: folders,
      controller: _drawerScrollController,
      linkCountBuilder: (FolderItem f) =>
          widget.store.subtreeBookmarkCount(f.id),
      subfolderCountBuilder: (FolderItem f) =>
          widget.store.immediateSubfolderCount(f.id),
      onFolderTap: _openFolder,
    );
  }

  /// Inline 3D stacked pastel folder section used in Pinned and Search views.
  Widget _buildInline3DFolders(BuildContext context, List<FolderItem> folders) {
    final TextScaler textScaler = MediaQuery.textScalerOf(context);
    final double upperLineHeight = textScaler.scale(15.0);
    final double lowerLineHeight = textScaler.scale(21.0);
    final double step = math
        .max(72.0, (18.0 + upperLineHeight + 2.0 + lowerLineHeight + 16.0))
        .ceilToDouble();
    const double overlap = 32.0;
    final double frontHeight = step + overlap;
    final double rightColumnWidth =
        math.max(48.0, textScaler.scale(48.0)).ceilToDouble();
    final double stackHeight =
        (folders.length - 1) * step + frontHeight + 12.0;

    return SizedBox(
      height: stackHeight,
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          for (int i = 0; i < folders.length; i++)
            Builder(
              builder: (BuildContext itemContext) {
                final FolderItem folder = folders[i];
                final bool isLast = i == folders.length - 1;
                final double depthFrac = folders.length <= 1
                    ? 1.0
                    : (i / (folders.length - 1)).clamp(0.0, 1.0);
                final double depthScale = 0.955 + depthFrac * 0.045;
                final double tiltX = (1.0 - depthFrac) * 0.05;
                final Matrix4 transform = Matrix4.identity()
                  ..setEntry(3, 2, 0.0012)
                  ..rotateX(tiltX)
                  ..scaleByDouble(depthScale, depthScale, 1.0, 1.0);

                return Positioned(
                  key: ValueKey<String>('inline_${folder.id}'),
                  top: i * step + 4.0,
                  left: 0,
                  right: 0,
                  height: frontHeight,
                  child: Transform(
                    alignment: Alignment.topCenter,
                    transform: transform,
                    child: FolderFront(
                      name: folder.name,
                      linkCount: widget.store.subtreeBookmarkCount(folder.id),
                      subfolderCount:
                          widget.store.immediateSubfolderCount(folder.id),
                      color: folder.color,
                      isLast: isLast,
                      rightColumnWidth: rightColumnWidth,
                      onTap: () {
                        Rect? rect;
                        final RenderObject? ro = itemContext.findRenderObject();
                        if (ro is RenderBox && ro.hasSize) {
                          rect = ro.localToGlobal(Offset.zero) & ro.size;
                        }
                        _openFolder(folder, rect);
                      },
                    ),
                  ),
                );
              },
            ),
        ],
      ),
    );
  }

  Widget _buildSearchResults(BuildContext context, SearchResults results) {
    if (results.isEmpty) {
      return const Padding(
        padding: EdgeInsets.symmetric(horizontal: 20, vertical: 16),
        child: Text(
          'No matching folders or bookmarks.',
          style: TextStyle(fontSize: 15, color: kMutedInk),
        ),
      );
    }
    return PaginatedBookmarkScrollView(
      store: widget.store,
      bookmarks: results.bookmarks,
      resetKey: 'search:${_query.trim()}',
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 108),
      gridHorizontalInset: 4,
      header: results.folders.isNotEmpty
          ? Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _buildInline3DFolders(context, results.folders),
                const SizedBox(height: 16),
              ],
            )
          : null,
      onTap: _openBookmark,
    );
  }

  Widget _buildRecentList() {
    final List<BookmarkItem> recent = widget.store.recentBookmarks;
    if (recent.isEmpty) {
      return const Padding(
        padding: EdgeInsets.symmetric(horizontal: 20, vertical: 16),
        child: Text(
          'No bookmarks yet.',
          style: TextStyle(fontSize: 15, color: kMutedInk),
        ),
      );
    }
    return PaginatedBookmarkScrollView(
      store: widget.store,
      bookmarks: recent,
      resetKey: 'recent',
      padding: const EdgeInsets.fromLTRB(20, 4, 20, 108),
      onTap: _openBookmark,
    );
  }

  Widget _buildPinnedView(BuildContext context) {
    final List<FolderItem> pinnedFolders = widget.store.pinnedFolders;
    final List<BookmarkItem> pinnedBookmarks = widget.store.pinnedBookmarks;
    if (pinnedFolders.isEmpty && pinnedBookmarks.isEmpty) {
      return const Padding(
        padding: EdgeInsets.symmetric(horizontal: 20, vertical: 16),
        child: Text(
          'No pinned folders or bookmarks yet.',
          style: TextStyle(fontSize: 15, color: kMutedInk),
        ),
      );
    }
    return PaginatedBookmarkScrollView(
      store: widget.store,
      bookmarks: pinnedBookmarks,
      resetKey: 'pinned',
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 108),
      gridHorizontalInset: 4,
      header: pinnedFolders.isNotEmpty
          ? Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _buildInline3DFolders(context, pinnedFolders),
                const SizedBox(height: 18),
              ],
            )
          : null,
      onTap: _openBookmark,
    );
  }

  @override
  Widget build(BuildContext context) {
    final TextScaler textScaler = MediaQuery.textScalerOf(context);
    final double searchHeight =
        math.max(44.0, textScaler.scale(24.0) + 20.0).ceilToDouble();
    final OutlineInputBorder searchBorder = OutlineInputBorder(
      borderRadius: BorderRadius.circular(searchHeight / 2),
      borderSide: const BorderSide(color: kNearBlack, width: 1.5),
    );
    final bool isSearching = _query.trim().isNotEmpty;

    return GestureDetector(
      behavior: HitTestBehavior.translucent,
      onTap: () => FocusScope.of(context).unfocus(),
      child: AnimatedBuilder(
        animation: widget.store,
        builder: (context, _) {
          final List<FolderItem> rootFolders = widget.store.rootFolders;

          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Steady header: wordmark, heading, search field, and filters
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 14, 20, 0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Smart Bookmark',
                      style: TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w700,
                        height: 1.2,
                        color: kNearBlack,
                      ),
                    ),
                    const SizedBox(height: 14),
                    Row(
                      children: [
                        const Expanded(
                          child: Text(
                            'Your library',
                            style: TextStyle(
                              fontSize: 34,
                              fontWeight: FontWeight.w700,
                              height: 1.12,
                              letterSpacing: -0.5,
                              color: kNearBlack,
                            ),
                          ),
                        ),
                        if (widget.store.isAuthenticated)
                          IconButton(
                            onPressed: widget.store.isSyncing
                                ? null
                                : () => widget.store.syncFromBackend(),
                            tooltip: 'Sync library',
                            icon: widget.store.isSyncing
                                ? const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: kNearBlack,
                                    ),
                                  )
                                : const Icon(
                                    Icons.refresh_rounded,
                                    size: 22,
                                    color: kNearBlack,
                                  ),
                          ),
                      ],
                    ),
                    const SizedBox(height: 18),
                    SizedBox(
                      height: searchHeight,
                      child: TextField(
                        controller: _searchController,
                        onChanged: (value) {
                          setState(() => _query = value);
                          _resetDrawerScroll();
                        },
                        textAlignVertical: TextAlignVertical.center,
                        style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w400,
                          color: kNearBlack,
                        ),
                        cursorColor: kNearBlack,
                        decoration: InputDecoration(
                          hintText: 'Search bookmarks',
                          hintStyle: const TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.w400,
                            color: Color(0xFF333333),
                          ),
                          filled: false,
                          isDense: true,
                          contentPadding: const EdgeInsets.symmetric(
                            horizontal: 16,
                            vertical: 10,
                          ),
                          border: searchBorder,
                          enabledBorder: searchBorder,
                          focusedBorder: searchBorder,
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                    Row(
                      children: [
                        for (int i = 0; i < LibraryFilter.values.length; i++) ...[
                          if (i > 0) const SizedBox(width: 22),
                          Semantics(
                            button: true,
                            selected: _activeFilter == LibraryFilter.values[i],
                            child: GestureDetector(
                              behavior: HitTestBehavior.opaque,
                              onTap: () {
                                final LibraryFilter next =
                                    LibraryFilter.values[i];
                                setState(() {
                                  _filterForward =
                                      next.index >= _activeFilter.index;
                                  _activeFilter = next;
                                });
                                _resetDrawerScroll();
                              },
                              child: Padding(
                                padding:
                                    const EdgeInsets.symmetric(vertical: 4),
                                child: Text(
                                  LibraryFilter.values[i].label,
                                  style: TextStyle(
                                    fontSize: 15,
                                    fontWeight: _activeFilter ==
                                            LibraryFilter.values[i]
                                        ? FontWeight.w700
                                        : FontWeight.w400,
                                    color: kNearBlack,
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ],
                        const Spacer(),
                        if (!isSearching &&
                            _activeFilter == LibraryFilter.all &&
                            rootFolders.length > kMaxVisibleFolders)
                          AnimatedBuilder(
                            animation: _drawerScrollController,
                            builder: (context, _) {
                              final int maxExtra =
                                  rootFolders.length - kMaxVisibleFolders;
                              double progress = 0.0;
                              if (_drawerScrollController.hasClients &&
                                  _drawerScrollController
                                          .position.maxScrollExtent >
                                      0) {
                                progress = (_drawerScrollController.offset /
                                        _drawerScrollController
                                            .position.maxScrollExtent)
                                    .clamp(0.0, 1.0);
                              }
                              final int start =
                                  (progress * maxExtra).round().clamp(0, maxExtra) +
                                      1;
                              final int end = math.min(
                                rootFolders.length,
                                start + kMaxVisibleFolders - 1,
                              );
                              return Text(
                                '$start–$end of ${rootFolders.length}',
                                style: const TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w500,
                                  color: kMutedInk,
                                ),
                              );
                            },
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 16),
              // Only the folder / content area scrolls, with smooth filter come-in/out
              Expanded(
                child: DirectionalSlideSwitcher(
                  forward: _filterForward,
                  duration: const Duration(milliseconds: 260),
                  child: isSearching
                      ? KeyedSubtree(
                          key: const ValueKey<String>('lib_search'),
                          child: _buildSearchResults(
                            context,
                            widget.store.search(_query),
                          ),
                        )
                      : switch (_activeFilter) {
                          LibraryFilter.all => KeyedSubtree(
                              key: const ValueKey<String>('lib_all'),
                              child: _buildFolderStack(rootFolders),
                            ),
                          LibraryFilter.recent => KeyedSubtree(
                              key: const ValueKey<String>('lib_recent'),
                              child: _buildRecentList(),
                            ),
                          LibraryFilter.pinned => KeyedSubtree(
                              key: const ValueKey<String>('lib_pinned'),
                              child: _buildPinnedView(context),
                            ),
                        },
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}
