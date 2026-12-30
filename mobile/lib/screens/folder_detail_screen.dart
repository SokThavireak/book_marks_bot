import 'dart:async';
import 'dart:math' as math;
import 'dart:ui';

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';

import '../data/library_store.dart';
import '../models/bookmark_models.dart';
import '../widgets/animated_folder_stack.dart';
import '../widgets/folder_front.dart';
import '../widgets/folder_paper_route.dart';
import '../widgets/paginated_bookmark_grid.dart';
import '../widgets/ui_kit.dart';
import 'bookmark_detail_screen.dart';
import 'new_folder_screen.dart';
import 'save_link_screen.dart';
import 'share_links_screen.dart';

class FolderDetailScreen extends StatefulWidget {
  const FolderDetailScreen({
    super.key,
    required this.store,
    required this.folderId,
  });

  final LibraryStore store;
  final String folderId;

  @override
  State<FolderDetailScreen> createState() => _FolderDetailScreenState();
}

class _FolderDetailScreenState extends State<FolderDetailScreen> {
  final Set<String> _selectedFolderIds = <String>{};
  final Set<String> _selectedBookmarkIds = <String>{};
  String? _peekedSubfolderId;
  Timer? _peekClearTimer;

  @override
  void dispose() {
    _peekClearTimer?.cancel();
    super.dispose();
  }

  void _setPeekedSubfolder(String? id, {Duration? autoClearAfter}) {
    _peekClearTimer?.cancel();
    if (_peekedSubfolderId != id) {
      setState(() => _peekedSubfolderId = id);
    }
    if (id != null && autoClearAfter != null) {
      _peekClearTimer = Timer(autoClearAfter, () {
        if (mounted && _peekedSubfolderId == id) {
          setState(() => _peekedSubfolderId = null);
        }
      });
    }
  }

  String? _subfolderIdAtY(
    double localY,
    double step,
    List<FolderItem> subfolders,
  ) {
    if (subfolders.isEmpty || step <= 0) return null;
    final double adjustedY = localY - 4.0;
    if (adjustedY < 0) return null;
    final int idx = (adjustedY / step).floor().clamp(0, subfolders.length - 1);
    return subfolders[idx].id;
  }

  bool get _isSelecting =>
      _selectedFolderIds.isNotEmpty || _selectedBookmarkIds.isNotEmpty;

  int get _selectedCount =>
      _selectedFolderIds.length + _selectedBookmarkIds.length;

  void _clearSelection() {
    if (_isSelecting) {
      setState(() {
        _selectedFolderIds.clear();
        _selectedBookmarkIds.clear();
      });
    }
  }

  void _toggleFolderSelection(String id) {
    setState(() {
      if (_selectedFolderIds.contains(id)) {
        _selectedFolderIds.remove(id);
      } else {
        _selectedFolderIds.add(id);
      }
    });
  }

  void _toggleBookmarkSelection(String id) {
    setState(() {
      if (_selectedBookmarkIds.contains(id)) {
        _selectedBookmarkIds.remove(id);
      } else {
        _selectedBookmarkIds.add(id);
      }
    });
  }

  Color _subfolderVisualColor(FolderItem parent, FolderItem child, int index) {
    if (child.colorValue != parent.colorValue) {
      return child.color;
    }
    final int parentIdx = kFolderPalette.indexOf(parent.colorValue);
    final int offset = parentIdx >= 0 ? parentIdx + index + 1 : index;
    return Color(kFolderPalette[offset % kFolderPalette.length]);
  }

  Future<void> _renameSelected() async {
    if (_selectedFolderIds.length == 1 && _selectedBookmarkIds.isEmpty) {
      final FolderItem? target =
          widget.store.folderById(_selectedFolderIds.first);
      if (target != null) {
        await _showRenameFolderDialog(target);
      }
      return;
    }
    if (_selectedBookmarkIds.length == 1 && _selectedFolderIds.isEmpty) {
      final BookmarkItem? target =
          widget.store.bookmarkById(_selectedBookmarkIds.first);
      if (target != null) {
        await _showRenameBookmarkDialog(target);
      }
    }
  }

  Future<void> _showRenameFolderDialog(FolderItem folder) async {
    final TextEditingController controller =
        TextEditingController(text: folder.name);
    String? error;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => AlertDialog(
          backgroundColor: kWarmBackground,
          title: const Text('Rename folder'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              TextField(
                controller: controller,
                autofocus: true,
                decoration: appInputDecoration(hint: 'Folder name'),
              ),
              if (error != null) ...[
                const SizedBox(height: 8),
                Text(
                  error!,
                  style: const TextStyle(fontSize: 13, color: Color(0xFFB72E32)),
                ),
              ],
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(),
              child: const Text('Cancel', style: TextStyle(color: kNearBlack)),
            ),
            TextButton(
              onPressed: () {
                try {
                  widget.store.renameFolder(folder.id, controller.text);
                  Navigator.of(dialogContext).pop();
                  _clearSelection();
                  showAppSnackBar(context, 'Folder renamed');
                } on FormatException catch (e) {
                  setDialogState(() => error = e.message);
                }
              },
              child: const Text(
                'Save',
                style: TextStyle(color: kNearBlack, fontWeight: FontWeight.w700),
              ),
            ),
          ],
        ),
      ),
    );
    controller.dispose();
  }

  Future<void> _showRenameBookmarkDialog(BookmarkItem bookmark) async {
    final TextEditingController controller =
        TextEditingController(text: bookmark.title);
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        backgroundColor: kWarmBackground,
        title: const Text('Rename bookmark'),
        content: TextField(
          controller: controller,
          autofocus: true,
          decoration: appInputDecoration(hint: 'Bookmark title'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: const Text('Cancel', style: TextStyle(color: kNearBlack)),
          ),
          TextButton(
            onPressed: () {
              widget.store.updateBookmark(
                bookmark.id,
                url: bookmark.url,
                title: controller.text,
                folderId: bookmark.folderId,
                tags: bookmark.tags,
                note: bookmark.note,
              );
              Navigator.of(dialogContext).pop();
              _clearSelection();
              showAppSnackBar(context, 'Bookmark renamed');
            },
            child: const Text(
              'Save',
              style: TextStyle(color: kNearBlack, fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
    controller.dispose();
  }

  Future<void> _moveSelected() async {
    final List<FolderItem> validTargets = widget.store.folders.where((f) {
      if (_selectedFolderIds.contains(f.id)) return false;
      for (final String fid in _selectedFolderIds) {
        if (!widget.store.canMoveFolder(fid, f.id)) return false;
      }
      return true;
    }).toList();

    final bool canMoveToTopLevel = _selectedBookmarkIds.isEmpty;
    String? selectedTarget = canMoveToTopLevel
        ? null
        : (validTargets.isNotEmpty ? validTargets.first.id : null);

    await showDialog<void>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => AlertDialog(
          backgroundColor: kWarmBackground,
          title: Text('Move $_selectedCount item${_selectedCount == 1 ? '' : 's'}'),
          content: SizedBox(
            width: double.maxFinite,
            child: ListView(
              shrinkWrap: true,
              children: [
                if (canMoveToTopLevel)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(
                      'Top level (Library)',
                      style: TextStyle(
                        fontWeight: selectedTarget == null
                            ? FontWeight.w700
                            : FontWeight.w400,
                      ),
                    ),
                    onTap: () => setDialogState(() => selectedTarget = null),
                  ),
                for (final FolderItem target in validTargets)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(
                      widget.store.folderPath(target.id),
                      style: TextStyle(
                        fontWeight: selectedTarget == target.id
                            ? FontWeight.w700
                            : FontWeight.w400,
                      ),
                    ),
                    onTap: () =>
                        setDialogState(() => selectedTarget = target.id),
                  ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(),
              child: const Text('Cancel', style: TextStyle(color: kNearBlack)),
            ),
            TextButton(
              onPressed: () {
                for (final String fid in List<String>.from(_selectedFolderIds)) {
                  widget.store.moveFolder(fid, selectedTarget);
                }
                if (selectedTarget != null) {
                  for (final String bid
                      in List<String>.from(_selectedBookmarkIds)) {
                    widget.store.moveBookmark(bid, selectedTarget!);
                  }
                }
                Navigator.of(dialogContext).pop();
                _clearSelection();
                showAppSnackBar(context, 'Moved selected items');
              },
              child: const Text(
                'Move',
                style: TextStyle(color: kNearBlack, fontWeight: FontWeight.w700),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _togglePinSelected() {
    bool allPinned = true;
    for (final String fid in _selectedFolderIds) {
      if (!(widget.store.folderById(fid)?.isPinned ?? false)) {
        allPinned = false;
      }
    }
    for (final String bid in _selectedBookmarkIds) {
      if (!(widget.store.bookmarkById(bid)?.isPinned ?? false)) {
        allPinned = false;
      }
    }
    for (final String fid in _selectedFolderIds) {
      final FolderItem? f = widget.store.folderById(fid);
      if (f != null && f.isPinned == allPinned) {
        widget.store.togglePinFolder(fid);
      }
    }
    for (final String bid in _selectedBookmarkIds) {
      final BookmarkItem? b = widget.store.bookmarkById(bid);
      if (b != null && b.isPinned == allPinned) {
        widget.store.togglePinBookmark(bid);
      }
    }
    _clearSelection();
    showAppSnackBar(
      context,
      allPinned ? 'Removed from Pinned' : 'Pinned selected items',
    );
  }

  Future<void> _confirmDeleteSelected() async {
    final int fCount = _selectedFolderIds.length;
    final int bCount = _selectedBookmarkIds.length;
    final List<String> parts = [];
    if (fCount > 0) parts.add('$fCount folder${fCount == 1 ? '' : 's'}');
    if (bCount > 0) parts.add('$bCount bookmark${bCount == 1 ? '' : 's'}');

    final bool? confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        backgroundColor: kWarmBackground,
        title: const Text('Delete selected?'),
        content: Text(
          'Permanently delete ${parts.join(' and ')} (including any items inside selected folders)?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('Cancel', style: TextStyle(color: kNearBlack)),
          ),
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text(
              'Delete',
              style: TextStyle(
                color: Color(0xFFB72E32),
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
    if (confirmed == true && mounted) {
      for (final String fid in List<String>.from(_selectedFolderIds)) {
        widget.store.deleteFolder(fid);
      }
      for (final String bid in List<String>.from(_selectedBookmarkIds)) {
        widget.store.deleteBookmark(bid);
      }
      _clearSelection();
      showAppSnackBar(context, 'Deleted selected items');
    }
  }

  void _shareSelectedLinks(FolderItem parent) {
    final Set<String> idsToShare = Set<String>.from(_selectedBookmarkIds);
    for (final String fid in _selectedFolderIds) {
      for (final BookmarkItem b
          in widget.store.bookmarksInFolder(fid, includeSubtree: true)) {
        idsToShare.add(b.id);
      }
    }
    _clearSelection();
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ShareLinksScreen(
          store: widget.store,
          initialFolderId: parent.id,
          initialSelectedBookmarkIds: idsToShare,
        ),
      ),
    );
  }

  Widget _build3DSubfolderStack(
    BuildContext context,
    FolderItem parent,
    List<FolderItem> subfolders,
  ) {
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
    final bool reduceMotion = MediaQuery.disableAnimationsOf(context);
    final int peekedIndex = (_peekedSubfolderId == null || _isSelecting)
        ? -1
        : subfolders.indexWhere((f) => f.id == _peekedSubfolderId);
    final double extraPeekSpace = peekedIndex >= 0 ? 34.0 : 0.0;
    final double stackHeight =
        (subfolders.length - 1) * step + frontHeight + 16.0 + extraPeekSpace;

    return MouseRegion(
      onExit: (_) => _setPeekedSubfolder(null),
      child: Listener(
        behavior: HitTestBehavior.translucent,
        onPointerHover: (PointerHoverEvent e) {
          if (_isSelecting) return;
          _setPeekedSubfolder(
            _subfolderIdAtY(e.localPosition.dy, step, subfolders),
          );
        },
        onPointerSignal: (PointerSignalEvent e) {
          if (_isSelecting || e is! PointerScrollEvent) return;
          _setPeekedSubfolder(
            _subfolderIdAtY(e.localPosition.dy, step, subfolders),
            autoClearAfter: const Duration(milliseconds: 1200),
          );
        },
        onPointerDown: (PointerDownEvent e) {
          if (_isSelecting) return;
          _setPeekedSubfolder(
            _subfolderIdAtY(e.localPosition.dy, step, subfolders),
          );
        },
        onPointerMove: (PointerMoveEvent e) {
          if (_isSelecting) return;
          _setPeekedSubfolder(
            _subfolderIdAtY(e.localPosition.dy, step, subfolders),
          );
        },
        onPointerUp: (PointerUpEvent e) {
          if (e.kind != PointerDeviceKind.mouse) {
            _setPeekedSubfolder(
              _peekedSubfolderId,
              autoClearAfter: const Duration(milliseconds: 900),
            );
          }
        },
        onPointerCancel: (_) => _setPeekedSubfolder(null),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 220),
          curve: Curves.easeOutCubic,
          height: stackHeight,
          child: Stack(
            clipBehavior: Clip.none,
            children: [
              for (int i = 0; i < subfolders.length; i++)
                Builder(
                  builder: (BuildContext subContext) {
                    final FolderItem child = subfolders[i];
                    final Color visualColor =
                        _subfolderVisualColor(parent, child, i);
                    final bool isLast = i == subfolders.length - 1;
                    final bool isSelected =
                        _selectedFolderIds.contains(child.id);
                    final bool isPeeked = i == peekedIndex && !reduceMotion;
                    final int linkCount =
                        widget.store.subtreeBookmarkCount(child.id);
                    final int subCount =
                        widget.store.immediateSubfolderCount(child.id);

                    double peekShift = 0.0;
                    if (!reduceMotion && peekedIndex >= 0) {
                      if (i == peekedIndex) {
                        peekShift = peekedIndex == 0 ? 30.0 : 14.0;
                      } else if (i > peekedIndex) {
                        peekShift = peekedIndex == 0 ? 34.0 : 22.0;
                      }
                    }

                    final double depthFrac = subfolders.length <= 1
                        ? 1.0
                        : (i / (subfolders.length - 1)).clamp(0.0, 1.0);
                    final double depthScale = 0.955 + depthFrac * 0.045;
                    final double tiltX = (1.0 - depthFrac) * 0.05;
                    final Matrix4 transform = Matrix4.identity()
                      ..setEntry(3, 2, 0.0012)
                      ..rotateX(tiltX)
                      ..scaleByDouble(depthScale, depthScale, 1.0, 1.0);

                    return Positioned(
                      key: ValueKey<String>('sub_${child.id}'),
                      top: i * step + 4.0,
                      left: 0,
                      right: 0,
                      height: frontHeight,
                      child: TweenAnimationBuilder<double>(
                        duration: const Duration(milliseconds: 220),
                        curve: Curves.easeOutCubic,
                        tween: Tween<double>(end: peekShift),
                        builder: (context, animatedShift, w) {
                          return Transform.translate(
                            offset: Offset(0, animatedShift),
                            child: w,
                          );
                        },
                        child: Transform(
                          alignment: Alignment.topCenter,
                          transform: transform,
                          child: MouseRegion(
                            cursor: SystemMouseCursors.click,
                            child: GestureDetector(
                              onLongPress: () {
                                _setPeekedSubfolder(null);
                                _toggleFolderSelection(child.id);
                              },
                              child: Stack(
                                clipBehavior: Clip.none,
                                children: [
                                  PeekingPaperSheet(
                                    visible: isPeeked,
                                    linkCount: linkCount,
                                    subfolderCount: subCount,
                                    accentColor: visualColor,
                                  ),
                                  FolderFront(
                                    name: child.name,
                                    linkCount: linkCount,
                                    subfolderCount: subCount,
                                    color: visualColor,
                                    isLast: isLast,
                                    rightColumnWidth: rightColumnWidth,
                                    onTap: () {
                                      _setPeekedSubfolder(null);
                                      if (_isSelecting) {
                                        _toggleFolderSelection(child.id);
                                        return;
                                      }
                                      Rect? rect;
                                      final RenderObject? ro =
                                          subContext.findRenderObject();
                                      if (ro is RenderBox && ro.hasSize) {
                                        rect = ro.localToGlobal(Offset.zero) &
                                            ro.size;
                                      }
                                      Navigator.of(context).push(
                                        FolderPaperPageRoute<void>(
                                          folderColor: visualColor,
                                          sourceRect: rect,
                                          builder: (_) => FolderDetailScreen(
                                            store: widget.store,
                                            folderId: child.id,
                                          ),
                                        ),
                                      );
                                    },
                                  ),
                                  if (isSelected)
                                    Positioned(
                                      top: 12,
                                      right: 12,
                                      child: Container(
                                        width: 24,
                                        height: 24,
                                        decoration: const BoxDecoration(
                                          color: kNearBlack,
                                          shape: BoxShape.circle,
                                        ),
                                        child: const Icon(
                                          Icons.check_rounded,
                                          size: 15,
                                          color: Colors.white,
                                        ),
                                      ),
                                    ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                    );
                  },
                ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.store,
      builder: (context, _) {
        final FolderItem? folder = widget.store.folderById(widget.folderId);
        if (folder == null) {
          return const ChildScreenScaffold(
            title: 'Folder unavailable',
            body: Padding(
              padding: EdgeInsets.all(20),
              child: Text('This folder was removed.'),
            ),
          );
        }

        final List<FolderItem> subfolders = widget.store.childFolders(folder.id);
        final List<BookmarkItem> directBookmarks =
            widget.store.bookmarksInFolder(folder.id, includeSubtree: false);
        final int totalSubtree = widget.store.subtreeBookmarkCount(folder.id);
        final String parentPath = folder.parentId != null
            ? 'Library / ${widget.store.folderPath(folder.parentId!)}'
            : 'Library';
        final Color folderColor = folder.color;

        final bool canRename = _selectedCount == 1;
        bool allSelectedPinned = _isSelecting;
        for (final String fid in _selectedFolderIds) {
          if (!(widget.store.folderById(fid)?.isPinned ?? false)) {
            allSelectedPinned = false;
          }
        }
        for (final String bid in _selectedBookmarkIds) {
          if (!(widget.store.bookmarkById(bid)?.isPinned ?? false)) {
            allSelectedPinned = false;
          }
        }

        return GestureDetector(
          behavior: HitTestBehavior.translucent,
          onTap: () => FocusScope.of(context).unfocus(),
          child: Scaffold(
            backgroundColor: Colors.white,
            body: DecoratedBox(
              // Full-page gradient: exact folder color on top fading smoothly to pure white on bottom
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [
                    folderColor,
                    Color.lerp(folderColor, Colors.white, 0.35)!,
                    Color.lerp(folderColor, Colors.white, 0.78)!,
                    Colors.white,
                  ],
                  stops: const [0.0, 0.24, 0.56, 1.0],
                ),
              ),
              child: Stack(
                children: [
                  SafeArea(
                    bottom: false,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        // Folder-colored header
                        Padding(
                          padding: const EdgeInsets.fromLTRB(20, 12, 20, 14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment:
                                    MainAxisAlignment.spaceBetween,
                                children: [
                                  AppBackButton(
                                    label: _isSelecting ? 'Cancel' : 'Back',
                                    icon: _isSelecting
                                        ? Icons.close_rounded
                                        : Icons.arrow_back_ios_new_rounded,
                                    onTap: () {
                                      if (_isSelecting) {
                                        _clearSelection();
                                      } else {
                                        Navigator.of(context).maybePop();
                                      }
                                    },
                                  ),
                                  if (_isSelecting)
                                    Text(
                                      '$_selectedCount selected',
                                      style: const TextStyle(
                                        fontSize: 14,
                                        fontWeight: FontWeight.w700,
                                        color: kNearBlack,
                                      ),
                                    ),
                                ],
                              ),
                              const SizedBox(height: 16),
                              Text(
                                folder.name,
                                style: const TextStyle(
                                  fontSize: 30,
                                  fontWeight: FontWeight.w700,
                                  height: 1.12,
                                  letterSpacing: -0.4,
                                  color: kNearBlack,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                '$parentPath · $totalSubtree links · ${subfolders.length} folders',
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w500,
                                  color: kNearBlack.withValues(alpha: 0.72),
                                ),
                              ),
                            ],
                          ),
                        ),

                        // Scrollable paper content (shows 6 bookmarks, scroll to load 6 more)
                        Expanded(
                          child: PaginatedBookmarkScrollView(
                            store: widget.store,
                            bookmarks: directBookmarks,
                            resetKey: folder.id,
                            padding: EdgeInsets.fromLTRB(
                              16,
                              4,
                              16,
                              _isSelecting ? 110 : 32,
                            ),
                            gridHorizontalInset: 4,
                            accentColorBuilder: (_) => folderColor,
                            isSelected: (BookmarkItem bm) =>
                                _selectedBookmarkIds.contains(bm.id),
                            onLongPress: (BookmarkItem bm) =>
                                _toggleBookmarkSelection(bm.id),
                            onTap: (BookmarkItem bm) {
                              if (_isSelecting) {
                                _toggleBookmarkSelection(bm.id);
                                return;
                              }
                              widget.store.recordBookmarkOpened(bm.id);
                              Navigator.of(context).push(
                                MaterialPageRoute<void>(
                                  builder: (_) => BookmarkDetailScreen(
                                    store: widget.store,
                                    bookmarkId: bm.id,
                                  ),
                                ),
                              );
                            },
                            header: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                // Default top actions: ONLY "Add link" & "Add folder"
                                if (!_isSelecting) ...[
                                  Padding(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 4,
                                    ),
                                    child: Wrap(
                                      spacing: 8,
                                      runSpacing: 8,
                                      children: [
                                        AppActionButton(
                                          label: 'Add link',
                                          primary: true,
                                          compact: true,
                                          onPressed: () {
                                            Navigator.of(context).push(
                                              MaterialPageRoute<void>(
                                                builder: (_) => SaveLinkScreen(
                                                  store: widget.store,
                                                  initialFolderId: folder.id,
                                                ),
                                              ),
                                            );
                                          },
                                        ),
                                        AppActionButton(
                                          label: 'Add folder',
                                          compact: true,
                                          onPressed: () {
                                            Navigator.of(context).push(
                                              MaterialPageRoute<void>(
                                                builder: (_) => NewFolderScreen(
                                                  store: widget.store,
                                                  initialParentId: folder.id,
                                                ),
                                              ),
                                            );
                                          },
                                        ),
                                      ],
                                    ),
                                  ),
                                  const SizedBox(height: 18),
                                ],

                                // 3D stacked subfolders (hold to auto-select!)
                                if (subfolders.isNotEmpty) ...[
                                  _build3DSubfolderStack(
                                    context,
                                    folder,
                                    subfolders,
                                  ),
                                  const SizedBox(height: 18),
                                ],
                              ],
                            ),
                            emptyWidget: Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 4,
                                vertical: 10,
                              ),
                              child: Text(
                                subfolders.isNotEmpty
                                    ? 'Open a folder above or tap Add link.'
                                    : 'No links saved in this folder yet. Tap Add link to save one.',
                                style: const TextStyle(
                                  fontSize: 14,
                                  color: kMutedInk,
                                ),
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),

                  // Front-layer floating curved bottom selection menu (5 actions)
                  Positioned(
                    left: 0,
                    right: 0,
                    bottom: 0,
                    child: AnimatedSwitcher(
                      duration: const Duration(milliseconds: 240),
                      switchInCurve: Curves.easeOutCubic,
                      switchOutCurve: Curves.easeInCubic,
                      transitionBuilder: (child, anim) {
                        return SlideTransition(
                          position: Tween<Offset>(
                            begin: const Offset(0, 1.0),
                            end: Offset.zero,
                          ).animate(anim),
                          child: FadeTransition(opacity: anim, child: child),
                        );
                      },
                      child: !_isSelecting
                          ? const SizedBox.shrink(key: ValueKey<String>('none'))
                          : SafeArea(
                              key: const ValueKey<String>('selection-dock'),
                              top: false,
                              child: Padding(
                                padding:
                                    const EdgeInsets.fromLTRB(14, 0, 14, 14),
                                child: Container(
                                  decoration: BoxDecoration(
                                    borderRadius: BorderRadius.circular(32),
                                    boxShadow: const [
                                      BoxShadow(
                                        color: Color(0x26000000),
                                        blurRadius: 18,
                                        offset: Offset(0, 6),
                                      ),
                                    ],
                                  ),
                                  child: ClipRRect(
                                    borderRadius: BorderRadius.circular(32),
                                    child: BackdropFilter(
                                      filter: ImageFilter.blur(
                                        sigmaX: 14,
                                        sigmaY: 14,
                                      ),
                                      child: Container(
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 8,
                                          vertical: 8,
                                        ),
                                        decoration: BoxDecoration(
                                          color: Colors.white
                                              .withValues(alpha: 0.88),
                                          borderRadius:
                                              BorderRadius.circular(32),
                                          border: Border.all(
                                            color: Colors.white
                                                .withValues(alpha: 0.92),
                                            width: 1.2,
                                          ),
                                        ),
                                        child: Row(
                                          children: [
                                            _SelectionDockAction(
                                              icon: Icons.ios_share_rounded,
                                              label: 'Share',
                                              onTap: () =>
                                                  _shareSelectedLinks(folder),
                                            ),
                                            _SelectionDockAction(
                                              icon: allSelectedPinned
                                                  ? Icons.push_pin_rounded
                                                  : Icons.push_pin_outlined,
                                              label: allSelectedPinned
                                                  ? 'Unpin'
                                                  : 'Pin',
                                              onTap: _togglePinSelected,
                                            ),
                                            _SelectionDockAction(
                                              icon: Icons.edit_outlined,
                                              label: 'Rename',
                                              enabled: canRename,
                                              onTap: canRename
                                                  ? _renameSelected
                                                  : null,
                                            ),
                                            _SelectionDockAction(
                                              icon: Icons
                                                  .drive_file_move_outlined,
                                              label: 'Move',
                                              onTap: _moveSelected,
                                            ),
                                            _SelectionDockAction(
                                              icon:
                                                  Icons.delete_outline_rounded,
                                              label: 'Delete',
                                              destructive: true,
                                              onTap: _confirmDeleteSelected,
                                            ),
                                          ],
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                              ),
                            ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

class _SelectionDockAction extends StatelessWidget {
  const _SelectionDockAction({
    required this.icon,
    required this.label,
    required this.onTap,
    this.destructive = false,
    this.enabled = true,
  });

  final IconData icon;
  final String label;
  final VoidCallback? onTap;
  final bool destructive;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final Color color = !enabled
        ? kMutedInk.withValues(alpha: 0.4)
        : destructive
            ? const Color(0xFFB72E32)
            : kNearBlack;

    return Expanded(
      child: InkWell(
        onTap: enabled ? onTap : null,
        borderRadius: BorderRadius.circular(22),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 2),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 20, color: color),
              const SizedBox(height: 3),
              Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                  color: color,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
